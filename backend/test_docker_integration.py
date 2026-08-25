"""
智能证件照制作系统 - Docker Compose 真实容器集成测试

在隔离环境中：
1. 使用自定义端口启动 docker compose
2. 探测健康检查接口
3. 验证非 root 用户在挂载数据卷中创建数据库
4. 验证注册/登录最小 API 流程
5. 测试结束后自动清理容器和卷

默认跳过（较慢），通过设置环境变量 RUN_DOCKER_TESTS=1 运行：
    RUN_DOCKER_TESTS=1 pytest test_docker_integration.py -v
"""

import os
import time
import json
import uuid
import shutil
import socket
import subprocess
import urllib.request
import urllib.error

import pytest

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND_DIR = os.path.join(PROJECT_DIR, "backend")
COMPOSE_FILE = os.path.join(PROJECT_DIR, "docker-compose.yml")

RUN_DOCKER = os.getenv("RUN_DOCKER_TESTS", "0") == "1"


def _free_port():
    """获取一个当前空闲的 TCP 端口"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _docker_available():
    """检查 docker daemon 是否运行且 docker compose 可用"""
    try:
        subprocess.run(
            ["docker", "compose", "version"],
            capture_output=True, check=True, timeout=10,
        )
        subprocess.run(
            ["docker", "info"],
            capture_output=True, check=True, timeout=15,
        )
        return True
    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
        return False


DOCKER_AVAILABLE = _docker_available()

skip_reason = ""
if not RUN_DOCKER:
    skip_reason = "Docker 集成测试默认跳过，设置 RUN_DOCKER_TESTS=1 运行"
elif not DOCKER_AVAILABLE:
    skip_reason = "Docker daemon 未运行或 docker compose 不可用"


@pytest.mark.skipif(bool(skip_reason), reason=skip_reason)
class TestDockerComposeIntegration:
    """在真实 Docker 容器中验证端口、健康检查、数据库卷和最小 API"""

    @pytest.fixture(autouse=True)
    def _compose_stack(self):
        """启动 docker compose 栈，测试结束后清理"""
        self.project = f"idphoto-test-{uuid.uuid4().hex[:8]}"
        self.backend_port = _free_port()
        self.frontend_port = _free_port()
        self.container_port = _free_port()

        env = os.environ.copy()
        env.update({
            "BACKEND_PORT": str(self.backend_port),
            "FRONTEND_PORT": str(self.frontend_port),
            "PORT": str(self.container_port),
            "APP_ENV": "production",
            "LOG_LEVEL": "INFO",
            "JWT_SECRET": "test-jwt-secret-for-docker-integration",
            "SECRET_KEY": "test-secret-key-for-docker-integration",
        })

        self.env = env
        self.base_url = f"http://localhost:{self.backend_port}"

        setup_error = None
        try:
            self._compose("up", "--build", "-d", timeout=300)
            self._wait_for_healthy(timeout=120)
        except Exception as e:
            setup_error = e
            raise
        finally:
            if setup_error is not None:
                self._safe_compose_down()

        yield
        self._safe_compose_down()

    def _safe_compose_down(self):
        """清理容器和卷，失败时仅记录警告不抛异常"""
        try:
            self._compose("down", "-v", "--remove-orphans", timeout=60)
        except Exception as e:
            import warnings
            warnings.warn(f"docker compose down 清理失败（可手动执行 docker compose -p {self.project} down -v）: {e}")

    def _compose(self, *args, timeout=120):
        """执行 docker compose 命令"""
        cmd = [
            "docker", "compose",
            "-p", self.project,
            "-f", COMPOSE_FILE,
        ] + list(args)
        result = subprocess.run(
            cmd, capture_output=True, text=True,
            timeout=timeout, env=self.env, cwd=PROJECT_DIR,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"docker compose {' '.join(args)} failed (exit {result.returncode}):\n"
                f"STDOUT: {result.stdout}\nSTDERR: {result.stderr}"
            )
        return result

    def _wait_for_healthy(self, timeout=120):
        """轮询健康检查接口直到成功或超时"""
        deadline = time.time() + timeout
        last_error = None
        while time.time() < deadline:
            try:
                req = urllib.request.Request(f"{self.base_url}/api/health")
                with urllib.request.urlopen(req, timeout=5) as resp:
                    if resp.status == 200:
                        data = json.loads(resp.read().decode("utf-8"))
                        if data.get("status") == "ok":
                            return data
            except (urllib.error.URLError, ConnectionError, OSError,
                    json.JSONDecodeError, TimeoutError) as e:
                last_error = e
            time.sleep(2)
        raise TimeoutError(
            f"服务在 {timeout}s 内未就绪，最后错误: {last_error}"
        )

    def _api_post(self, path, body=None, token=None):
        """发送 POST JSON 请求"""
        url = f"{self.base_url}{path}"
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        data = json.dumps(body).encode("utf-8") if body else None
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))

    # ---- 测试用例 ----

    def test_health_endpoint_on_custom_port(self):
        """健康检查应在自定义映射端口上返回 200 ok，且 OpenCV 检查通过"""
        req = urllib.request.Request(f"{self.base_url}/api/health")
        with urllib.request.urlopen(req, timeout=10) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))

        assert data["status"] == "ok"
        assert data["service"] == "智能证件照制作系统"
        assert "checks" in data
        assert data["checks"]["service"] == "ok"
        assert data["checks"]["opencv"] == "ok"
        assert "version" in data

    def test_container_port_env_applied(self):
        """容器内应使用自定义的 PORT 环境变量（通过 gunicorn 绑定端口验证）

        后端映射到 self.backend_port，容器内监听 self.container_port。
        如果 gunicorn 没有使用 ${PORT}，端口映射将不匹配，健康检查会失败。
        健康检查已在 fixture 中通过，这里额外验证 compose 配置。
        """
        result = self._compose("config")
        config_text = result.stdout
        assert f'target: {self.container_port}' in config_text or \
               f'"{self.container_port}"' in config_text, \
            f"compose 配置中容器侧端口应为 {self.container_port}"

    def test_non_root_user_creates_database_in_volume(self):
        """非 root 用户（appuser）应能在挂载的数据卷中创建数据库文件"""
        result = self._compose("exec", "-T", "backend", "id")
        id_output = result.stdout
        assert "appuser" in id_output, \
            f"容器应以 appuser 身份运行，实际: {id_output}"
        assert "uid=0" not in id_output.split()[0], \
            f"容器不应以 root 运行，实际: {id_output}"

        result = self._compose(
            "exec", "-T", "backend",
            "sh", "-c", "ls -la /app/data/ && test -f /app/data/users.db && echo DB_EXISTS"
        )
        assert "DB_EXISTS" in result.stdout, \
            f"数据库文件应在 /app/data/users.db 中创建，输出:\n{result.stdout}"

        result = self._compose(
            "exec", "-T", "backend",
            "sh", "-c", "stat -c '%U:%G' /app/data/users.db"
        )
        owner = result.stdout.strip()
        assert "appuser" in owner, \
            f"数据库文件应由 appuser 拥有，实际: {owner}"

    def test_register_and_login_flow(self):
        """通过 HTTP 验证注册→登录最小流程"""
        username = f"dockeruser_{uuid.uuid4().hex[:6]}"
        password = "testpass123456"

        status, data = self._api_post("/api/register", {
            "username": username,
            "password": password,
        })
        assert status == 201, f"注册失败: {data}"
        assert data.get("message") == "注册成功"

        status, data = self._api_post("/api/login", {
            "username": username,
            "password": password,
        })
        assert status == 200, f"登录失败: {data}"
        assert "token" in data
        assert data["username"] == username

    def test_temp_dir_exists_and_writable_in_container(self):
        """容器内 TEMP_DIR 应存在且 appuser 可写"""
        result = self._compose(
            "exec", "-T", "backend",
            "sh", "-c",
            "test -d /app/temp && test -w /app/temp && echo TEMP_OK"
        )
        assert "TEMP_OK" in result.stdout, \
            f"TEMP_DIR 应存在且可写，输出:\n{result.stdout}"

    def test_uploads_and_output_dirs_writable(self):
        """容器内 UPLOAD_DIR 和 OUTPUT_DIR 应存在且 appuser 可写"""
        result = self._compose(
            "exec", "-T", "backend",
            "sh", "-c",
            "test -d /app/uploads && test -w /app/uploads && "
            "test -d /app/output && test -w /app/output && echo DIRS_OK"
        )
        assert "DIRS_OK" in result.stdout, \
            f"UPLOAD_DIR/OUTPUT_DIR 应存在且可写，输出:\n{result.stdout}"

    def test_healthcheck_does_not_load_mediapipe(self):
        """健康检查应快速响应（不加载 AI 模型）"""
        start = time.time()
        req = urllib.request.Request(f"{self.base_url}/api/health")
        with urllib.request.urlopen(req, timeout=10) as resp:
            assert resp.status == 200
        elapsed = time.time() - start
        assert elapsed < 5.0, \
            f"健康检查耗时 {elapsed:.1f}s，可能加载了 AI 模型（应 < 5s）"
