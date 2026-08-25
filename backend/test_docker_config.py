"""
智能证件照制作系统 - Docker 配置、环境变量一致性和最小启动验证

验证：
1. Dockerfile 中端口、健康检查、启动命令都读取环境变量
2. docker-compose.yml 中端口映射、健康检查、卷挂载使用同一套变量
3. .dockerignore 排除测试文件、缓存、临时文件和上传图片
4. 应用配置从环境变量读取 PORT / TEMP_DIR / DATA_DIR / DB_PATH 等
5. 健康检查接口在自定义端口上可访问
"""

import os
import re
import pytest

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(BASE_DIR)
DOCKERFILE_PATH = os.path.join(BASE_DIR, "Dockerfile")
COMPOSE_PATH = os.path.join(PROJECT_DIR, "docker-compose.yml")
DOCKERIGNORE_PATH = os.path.join(BASE_DIR, ".dockerignore")
CONFIG_PATH = os.path.join(BASE_DIR, "config.py")


def _read(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


# ============ Dockerfile 验证 ============

class TestDockerfile:
    """验证 Dockerfile 中端口、健康检查、目录都使用环境变量"""

    def setup_method(self):
        self.content = _read(DOCKERFILE_PATH)

    def test_creates_all_runtime_directories(self):
        """Dockerfile 应创建 uploads/output/temp/data 四个运行时目录"""
        for d in ["uploads", "output", "temp", "data"]:
            assert f"/app/{d}" in self.content, f"Dockerfile 未创建 /app/{d} 目录"

    def test_env_includes_port(self):
        """Dockerfile ENV 应包含 PORT"""
        assert re.search(r"ENV\s+.*\bPORT=", self.content, re.DOTALL), \
            "Dockerfile ENV 中未定义 PORT"

    def test_env_includes_temp_dir(self):
        """Dockerfile ENV 应包含 TEMP_DIR"""
        assert "TEMP_DIR=" in self.content, "Dockerfile ENV 中未定义 TEMP_DIR"

    def test_env_includes_data_dir(self):
        """Dockerfile ENV 应包含 DATA_DIR"""
        assert "DATA_DIR=" in self.content, "Dockerfile ENV 中未定义 DATA_DIR"

    def test_env_does_not_hardcode_db_path(self):
        """Dockerfile 不应硬编码 DB_PATH，应由 config.py 从 DATA_DIR 推导"""
        assert "DB_PATH=" not in self.content, \
            "Dockerfile 不应硬编码 DB_PATH，应让 config.py 从 DATA_DIR 推导"

    def test_healthcheck_uses_port_env(self):
        """HEALTHCHECK 必须使用 ${PORT} 而非硬编码端口"""
        hc_lines = [
            line for line in self.content.splitlines()
            if "curl" in line and "health" in line
        ]
        assert hc_lines, "未找到 HEALTHCHECK curl 命令"
        hc = hc_lines[0]
        assert "${PORT}" in hc, f"HEALTHCHECK 未使用 ${{PORT}}: {hc}"
        assert "localhost:5000" not in hc, f"HEALTHCHECK 仍硬编码 5000: {hc}"

    def test_cmd_uses_host_port_env(self):
        """CMD 启动 gunicorn 必须通过 ${HOST}:${PORT} 绑定"""
        cmd_lines = [
            l for l in self.content.splitlines()
            if l.strip().startswith("CMD ") and "gunicorn" in l
        ]
        assert cmd_lines, "未找到 gunicorn CMD 指令"
        cmd = cmd_lines[0]
        assert "${HOST}" in cmd, f"CMD 未使用 ${{HOST}}: {cmd}"
        assert "${PORT}" in cmd, f"CMD 未使用 ${{PORT}}: {cmd}"
        assert "--bind" in cmd, f"CMD 中 gunicorn 未使用 --bind: {cmd}"

    def test_runs_as_non_root(self):
        """容器应以非 root 用户运行"""
        assert "USER appuser" in self.content, "Dockerfile 未切换到非 root 用户"

    def test_installs_curl_for_healthcheck(self):
        """应安装 curl 用于健康检查"""
        assert "curl" in self.content, "Dockerfile 未安装 curl"


# ============ docker-compose.yml 验证 ============

class TestDockerCompose:
    """验证 docker-compose.yml 与 Dockerfile 使用同一套环境变量"""

    def setup_method(self):
        self.content = _read(COMPOSE_PATH)

    def test_port_mapping_uses_port_env(self):
        """端口映射的容器侧必须使用 ${PORT} 而非硬编码 5000"""
        port_lines = [
            l for l in self.content.splitlines()
            if "${BACKEND_PORT" in l or "published" in l
        ]
        assert port_lines, "未找到端口映射配置"
        mapping = port_lines[0]
        assert "${PORT:-5000}" in mapping, \
            f"端口映射容器侧未使用 ${{PORT}}: {mapping.strip()}"

    def test_healthcheck_uses_port_env(self):
        """compose healthcheck 必须使用容器内的 $PORT（$$ 转义）"""
        hc_lines = [
            l for l in self.content.splitlines()
            if "curl" in l and "health" in l
        ]
        assert hc_lines, "未找到后端 healthcheck"
        hc = hc_lines[0]
        assert "$${PORT}" in hc, \
            f"compose healthcheck 未使用 $$PORT（容器内变量）: {hc.strip()}"
        assert "localhost:5000" not in hc, \
            f"compose healthcheck 仍硬编码 5000: {hc.strip()}"

    def test_volume_uses_upload_dir_env(self):
        """uploads 卷挂载目标应使用 ${UPLOAD_DIR}"""
        assert "${UPLOAD_DIR:-/app/uploads}" in self.content, \
            "uploads 卷未使用 $UPLOAD_DIR"

    def test_volume_uses_output_dir_env(self):
        """output 卷挂载目标应使用 ${OUTPUT_DIR}"""
        assert "${OUTPUT_DIR:-/app/output}" in self.content, \
            "output 卷未使用 $OUTPUT_DIR"

    def test_volume_uses_data_dir_env(self):
        """data 卷挂载目标应使用 ${DATA_DIR}"""
        assert "${DATA_DIR:-/app/data}" in self.content, \
            "data 卷未使用 $DATA_DIR"

    def test_env_passes_temp_dir(self):
        """environment 中应传递 TEMP_DIR"""
        assert "TEMP_DIR=" in self.content, \
            "docker-compose 未传递 TEMP_DIR 环境变量"

    def test_env_passes_data_dir(self):
        """environment 中应传递 DATA_DIR"""
        assert "DATA_DIR=" in self.content, \
            "docker-compose 未传递 DATA_DIR 环境变量"

    def test_env_does_not_hardcode_db_path(self):
        """docker-compose 不应硬编码 DB_PATH，应由应用从 DATA_DIR 推导"""
        assert "DB_PATH=" not in self.content, \
            "docker-compose 不应硬编码 DB_PATH，应让 config.py 从 DATA_DIR 推导"

    def test_config_derives_db_path_from_data_dir(self, monkeypatch, tmp_path):
        """config.py 应在 DB_PATH 未设置时从 DATA_DIR 推导"""
        data_dir = str(tmp_path / "mydata")
        monkeypatch.setenv("DATA_DIR", data_dir)
        monkeypatch.delenv("DB_PATH", raising=False)
        monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "u"))
        monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "o"))
        monkeypatch.setenv("TEMP_DIR", str(tmp_path / "t"))
        import importlib
        import config as config_module
        importlib.reload(config_module)
        cfg = config_module.get_config()
        assert cfg.DB_PATH == os.path.join(data_dir, "users.db")

    def test_frontend_depends_on_backend_healthy(self):
        """前端应在后端健康后才启动"""
        assert "condition: service_healthy" in self.content, \
            "前端未等待后端健康检查通过"


# ============ .dockerignore 验证 ============

class TestDockerignore:
    """验证 .dockerignore 排除测试、缓存、临时文件和上传图片"""

    def setup_method(self):
        self.content = _read(DOCKERIGNORE_PATH)
        self.lines = {
            l.strip() for l in self.content.splitlines()
            if l.strip() and not l.strip().startswith("#")
        }

    def test_excludes_test_files(self):
        """应排除 test_*.py 测试文件"""
        assert "test_*.py" in self.lines, ".dockerignore 未排除 test_*.py"

    def test_excludes_dev_requirements(self):
        """应排除 requirements-dev.txt"""
        assert "requirements-dev.txt" in self.lines, \
            ".dockerignore 未排除 requirements-dev.txt"

    def test_excludes_pytest_cache(self):
        """应排除 .pytest_cache"""
        assert ".pytest_cache/" in self.lines, ".dockerignore 未排除 .pytest_cache/"

    def test_excludes_pycache(self):
        """应排除 __pycache__"""
        assert "__pycache__/" in self.lines, ".dockerignore 未排除 __pycache__/"

    def test_excludes_venv(self):
        """应排除虚拟环境"""
        assert ".venv/" in self.lines or "venv/" in self.lines, \
            ".dockerignore 未排除虚拟环境"

    def test_excludes_upload_contents(self):
        """应排除 uploads 目录内容（保留 .gitkeep）"""
        assert "uploads/*" in self.lines, ".dockerignore 未排除 uploads/*"
        assert "!uploads/.gitkeep" in self.lines, ".dockerignore 未保留 uploads/.gitkeep"

    def test_excludes_output_contents(self):
        """应排除 output 目录内容"""
        assert "output/*" in self.lines, ".dockerignore 未排除 output/*"
        assert "!output/.gitkeep" in self.lines

    def test_excludes_temp_contents(self):
        """应排除 temp 目录内容"""
        assert "temp/*" in self.lines, ".dockerignore 未排除 temp/*"
        assert "!temp/.gitkeep" in self.lines

    def test_excludes_data_contents(self):
        """应排除 data 目录内容（数据库文件）"""
        assert "data/*" in self.lines, ".dockerignore 未排除 data/*"
        assert "!data/.gitkeep" in self.lines

    def test_excludes_db_files(self):
        """应排除 .db 数据库文件"""
        assert "*.db" in self.lines, ".dockerignore 未排除 *.db"

    def test_excludes_env_file(self):
        """应排除 .env 但保留 .env.example"""
        assert ".env" in self.lines, ".dockerignore 未排除 .env"
        assert "!.env.example" in self.lines, ".dockerignore 未保留 .env.example"

    def test_excludes_coverage(self):
        """应排除覆盖率文件"""
        assert ".coverage" in self.lines, ".dockerignore 未排除 .coverage"
        assert "htmlcov/" in self.lines, ".dockerignore 未排除 htmlcov/"


# ============ 配置模块环境变量验证 ============

class TestConfigEnvVars:
    """验证 config.py 从环境变量读取所有关键配置"""

    def test_config_reads_port_from_env(self, monkeypatch, tmp_path):
        """PORT 环境变量应被 config 读取"""
        monkeypatch.setenv("PORT", "9999")
        monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
        monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
        monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "output"))
        monkeypatch.setenv("TEMP_DIR", str(tmp_path / "temp"))
        import importlib
        import config as config_module
        importlib.reload(config_module)
        cfg = config_module.get_config()
        assert cfg.PORT == 9999

    def test_config_reads_temp_dir_from_env(self, monkeypatch, tmp_path):
        """TEMP_DIR 环境变量应被 config 读取并自动创建"""
        temp_dir = str(tmp_path / "custom_temp")
        monkeypatch.setenv("TEMP_DIR", temp_dir)
        monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
        import importlib
        import config as config_module
        importlib.reload(config_module)
        cfg = config_module.get_config()
        assert cfg.TEMP_DIR == temp_dir
        assert os.path.isdir(temp_dir), "TEMP_DIR 目录应被自动创建"

    def test_config_reads_data_dir_and_db_path(self, monkeypatch, tmp_path):
        """DATA_DIR 和 DB_PATH 环境变量应被 config 读取"""
        data_dir = str(tmp_path / "custom_data")
        db_path = str(tmp_path / "custom_data" / "my.db")
        monkeypatch.setenv("DATA_DIR", data_dir)
        monkeypatch.setenv("DB_PATH", db_path)
        monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
        monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "output"))
        monkeypatch.setenv("TEMP_DIR", str(tmp_path / "temp"))
        import importlib
        import config as config_module
        importlib.reload(config_module)
        cfg = config_module.get_config()
        assert cfg.DATA_DIR == data_dir
        assert cfg.DB_PATH == db_path
        assert os.path.isdir(data_dir), "DATA_DIR 目录应被自动创建"

    def test_config_creates_all_directories(self, monkeypatch, tmp_path):
        """get_config() 应自动创建 UPLOAD/OUTPUT/TEMP/DATA 目录"""
        dirs = {
            "UPLOAD_DIR": tmp_path / "u",
            "OUTPUT_DIR": tmp_path / "o",
            "TEMP_DIR": tmp_path / "t",
            "DATA_DIR": tmp_path / "d",
        }
        for key, val in dirs.items():
            monkeypatch.setenv(key, str(val))
        monkeypatch.setenv("DB_PATH", str(dirs["DATA_DIR"] / "x.db"))
        import importlib
        import config as config_module
        importlib.reload(config_module)
        cfg = config_module.get_config()
        for key, val in dirs.items():
            assert os.path.isdir(str(val)), f"{key} 目录应被自动创建"
