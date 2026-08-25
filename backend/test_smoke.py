"""
智能证件照制作系统 - 工程化冒烟测试

覆盖两条最小验证路径，供交接/部署时快速确认服务可用：
1. /api/health 轻量健康检查（含基础图片处理依赖校验，但不跑完整人像处理）
2. 一条基础图片处理流程：注册 → 登录 → 上传 → 处理(replace_background) → 导出

设计为不依赖真实人脸：使用合成图片，断言接口在"无人脸"场景下仍返回
稳定、可预期的状态码，避免因模型检测结果波动导致测试不稳定。
"""

import io
import os

import cv2
import numpy as np
import pytest

from app import app, _check_image_stack
from models import init_db, DB_PATH


@pytest.fixture(autouse=True)
def clean_db():
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    init_db()
    yield
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


def _auth_header(token):
    return {"Authorization": f"Bearer {token}"}


def _make_image_bytes(w=400, h=600, fmt=".jpg"):
    img = np.full((h, w, 3), (200, 180, 160), dtype=np.uint8)
    cv2.ellipse(img, (w // 2, h // 3), (80, 110), 0, 0, 360, (180, 150, 130), -1)
    _, buf = cv2.imencode(fmt, img)
    return buf.tobytes()


def _get_token(client):
    client.post("/api/register", json={"username": "smoke_user", "password": "smoke123456"})
    res = client.post("/api/login", json={"username": "smoke_user", "password": "smoke123456"})
    return res.get_json()["token"]


# ============ 健康检查 ============

class TestHealthCheck:
    def test_health_returns_ok(self, client):
        """健康检查应返回 200 且 status=ok，并包含 image_stack 检查项"""
        res = client.get("/api/health")
        assert res.status_code == 200
        data = res.get_json()
        assert data["status"] == "ok"
        assert data["checks"]["image_stack"] == "ok"

    def test_health_needs_no_auth(self, client):
        """健康检查无需认证即可访问"""
        res = client.get("/api/health")
        assert res.status_code == 200

    def test_image_stack_probe_is_lightweight(self):
        """基础图片依赖探针应返回 (True, 'ok')，不触发完整人像处理"""
        ok, detail = _check_image_stack()
        assert ok is True
        assert detail == "ok"


# ============ 基础图片处理流程 ============

class TestBasicPipeline:
    def test_upload_process_export_flow(self, client):
        """完整跑通一条基础流程：上传 → 背景替换 → 导出，均应成功返回。"""
        token = _get_token(client)

        # 上传
        data = {"file": (io.BytesIO(_make_image_bytes()), "smoke.jpg")}
        res = client.post("/api/upload", data=data, content_type="multipart/form-data",
                          headers=_auth_header(token))
        assert res.status_code == 200
        sid = res.get_json()["session_id"]

        # 背景替换（不依赖人脸检测结果，始终应成功）
        res = client.post("/api/process", json={
            "session_id": sid, "action": "replace_background", "bg_color": "白底",
        }, headers=_auth_header(token))
        assert res.status_code == 200
        assert "preview" in res.get_json()

        # 导出
        res = client.post("/api/export", json={"session_id": sid, "format": "jpg"},
                          headers=_auth_header(token))
        assert res.status_code == 200
        assert res.content_type in ("image/jpeg", "application/octet-stream")

    def test_upload_failure_leaves_no_temp_file(self, client, tmp_path, monkeypatch):
        """处理阶段异常时应清理已保存的临时上传文件，不遗留。"""
        import app as app_module

        # 将上传目录指向隔离的临时目录，便于断言
        upload_dir = tmp_path / "uploads"
        upload_dir.mkdir()
        monkeypatch.setattr(app_module.cfg, "UPLOAD_DIR", str(upload_dir))

        # 让处理器加载阶段抛出异常，触发错误清理路径
        def _boom(self, path):
            raise RuntimeError("模拟处理失败")

        monkeypatch.setattr(app_module.IDPhotoProcessor, "load_image", _boom)

        token = _get_token(client)
        data = {"file": (io.BytesIO(_make_image_bytes()), "boom.jpg")}
        res = client.post("/api/upload", data=data, content_type="multipart/form-data",
                          headers=_auth_header(token))

        assert res.status_code == 500
        # 失败后临时目录应为空，无遗留文件
        assert os.listdir(str(upload_dir)) == []

    def test_upload_load_image_returns_false_leaves_no_temp_file(self, client, tmp_path, monkeypatch):
        """load_image 返回 False（非异常）时也应清理临时上传文件，不遗留原图。"""
        import app as app_module

        upload_dir = tmp_path / "uploads"
        upload_dir.mkdir()
        monkeypatch.setattr(app_module.cfg, "UPLOAD_DIR", str(upload_dir))

        # 模拟加载失败：返回 False 而非抛异常，走 400 分支
        monkeypatch.setattr(app_module.IDPhotoProcessor, "load_image",
                            lambda self, path: False)

        token = _get_token(client)
        data = {"file": (io.BytesIO(_make_image_bytes()), "loadfail.jpg")}
        res = client.post("/api/upload", data=data, content_type="multipart/form-data",
                          headers=_auth_header(token))

        assert res.status_code == 400
        assert "无法加载图片" in res.get_json()["error"]
        # 加载失败后临时目录应为空，无遗留原图
        assert os.listdir(str(upload_dir)) == []

    def test_export_save_failure_leaves_no_temp_file(self, client, tmp_path, monkeypatch):
        """导出保存失败时应清理不完整的导出文件，不遗留。"""
        import app as app_module

        output_dir = tmp_path / "output"
        output_dir.mkdir()
        monkeypatch.setattr(app_module.cfg, "OUTPUT_DIR", str(output_dir))

        token = _get_token(client)
        data = {"file": (io.BytesIO(_make_image_bytes()), "smoke.jpg")}
        res = client.post("/api/upload", data=data, content_type="multipart/form-data",
                          headers=_auth_header(token))
        sid = res.get_json()["session_id"]

        # 模拟保存时写出不完整文件后返回 False
        def _bad_save(self, path):
            with open(path, "wb") as f:
                f.write(b"partial")
            return False

        monkeypatch.setattr(app_module.IDPhotoProcessor, "save_result", _bad_save)

        res = client.post("/api/export", json={"session_id": sid, "format": "jpg"},
                          headers=_auth_header(token))
        assert res.status_code == 500
        assert "保存照片失败" in res.get_json()["error"]
        # 导出失败后输出目录应为空，无遗留文件
        assert os.listdir(str(output_dir)) == []

    def test_upload_save_interrupted_leaves_no_temp_file(self, client, tmp_path, monkeypatch):
        """file.save 写到一半报错时，应删除部分文件并返回 500，不遗留原图。"""
        import app as app_module
        from werkzeug.datastructures import FileStorage

        upload_dir = tmp_path / "uploads"
        upload_dir.mkdir()
        monkeypatch.setattr(app_module.cfg, "UPLOAD_DIR", str(upload_dir))

        # 模拟磁盘写入中断：先写出部分内容再抛异常
        def _partial_then_fail(self, dst):
            with open(dst, "wb") as f:
                f.write(b"\xff\xd8\xff\xe0partial-bytes")
            raise OSError("模拟磁盘写入中断")

        monkeypatch.setattr(FileStorage, "save", _partial_then_fail)

        token = _get_token(client)
        data = {"file": (io.BytesIO(_make_image_bytes()), "interrupted.jpg")}
        res = client.post("/api/upload", data=data, content_type="multipart/form-data",
                          headers=_auth_header(token))

        assert res.status_code == 500
        assert "保存上传文件失败" in res.get_json()["error"]
        # 写入中断后临时目录应为空，无遗留部分文件
        assert os.listdir(str(upload_dir)) == []


# ============ 部署配置：前端代理端口与后端 PORT 同步 ============

class TestPortSync:
    PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def _read(self, *parts):
        with open(os.path.join(self.PROJECT_ROOT, *parts), encoding="utf-8") as f:
            return f.read()

    def test_nginx_template_uses_backend_port_variable(self):
        """nginx 模板应通过变量代理后端端口，而非硬编码 5000。"""
        content = self._read("frontend-admin", "nginx.conf.template")
        assert "${BACKEND_PORT}" in content
        assert "proxy_pass http://${BACKEND_HOST}:${BACKEND_PORT}" in content
        # 不应再残留硬编码端口
        assert "backend:5000" not in content

    def test_compose_syncs_frontend_proxy_with_backend_port(self):
        """docker-compose 中前端 BACKEND_PORT 应绑定到后端 PORT 变量，实现同步。"""
        content = self._read("docker-compose.yml")
        assert "BACKEND_PORT=${PORT:-5000}" in content
        # 后端 expose 也应随 PORT 变化
        assert "${PORT:-5000}" in content

    def test_frontend_dockerfile_uses_template(self):
        """前端 Dockerfile 应使用模板机制并提供 BACKEND_PORT 默认值。"""
        content = self._read("frontend-admin", "Dockerfile")
        assert "templates/default.conf.template" in content
        assert "BACKEND_PORT" in content

