"""
pytest 全局夹具（conftest）

后端使用模块级全局字典 ``processors`` / ``session_timestamps`` 维护会话状态。
在同一进程内跑多个测试文件时，这些全局状态会跨用例累积，测试环境下
``MAX_SESSIONS`` 较小（TestingConfig 为 10），累积后新上传会命中会话上限
而返回 503，导致本可通过的用例失败。

此处提供一个自动生效的夹具，在每个用例前后清空进程内会话状态，
保证用例之间相互隔离。仅清理内存状态，不改变任何业务逻辑。
"""

import pytest

import app as app_module


@pytest.fixture(autouse=True)
def _reset_session_state():
    app_module.processors.clear()
    app_module.session_timestamps.clear()
    yield
    app_module.processors.clear()
    app_module.session_timestamps.clear()
