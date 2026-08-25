"""
健康检查与最小图片处理流程测试

覆盖：
1. GET /api/health 返回 200，且包含 numpy / OpenCV / mediapipe / 存储等依赖探活结果
   （健康检查只做毫秒级编解码探活，不执行人脸检测 / 人像分割等完整处理）
2. 健康检查 -> 注册/登录 -> 上传 -> 基础图片处理 -> 导出 的最小端到端流程
3. 上传失败、导出成功后均不在磁盘遗留临时文件
"""

import io
import os
import numpy as np
import pytest
import cv2

from app import app
from config import get_config
from models import init_db, DB_PATH

cfg = get_config()


# ============ 公共 fixture ============

@pytest.fixture(autouse=True)
def clean_db():
    for suffix in ("", "-wal", "-shm"):
        path = DB_PATH + suffix
        if os.path.exists(path):
            os.remove(path)
    init_db()
    yield
    for suffix in ("", "-wal", "-shm"):
        path = DB_PATH + suffix
        if os.path.exists(path):
            os.remove(path)


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


@pytest.fixture
def token(client):
    """注册并登录，返回有效 token"""
    client.post("/api/register", json={"username": "healthuser", "password": "test123456"})
    res = client.post("/api/login", json={"username": "healthuser", "password": "test123456"})
    assert res.status_code == 200
    return res.get_json()["token"]


def auth_header(token):
    return {"Authorization": f"Bearer {token}"}


def make_image_bytes(w=400, h=600, fmt=".jpg"):
    """生成一张可被 OpenCV 解码的测试图片"""
    img = np.full((h, w, 3), (200, 180, 160), dtype=np.uint8)
    cv2.ellipse(img, (w // 2, h // 3), (80, 110), 0, 0, 360, (180, 150, 130), -1)
    ok, buf = cv2.imencode(fmt, img)
    assert ok
    return buf.tobytes()


def list_user_files(directory):
    """列出目录中非隐藏文件（忽略 .gitkeep / .healthcheck 等）"""
    if not os.path.isdir(directory):
        return []
    return [f for f in os.listdir(directory) if not f.startswith(".")]


# ============ 健康检查 ============

class TestHealthCheck:
    def test_health_status_ok(self, client):
        """健康检查应返回 200 和 status=ok"""
        res = client.get("/api/health")
        assert res.status_code == 200
        assert res.get_json()["status"] == "ok"

    def test_health_checks_cover_dependencies(self, client):
        """健康检查应包含基础图片处理依赖的探活结果"""
        res = client.get("/api/health")
        checks = res.get_json()["checks"]
        assert checks["web"] == "ok"
        assert checks["image_codec"] == "ok"
        assert checks["storage"] == "ok"
        assert checks["mediapipe"] != "unavailable"
        assert checks["numpy"]
        assert checks["opencv"]

    def test_health_requires_no_auth(self, client):
        """健康检查无需认证（供容器/负载均衡探测）"""
        res = client.get("/api/health")
        assert res.status_code == 200

    def test_health_does_not_leave_probe_files(self, client):
        """健康检查的存储探活不应遗留探针文件"""
        client.get("/api/health")
        for directory in (cfg.UPLOAD_DIR, cfg.OUTPUT_DIR, cfg.TMP_DIR):
            assert ".healthcheck" not in os.listdir(directory)
            assert list_user_files(directory) == []


# ============ 最小图片处理端到端流程 ============

class TestMinimalImageFlow:
    def test_health_upload_enhance_export(self, client, token):
        """最小验证流程：健康检查 -> 上传 -> 画质增强 -> 导出 JPEG"""
        # 0. 服务健康
        assert client.get("/api/health").status_code == 200

        # 1. 上传
        data = {"file": (io.BytesIO(make_image_bytes()), "photo.jpg")}
        res = client.post("/api/upload", data=data,
                          content_type="multipart/form-data",
                          headers=auth_header(token))
        assert res.status_code == 200, res.get_json()
        sid = res.get_json()["session_id"]
        assert sid

        # 2. 基础图片处理（画质增强，走 OpenCV 处理流水线）
        res = client.post("/api/process",
                          json={"session_id": sid, "action": "enhance"},
                          headers=auth_header(token))
        assert res.status_code == 200
        assert "preview" in res.get_json()

        # 3. 导出并校验文件内容
        res = client.post("/api/export",
                          json={"session_id": sid, "format": "jpg"},
                          headers=auth_header(token))
        assert res.status_code == 200
        assert len(res.data) > 0
        decoded = cv2.imdecode(np.frombuffer(res.data, np.uint8), cv2.IMREAD_COLOR)
        assert decoded is not None

    def test_minimal_flow_png_export(self, client, token):
        """最小流程的 PNG 导出版本"""
        data = {"file": (io.BytesIO(make_image_bytes(fmt=".png")), "photo.png")}
        res = client.post("/api/upload", data=data,
                          content_type="multipart/form-data",
                          headers=auth_header(token))
        assert res.status_code == 200
        sid = res.get_json()["session_id"]

        res = client.post("/api/export",
                          json={"session_id": sid, "format": "png"},
                          headers=auth_header(token))
        assert res.status_code == 200
        decoded = cv2.imdecode(np.frombuffer(res.data, np.uint8), cv2.IMREAD_UNCHANGED)
        assert decoded is not None


# ============ 临时文件清理 ============

class TestTempFileCleanup:
    def test_corrupt_upload_leaves_no_files(self, client, token):
        """magic bytes 合法但内容损坏的图片：解析失败后必须清理已保存的临时文件"""
        corrupt = b"\xff\xd8\xff" + b"not-a-real-jpeg" * 100
        data = {"file": (io.BytesIO(corrupt), "bad.jpg")}
        res = client.post("/api/upload", data=data,
                          content_type="multipart/form-data",
                          headers=auth_header(token))
        assert res.status_code == 400
        assert list_user_files(cfg.UPLOAD_DIR) == []

    def test_export_leaves_no_temp_files(self, client, token):
        """导出成功后，临时目录中不应残留暂存文件"""
        data = {"file": (io.BytesIO(make_image_bytes()), "photo.jpg")}
        res = client.post("/api/upload", data=data,
                          content_type="multipart/form-data",
                          headers=auth_header(token))
        sid = res.get_json()["session_id"]

        res = client.post("/api/export",
                          json={"session_id": sid, "format": "png"},
                          headers=auth_header(token))
        assert res.status_code == 200
        assert list_user_files(cfg.TMP_DIR) == []

    def test_session_file_cleanup_recovers_upload(self, client, token):
        """会话清理应能回收上传目录中按 sid 前缀保存的文件"""
        import app as app_module

        data = {"file": (io.BytesIO(make_image_bytes()), "photo.jpg")}
        res = client.post("/api/upload", data=data,
                          content_type="multipart/form-data",
                          headers=auth_header(token))
        sid = res.get_json()["session_id"]
        assert any(f.startswith(sid) for f in list_user_files(cfg.UPLOAD_DIR))

        app_module._cleanup_session_files(sid)
        assert not any(f.startswith(sid)
                       for f in list_user_files(cfg.UPLOAD_DIR))

    def test_oversize_upload_returns_json_error(self, client, token):
        """超过大小限制的上传应返回 JSON 格式 413 错误，而不是 Flask 默认 HTML"""
        original = app.config["MAX_CONTENT_LENGTH"]
        app.config["MAX_CONTENT_LENGTH"] = 1024  # 1KB，测试图片必然超限
        try:
            data = {"file": (io.BytesIO(make_image_bytes()), "big.jpg")}
            res = client.post("/api/upload", data=data,
                              content_type="multipart/form-data",
                              headers=auth_header(token))
            assert res.status_code == 413
            assert "error" in res.get_json()
        finally:
            app.config["MAX_CONTENT_LENGTH"] = original

    def test_write_failure_leaves_no_half_files(self, client, token, tmp_path, monkeypatch):
        """目标目录不可写（open 即失败）时必须返回 JSON 错误且无残留"""
        import app as app_module

        # 把上传目录指向一个普通文件路径：open(写) 时会抛 NotADirectoryError，
        # 模拟写盘失败场景
        blocker = tmp_path / "blocker"
        blocker.write_bytes(b"not-a-directory")
        monkeypatch.setattr(app_module.cfg, "UPLOAD_DIR", str(blocker))

        data = {"file": (io.BytesIO(make_image_bytes()), "photo.jpg")}
        res = client.post("/api/upload", data=data,
                          content_type="multipart/form-data",
                          headers=auth_header(token))
        assert res.status_code == 500
        assert "error" in res.get_json()
        # 阻塞文件内容未被破坏，且没有产生任何残留
        assert blocker.read_bytes() == b"not-a-directory"
        # 会话处理器不应被注册
        assert len(app_module.processors) == 0

    def test_half_written_file_is_cleaned_up(self, client, token, monkeypatch):
        """file.save 写入部分内容后抛异常（磁盘写满/中途故障）时，半文件必须被清理"""
        import app as app_module
        from werkzeug.datastructures import FileStorage

        real_save = FileStorage.save
        evidence = {}

        def failing_save(self, dst, buffer_size=16384):
            """走真实 save 代码路径，但流在复制到一半时抛 OSError，
            从而在 dst 上留下一个半写入文件"""
            original_stream = self.stream

            class HalfWrittenStream:
                def __init__(self):
                    self.reads = 0

                def read(self, size=-1):
                    self.reads += 1
                    if self.reads == 1:
                        # 先成功读出前 1024 字节（copyfileobj 会写入磁盘）
                        return original_stream.read(1024)
                    # 第二次读取模拟磁盘中途故障
                    raise OSError("simulated disk full during write")

            self.stream = HalfWrittenStream()
            try:
                return real_save(self, dst, buffer_size)
            except OSError:
                # 记录异常发生瞬间：磁盘上确实存在半写入文件
                evidence["half_file_existed"] = (
                    os.path.exists(dst) and os.path.getsize(dst) > 0
                )
                evidence["half_file_size"] = os.path.getsize(dst) if os.path.exists(dst) else 0
                raise
            finally:
                self.stream = original_stream

        monkeypatch.setattr(FileStorage, "save", failing_save)

        data = {"file": (io.BytesIO(make_image_bytes()), "photo.jpg")}
        res = client.post("/api/upload", data=data,
                          content_type="multipart/form-data",
                          headers=auth_header(token))

        # 故障瞬间确实产生过半文件
        assert evidence.get("half_file_existed") is True
        assert evidence.get("half_file_size", 0) == 1024
        # 接口返回 JSON 错误
        assert res.status_code == 500
        assert "error" in res.get_json()
        # 半文件已被统一清理流程删除，目录无残留
        assert list_user_files(cfg.UPLOAD_DIR) == []
        # 失败会话不应保留在内存中
        assert len(app_module.processors) == 0
