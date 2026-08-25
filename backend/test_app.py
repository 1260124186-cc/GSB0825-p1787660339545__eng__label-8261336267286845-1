"""
智能证件照制作系统 - Flask API 接口单元测试
"""

import io
import os
import json
import pytest
import numpy as np
import cv2

from app import app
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
    """创建 Flask 测试客户端"""
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


@pytest.fixture
def token(client):
    """注册并登录，返回有效 token"""
    client.post("/api/register", json={"username": "testuser", "password": "test123456"})
    res = client.post("/api/login", json={"username": "testuser", "password": "test123456"})
    return res.get_json()["token"]


def auth_header(token):
    return {"Authorization": f"Bearer {token}"}


def make_test_image_bytes(w=400, h=600, fmt=".jpg"):
    """生成测试图片的字节流"""
    img = np.full((h, w, 3), (200, 180, 160), dtype=np.uint8)
    # 画一个椭圆模拟人脸
    cv2.ellipse(img, (w // 2, h // 3), (80, 110), 0, 0, 360, (180, 150, 130), -1)
    _, buf = cv2.imencode(fmt, img)
    return buf.tobytes()


def upload_photo(client, token, img_bytes=None, filename="test.jpg"):
    """辅助函数：上传照片并返回响应"""
    if img_bytes is None:
        img_bytes = make_test_image_bytes()
    data = {"file": (io.BytesIO(img_bytes), filename)}
    return client.post("/api/upload", data=data, content_type="multipart/form-data",
                       headers=auth_header(token))


# ============ /api/health ============

class TestHealth:
    def test_health_ok(self, client):
        """健康检查应返回 200"""
        res = client.get("/api/health")
        assert res.status_code == 200
        data = res.get_json()
        assert data["status"] == "ok"

    def test_health_checks_dependencies(self, client):
        """健康检查应包含基础图片处理依赖与目录可写检查"""
        res = client.get("/api/health")
        assert res.status_code == 200
        data = res.get_json()
        assert "checks" in data
        for name in ("image_deps", "upload_dir", "output_dir"):
            assert name in data["checks"]
            assert data["checks"][name]["ok"] is True

    def test_health_no_auth_required(self, client):
        """健康检查无需认证即可访问"""
        res = client.get("/api/health")
        assert res.status_code != 401


# ============ /api/upload ============

class TestUpload:
    def test_upload_no_file(self, client, token):
        """无文件应返回 400"""
        res = client.post("/api/upload", headers=auth_header(token))
        assert res.status_code == 400
        assert "未上传文件" in res.get_json()["error"]

    def test_upload_empty_filename(self, client, token):
        """空文件名应返回 400"""
        data = {"file": (io.BytesIO(b""), "")}
        res = client.post("/api/upload", data=data, content_type="multipart/form-data",
                          headers=auth_header(token))
        assert res.status_code == 400
        assert "文件名为空" in res.get_json()["error"]

    def test_upload_invalid_extension(self, client, token):
        """不支持的扩展名应返回 400"""
        data = {"file": (io.BytesIO(b"fake"), "test.gif")}
        res = client.post("/api/upload", data=data, content_type="multipart/form-data",
                          headers=auth_header(token))
        assert res.status_code == 400
        assert "不支持的文件格式" in res.get_json()["error"]

    def test_upload_invalid_content(self, client, token):
        """非图片内容应返回 400"""
        data = {"file": (io.BytesIO(b"this is not an image"), "test.jpg")}
        res = client.post("/api/upload", data=data, content_type="multipart/form-data",
                          headers=auth_header(token))
        assert res.status_code == 400
        assert "不是有效的图片" in res.get_json()["error"]

    def test_upload_too_small_image(self, client, token):
        """过小图片应返回 400"""
        img_bytes = make_test_image_bytes(w=50, h=50)
        res = upload_photo(client, token, img_bytes, "small.jpg")
        assert res.status_code == 400
        assert "尺寸过小" in res.get_json()["error"]

    def test_upload_valid_image(self, client, token):
        """有效图片应返回 200 和 session_id"""
        res = upload_photo(client, token)
        assert res.status_code == 200
        data = res.get_json()
        assert "session_id" in data
        assert "original" in data
        assert "preview" in data
        assert isinstance(data["has_face"], bool)

    def test_upload_png(self, client, token):
        """PNG 格式应正常上传"""
        img_bytes = make_test_image_bytes(fmt=".png")
        res = upload_photo(client, token, img_bytes, "test.png")
        assert res.status_code == 200
        assert "session_id" in res.get_json()


# ============ /api/process ============

class TestProcess:
    def _get_session(self, client, token):
        """上传照片获取 session_id"""
        res = upload_photo(client, token)
        return res.get_json()["session_id"]

    def test_process_no_session(self, client, token):
        """缺少 session_id 应返回 400"""
        res = client.post("/api/process", json={}, headers=auth_header(token))
        assert res.status_code == 400
        assert "session_id" in res.get_json()["error"]

    def test_process_invalid_session(self, client, token):
        """无效 session_id 应返回 400"""
        res = client.post("/api/process", json={"session_id": "invalid", "action": "enhance"},
                          headers=auth_header(token))
        assert res.status_code == 400
        assert "无效的会话标识" in res.get_json()["error"]

    def test_process_unknown_action(self, client, token):
        """未知操作应返回 400 并列出可用操作"""
        sid = self._get_session(client, token)
        res = client.post("/api/process", json={"session_id": sid, "action": "unknown"},
                          headers=auth_header(token))
        assert res.status_code == 400
        error = res.get_json()["error"]
        assert "未知操作" in error
        assert "replace_background" in error

    def test_process_invalid_bg_color(self, client, token):
        """无效背景颜色应返回 400"""
        sid = self._get_session(client, token)
        res = client.post("/api/process", json={
            "session_id": sid, "action": "replace_background", "bg_color": "紫底"
        }, headers=auth_header(token))
        assert res.status_code == 400
        assert "不支持的背景颜色" in res.get_json()["error"]

    def test_process_invalid_size(self, client, token):
        """无效证件照尺寸应返回 400"""
        sid = self._get_session(client, token)
        res = client.post("/api/process", json={
            "session_id": sid, "action": "crop", "size": "三寸"
        }, headers=auth_header(token))
        assert res.status_code == 400
        assert "不支持的证件照尺寸" in res.get_json()["error"]

    def test_process_replace_background(self, client, token):
        """替换背景应返回 200"""
        sid = self._get_session(client, token)
        res = client.post("/api/process", json={
            "session_id": sid, "action": "replace_background", "bg_color": "蓝底"
        }, headers=auth_header(token))
        assert res.status_code == 200
        data = res.get_json()
        assert "preview" in data

    def test_process_enhance(self, client, token):
        """画质增强应返回 200"""
        sid = self._get_session(client, token)
        res = client.post("/api/process", json={"session_id": sid, "action": "enhance"},
                          headers=auth_header(token))
        assert res.status_code == 200
        assert "preview" in res.get_json()

    def test_process_remove_glasses(self, client, token):
        """消除眼镜应返回 200"""
        sid = self._get_session(client, token)
        res = client.post("/api/process", json={"session_id": sid, "action": "remove_glasses"},
                          headers=auth_header(token))
        assert res.status_code == 200

    def test_process_reset(self, client, token):
        """重置应返回 200"""
        sid = self._get_session(client, token)
        res = client.post("/api/process", json={"session_id": sid, "action": "reset"},
                          headers=auth_header(token))
        assert res.status_code == 200

    def test_process_auto_invalid_params(self, client, token):
        """一键处理无效参数应返回 400"""
        sid = self._get_session(client, token)
        res = client.post("/api/process", json={
            "session_id": sid, "action": "auto", "bg_color": "绿底", "size": "一寸"
        }, headers=auth_header(token))
        assert res.status_code == 400
        assert "不支持的背景颜色" in res.get_json()["error"]


# ============ /api/export ============

class TestExport:
    def _get_session(self, client, token):
        res = upload_photo(client, token)
        return res.get_json()["session_id"]

    def test_export_no_session(self, client, token):
        """缺少 session_id 应返回 400"""
        res = client.post("/api/export", json={}, headers=auth_header(token))
        assert res.status_code == 400

    def test_export_invalid_session(self, client, token):
        """无效 session_id 应返回 400"""
        res = client.post("/api/export", json={"session_id": "invalid"},
                          headers=auth_header(token))
        assert res.status_code == 400
        assert "无效的会话标识" in res.get_json()["error"]

    def test_export_invalid_format(self, client, token):
        """无效导出格式应返回 400"""
        sid = self._get_session(client, token)
        res = client.post("/api/export", json={"session_id": sid, "format": "gif"},
                          headers=auth_header(token))
        assert res.status_code == 400
        assert "不支持的导出格式" in res.get_json()["error"]

    def test_export_valid(self, client, token):
        """有效导出应返回文件"""
        sid = self._get_session(client, token)
        res = client.post("/api/export", json={"session_id": sid, "format": "jpg"},
                          headers=auth_header(token))
        assert res.status_code == 200
        assert res.content_type in ("image/jpeg", "application/octet-stream")

    def test_export_png(self, client, token):
        """PNG 导出应返回文件"""
        sid = self._get_session(client, token)
        res = client.post("/api/export", json={"session_id": sid, "format": "png"},
                          headers=auth_header(token))
        assert res.status_code == 200


# ============ /api/detect ============

class TestDetect:
    def _get_session(self, client, token):
        res = upload_photo(client, token)
        return res.get_json()["session_id"]

    def test_detect_no_session(self, client, token):
        """缺少 session_id 应返回 400"""
        res = client.post("/api/detect", json={}, headers=auth_header(token))
        assert res.status_code == 400

    def test_detect_invalid_session(self, client, token):
        """无效 session_id 应返回 400"""
        res = client.post("/api/detect", json={"session_id": "invalid"},
                          headers=auth_header(token))
        assert res.status_code == 400
        assert "无效的会话标识" in res.get_json()["error"]

    def test_detect_valid_session(self, client, token):
        """有效 session 应返回 200 或 400（取决于是否检测到人脸）"""
        sid = self._get_session(client, token)
        res = client.post("/api/detect", json={"session_id": sid},
                          headers=auth_header(token))
        # 模拟图片不一定能检测到人脸
        assert res.status_code in (200, 400)


# ============ 基础图片处理流程 ============

class TestBasicFlow:
    """覆盖一条最小完整流程：上传 → 背景替换 → 导出"""

    def test_upload_process_export_flow(self, client, token):
        # 1. 上传照片
        res = client.post("/api/upload",
                          data={"file": (io.BytesIO(make_test_image_bytes()), "flow.jpg")},
                          content_type="multipart/form-data",
                          headers=auth_header(token))
        assert res.status_code == 200
        upload_data = res.get_json()
        assert "session_id" in upload_data
        assert "preview" in upload_data
        sid = upload_data["session_id"]

        # 2. 替换背景
        res = client.post("/api/process", json={
            "session_id": sid, "action": "replace_background", "bg_color": "蓝底"
        }, headers=auth_header(token))
        assert res.status_code == 200
        assert "preview" in res.get_json()

        # 3. 导出证件照
        res = client.post("/api/export", json={"session_id": sid, "format": "jpg"},
                          headers=auth_header(token))
        assert res.status_code == 200
        assert len(res.data) > 0
        # 导出内容应为合法 JPEG（magic bytes）
        assert res.data[:2] == b"\xff\xd8"

    def test_failed_upload_leaves_no_files(self, client, token):
        """上传校验失败后不应在 uploads 目录遗留临时文件"""
        from config import get_config
        upload_dir = get_config().UPLOAD_DIR
        before = set(os.listdir(upload_dir))

        # 构造尺寸过小的图片（小于 MIN_IMAGE_SIZE）
        res = client.post("/api/upload",
                          data={"file": (io.BytesIO(make_test_image_bytes(50, 50)), "tiny.jpg")},
                          content_type="multipart/form-data",
                          headers=auth_header(token))
        assert res.status_code == 400

        after = set(os.listdir(upload_dir))
        assert before == after, f"上传失败后遗留临时文件: {after - before}"


# ============ 上传异常清理与脱敏 ============

class TestUploadRobustness:
    """覆盖落盘失败、图片解析失败、处理异常三类场景的清理与脱敏报错"""

    def _upload_dir(self):
        from config import get_config
        return get_config().UPLOAD_DIR

    def test_save_failure_clear_error_and_no_leftover(self, client, token, monkeypatch):
        """落盘失败应返回清晰 500，不泄露内部细节，不遗留半截文件"""
        def fail_save(self, dst, *args, **kwargs):
            # 模拟写入半截后失败（如磁盘满）
            with open(dst, "wb") as f:
                f.write(b"partial")
            raise OSError("No space left on device: /private/internal/path")

        monkeypatch.setattr("werkzeug.datastructures.FileStorage.save", fail_save)
        before = set(os.listdir(self._upload_dir()))

        res = client.post("/api/upload",
                          data={"file": (io.BytesIO(make_test_image_bytes()), "x.jpg")},
                          content_type="multipart/form-data",
                          headers=auth_header(token))
        assert res.status_code == 500
        error = res.get_json()["error"]
        assert error == "照片保存失败，请稍后重试"
        # 脱敏：响应不得包含内部异常细节/路径
        assert "No space left" not in error
        assert "/private" not in error
        # 兜底清理：半截文件不得残留
        assert before == set(os.listdir(self._upload_dir()))

    def test_corrupt_image_parse_failure_cleanup(self, client, token):
        """魔数合法但内容损坏的图片：解析失败返回 400 并清理已保存文件"""
        before = set(os.listdir(self._upload_dir()))
        corrupt = b"\xff\xd8\xff" + b"\x00" * 256  # JPEG 魔数 + 损坏内容
        res = client.post("/api/upload",
                          data={"file": (io.BytesIO(corrupt), "broken.jpg")},
                          content_type="multipart/form-data",
                          headers=auth_header(token))
        assert res.status_code == 400
        assert "无法解析图片内容" in res.get_json()["error"]
        assert before == set(os.listdir(self._upload_dir()))

    def test_processing_exception_cleanup_and_desensitized(self, client, token, monkeypatch):
        """AI 处理异常应返回脱敏 500 并清理已保存的上传文件"""
        import app as app_module

        class FailingProcessor:
            def load_image(self, path):
                raise RuntimeError("sensitive internal detail: /private/model/path")

        monkeypatch.setattr(app_module, "IDPhotoProcessor", FailingProcessor)
        before = set(os.listdir(self._upload_dir()))

        res = client.post("/api/upload",
                          data={"file": (io.BytesIO(make_test_image_bytes()), "x.jpg")},
                          content_type="multipart/form-data",
                          headers=auth_header(token))
        assert res.status_code == 500
        error = res.get_json()["error"]
        assert error == "处理上传照片时出错，请稍后重试"
        # 脱敏：响应不得包含内部异常细节/路径
        assert "sensitive" not in error
        assert "/private" not in error
        assert before == set(os.listdir(self._upload_dir()))


# ============ 测试存储隔离守卫 ============

class TestStorageIsolation:
    """确认测试使用独立临时数据库与图片目录，不会触碰本地开发数据"""

    def test_paths_redirected_to_temp(self):
        from conftest import TEST_ROOT
        from models import DB_PATH
        from config import get_config

        backend_dir = os.path.dirname(os.path.abspath(__file__))
        cfg = get_config()

        # 数据库与图片目录均位于 conftest 创建的临时根目录下
        assert os.path.realpath(DB_PATH).startswith(os.path.realpath(TEST_ROOT))
        assert os.path.realpath(cfg.UPLOAD_DIR).startswith(os.path.realpath(TEST_ROOT))
        assert os.path.realpath(cfg.OUTPUT_DIR).startswith(os.path.realpath(TEST_ROOT))

        # 显式排除本地开发默认路径
        assert os.path.realpath(DB_PATH) != os.path.join(backend_dir, "users.db")
        assert not os.path.realpath(cfg.UPLOAD_DIR).startswith(backend_dir)
        assert not os.path.realpath(cfg.OUTPUT_DIR).startswith(backend_dir)
