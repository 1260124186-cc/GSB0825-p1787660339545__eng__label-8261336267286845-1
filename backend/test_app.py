"""
智能证件照制作系统 - Flask API 接口单元测试
"""

import io
import os
import json
import pytest
import numpy as np
import cv2
from unittest.mock import patch, MagicMock

from app import app, processors, session_timestamps, cfg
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
        """健康检查应返回 200 和正确的结构"""
        res = client.get("/api/health")
        assert res.status_code == 200
        data = res.get_json()
        assert data["status"] == "ok"
        assert data["service"] == "智能证件照制作系统"
        assert "version" in data
        assert "checks" in data
        assert data["checks"]["service"] == "ok"
        assert data["checks"]["opencv"] == "ok"

    def test_health_opencv_functional(self, client):
        """健康检查应验证 OpenCV 基础功能可用"""
        res = client.get("/api/health")
        data = res.get_json()
        assert data["checks"]["opencv"] == "ok"
        assert data["status"] == "ok"

    def test_health_does_not_load_mediapipe(self, client):
        """健康检查不应执行完整人像处理（10x10 像素的轻量检查应在 5 秒内完成）"""
        import time
        start = time.time()
        res = client.get("/api/health")
        elapsed = time.time() - start
        assert res.status_code == 200
        assert elapsed < 5.0, f"健康检查耗时过长 ({elapsed:.1f}s)，可能加载了 AI 模型"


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


# ============ 基础图片处理流程（端到端） ============

class TestBasicProcessingFlow:
    """覆盖一条基础图片处理流程：上传 → 增强 → 替换背景 → 导出"""

    def test_full_basic_flow(self, client, token):
        """完整基础流程：上传 -> 画质增强 -> 替换背景 -> 导出"""
        # 1. 上传照片
        res = upload_photo(client, token)
        assert res.status_code == 200
        upload_data = res.get_json()
        sid = upload_data["session_id"]
        assert sid
        assert "preview" in upload_data
        assert "original" in upload_data

        # 2. 画质增强
        res = client.post("/api/process", json={
            "session_id": sid,
            "action": "enhance"
        }, headers=auth_header(token))
        assert res.status_code == 200
        enhance_data = res.get_json()
        assert "preview" in enhance_data
        assert enhance_data["session_id"] == sid

        # 3. 替换背景
        res = client.post("/api/process", json={
            "session_id": sid,
            "action": "replace_background",
            "bg_color": "白底"
        }, headers=auth_header(token))
        assert res.status_code == 200
        bg_data = res.get_json()
        assert "preview" in bg_data

        # 4. 导出 JPG
        res = client.post("/api/export", json={
            "session_id": sid,
            "format": "jpg"
        }, headers=auth_header(token))
        assert res.status_code == 200
        assert len(res.data) > 0
        assert res.content_type in ("image/jpeg", "application/octet-stream")

    def test_full_flow_with_crop(self, client, token):
        """完整流程包含裁剪：上传 -> 裁剪 -> 导出 PNG"""
        # 上传
        res = upload_photo(client, token)
        assert res.status_code == 200
        sid = res.get_json()["session_id"]

        # 裁剪
        res = client.post("/api/process", json={
            "session_id": sid,
            "action": "crop",
            "size": "一寸"
        }, headers=auth_header(token))
        assert res.status_code == 200
        assert "preview" in res.get_json()

        # 导出 PNG
        res = client.post("/api/export", json={
            "session_id": sid,
            "format": "png"
        }, headers=auth_header(token))
        assert res.status_code == 200
        assert len(res.data) > 0

    def test_reset_flow(self, client, token):
        """处理后重置应返回原图状态"""
        res = upload_photo(client, token)
        assert res.status_code == 200
        sid = res.get_json()["session_id"]
        original_preview = res.get_json()["preview"]

        # 做一次处理
        res = client.post("/api/process", json={
            "session_id": sid,
            "action": "enhance"
        }, headers=auth_header(token))
        assert res.status_code == 200

        # 重置
        res = client.post("/api/process", json={
            "session_id": sid,
            "action": "reset"
        }, headers=auth_header(token))
        assert res.status_code == 200
        reset_data = res.get_json()
        assert "preview" in reset_data
        assert "log" in reset_data


# ============ 上传失败场景：落盘/处理异常清理 ============

class TestUploadFailureCleanup:
    """验证上传落盘失败或处理异常时，统一报错且不遗留临时文件和会话"""

    def _count_files(self, directory):
        """统计目录中的非 .gitkeep 文件数"""
        return len([
            f for f in os.listdir(directory)
            if not f.startswith(".")
        ])

    def _count_upload_files(self):
        return self._count_files(cfg.UPLOAD_DIR)

    def _count_temp_files(self):
        return self._count_files(cfg.TEMP_DIR)

    def test_upload_save_disk_failure(self, client, token):
        """file.save 抛 OSError 时应返回 500、统一 JSON、不遗留文件和会话"""
        before_upload = self._count_upload_files()
        before_temp = self._count_temp_files()
        before_sessions = len(processors)

        with patch("werkzeug.datastructures.FileStorage.save",
                   side_effect=OSError("No space left on device")):
            res = upload_photo(client, token)

        assert res.status_code == 500
        data = res.get_json()
        assert "error" in data
        assert "No space left" not in data["error"]
        assert "内部错误" in data["error"]

        assert self._count_upload_files() == before_upload, "上传失败后不应遗留上传文件"
        assert self._count_temp_files() == before_temp, "上传失败后不应遗留临时文件"
        assert len(processors) == before_sessions, "上传失败后不应遗留 processor"
        assert len(session_timestamps) == before_sessions

    def test_upload_imread_failure_cleans_file(self, client, token):
        """cv2.imread 返回 None 时应清理暂存文件并返回 400"""
        before_upload = self._count_upload_files()
        before_temp = self._count_temp_files()

        with patch("cv2.imread", return_value=None):
            res = upload_photo(client, token)

        assert res.status_code == 400
        assert "无法解析图片" in res.get_json()["error"]
        assert self._count_upload_files() == before_upload
        assert self._count_temp_files() == before_temp, "imread 失败后应清理临时暂存文件"

    def test_upload_processing_exception_cleans_up(self, client, token):
        """加载图片后处理抛异常时应清理文件、会话并返回 500"""
        before_upload = self._count_upload_files()
        before_temp = self._count_temp_files()
        before_sessions = len(processors)

        with patch("app.IDPhotoProcessor.load_image",
                   side_effect=RuntimeError("model load failed")):
            res = upload_photo(client, token)

        assert res.status_code == 500
        data = res.get_json()
        assert "error" in data
        assert "model load failed" not in data["error"]

        assert self._count_upload_files() == before_upload
        assert self._count_temp_files() == before_temp, "处理失败后不应遗留临时文件"
        assert len(processors) == before_sessions

    def test_upload_base64_encoding_exception_cleans_up(self, client, token):
        """image_to_base64 抛异常时应清理文件、会话并返回 500"""
        before_upload = self._count_upload_files()
        before_temp = self._count_temp_files()
        before_sessions = len(processors)

        with patch("app.image_to_base64",
                   side_effect=RuntimeError("encoding failed")):
            res = upload_photo(client, token)

        assert res.status_code == 500
        assert "error" in res.get_json()
        assert self._count_upload_files() == before_upload
        assert self._count_temp_files() == before_temp
        assert len(processors) == before_sessions

    def test_successful_upload_moves_from_temp_to_upload(self, client, token):
        """上传成功后，文件应从 TEMP_DIR 移入 UPLOAD_DIR，TEMP_DIR 不应残留"""
        before_upload = self._count_upload_files()
        before_temp = self._count_temp_files()

        res = upload_photo(client, token)
        assert res.status_code == 200
        data = res.get_json()
        sid = data["session_id"]
        assert sid

        assert self._count_upload_files() == before_upload + 1, \
            "上传成功后文件应在 UPLOAD_DIR"
        assert self._count_temp_files() == before_temp, \
            "上传成功后 TEMP_DIR 不应残留暂存文件"

        expected_file = os.path.join(cfg.UPLOAD_DIR, f"{sid}.jpg")
        assert os.path.exists(expected_file), \
            f"上传目录中应存在 {expected_file}"

    def test_upload_temp_dir_actually_used(self, client, token):
        """验证上传过程确实写入了 TEMP_DIR（通过 mock move 捕获暂存路径）"""
        captured = {}

        original_save = None
        from werkzeug.datastructures import FileStorage
        original_save = FileStorage.save

        def capture_save(self_fp, dst, *args, **kwargs):
            captured["temp_path"] = dst
            return original_save(self_fp, dst, *args, **kwargs)

        with patch.object(FileStorage, "save", capture_save):
            res = upload_photo(client, token)

        assert res.status_code == 200
        assert "temp_path" in captured, "应捕获到文件保存路径"
        temp_path = captured["temp_path"]
        assert cfg.TEMP_DIR in temp_path, \
            f"文件应先写入 TEMP_DIR ({cfg.TEMP_DIR})，实际写入: {temp_path}"
        assert not os.path.exists(temp_path), \
            "上传成功后暂存文件应已被移走"

    def test_export_failure_cleans_output(self, client, token):
        """导出保存失败时应清理输出文件并返回 500"""
        sid = self._upload_and_get_sid(client, token)

        output_files_before = self._count_files(cfg.OUTPUT_DIR)

        with patch("app.IDPhotoProcessor.save_result", return_value=False):
            res = client.post("/api/export",
                              json={"session_id": sid, "format": "jpg"},
                              headers=auth_header(token))

        assert res.status_code == 500
        assert "error" in res.get_json()

        output_files_after = self._count_files(cfg.OUTPUT_DIR)
        assert output_files_after == output_files_before, "导出失败后不应遗留输出文件"

    def _upload_and_get_sid(self, client, token):
        res = upload_photo(client, token)
        assert res.status_code == 200
        return res.get_json()["session_id"]
