"""
pytest 全局配置：
- 在导入应用代码之前把数据目录（上传/导出/临时/数据库）重定向到系统临时目录，
  测试不会在仓库目录下产生 uploads/output/tmp/users.db 残留
- 每个用例前后清空内存中的会话处理器与数据目录，保证用例相互隔离
"""

import os
import shutil
import tempfile

# ---- 必须在 import app / config / models 之前设置环境变量 ----
_TEST_DATA_DIR = tempfile.mkdtemp(prefix="idphoto-pytest-")
os.environ.setdefault("APP_ENV", "testing")
os.environ["LOG_LEVEL"] = "ERROR"
os.environ["UPLOAD_DIR"] = os.path.join(_TEST_DATA_DIR, "uploads")
os.environ["OUTPUT_DIR"] = os.path.join(_TEST_DATA_DIR, "output")
os.environ["TMP_DIR"] = os.path.join(_TEST_DATA_DIR, "tmp")
os.environ["DB_PATH"] = os.path.join(_TEST_DATA_DIR, "users.db")

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_runtime_state():
    """每个用例前后清理运行时状态，避免会话处理器和磁盘文件跨用例累积"""
    import app as app_module
    from config import get_config
    cfg = get_config()

    app_module.processors.clear()
    app_module.session_timestamps.clear()
    yield
    app_module.processors.clear()
    app_module.session_timestamps.clear()
    for directory in (cfg.UPLOAD_DIR, cfg.OUTPUT_DIR, cfg.TMP_DIR):
        if not os.path.isdir(directory):
            continue
        for name in os.listdir(directory):
            path = os.path.join(directory, name)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass


def pytest_sessionfinish(session, exitstatus):
    """全部测试结束后删除临时数据目录"""
    shutil.rmtree(_TEST_DATA_DIR, ignore_errors=True)
