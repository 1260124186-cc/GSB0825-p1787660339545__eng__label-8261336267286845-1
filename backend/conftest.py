"""
pytest 全局配置

1. 存储隔离：在导入 app/models 之前，将数据库与上传/导出目录重定向到
   独立临时目录（两者均在 import 时读取环境变量，conftest 先于测试模块加载，
   时序上保证生效）。测试因此绝不会删除或污染本地开发数据
   （backend/users.db、backend/uploads/、backend/output/）。
2. 会话隔离：每个用例前后清空内存会话，
   避免跨用例累积触发 MAX_SESSIONS 上限导致 503。
"""

import os
import tempfile

# ---- 必须在导入 app/models 之前完成路径重定向 ----
TEST_ROOT = tempfile.mkdtemp(prefix="idphoto-test-")
os.environ["DB_PATH"] = os.path.join(TEST_ROOT, "users.db")
os.environ["UPLOAD_DIR"] = os.path.join(TEST_ROOT, "uploads")
os.environ["OUTPUT_DIR"] = os.path.join(TEST_ROOT, "output")
os.makedirs(os.environ["UPLOAD_DIR"], exist_ok=True)
os.makedirs(os.environ["OUTPUT_DIR"], exist_ok=True)

import pytest  # noqa: E402

from app import processors, session_timestamps  # noqa: E402


@pytest.fixture(autouse=True)
def clean_sessions():
    processors.clear()
    session_timestamps.clear()
    yield
    processors.clear()
    session_timestamps.clear()
