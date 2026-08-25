# 智能证件照制作系统

基于 **OpenCV + MediaPipe** 的智能证件照制作系统，提供 Web 界面与 REST API：上传照片后自动检测人脸，支持背景替换（蓝底/白底/红底）、眼镜消除、画质增强、标准尺寸裁剪、一键处理与导出，并带用户注册登录和操作历史记录。

- **后端**：Python 3.10+ / Flask / OpenCV / MediaPipe / Gunicorn / SQLite
- **前端**：原生 HTML + CSS + JavaScript（Nginx 托管，反向代理后端 API）
- **部署**：Docker + Docker Compose

---

## 目录

- [一键启动（Docker）](#一-一键启动docker-推荐)
- [本地开发启动](#二-本地开发启动)
- [环境变量配置](#三-环境变量配置)
- [健康检查与最小验证流程](#四-健康检查与最小验证流程)
- [运行测试](#五-运行测试)
- [项目结构](#六-项目结构)
- [API 接口概览](#七-api-接口概览)
- [常见问题](#八-常见问题)

---

## 一、一键启动（Docker，推荐）

前置要求：已安装 Docker 与 Docker Compose（Docker Desktop 自带）。

```bash
# 1. 获取代码
git clone <repo-url>
cd Odysseus

# 2.（可选）自定义端口、密钥等配置
cp .env.example .env
#   编辑 .env，例如把 FRONTEND_PORT 改成 8080

# 3. 构建并启动（后台运行）
docker compose up --build -d

# 4. 查看服务状态（backend 健康检查通过后 frontend 才会启动）
docker compose ps
```

启动后：

以下为默认端口；若在 `.env` 中改过 `FRONTEND_PORT` / `BACKEND_PORT`，地址端口同步替换（下文验证命令均从变量取地址）：

| 服务 | 默认地址 | 说明 |
|------|------|------|
| 前端页面 | http://localhost:8081 | 浏览器访问，首次使用先注册账号 |
| 后端 API | http://localhost:5000 | 直连验证用；前端通过 Nginx 代理 `/api/` |
| 健康检查 | http://localhost:5000/api/health | 无需认证 |

常用命令：

```bash
docker compose logs -f backend   # 查看后端日志
docker compose down              # 停止并移除容器
docker compose down -v           # 同时删除数据卷（清空上传图片与数据库）
```

> 上传图片、SQLite 数据库持久化在 Docker 数据卷 `backend-data` 中，容器重建不丢失。

---

## 二、本地开发启动

前置要求：**Python 3.10 或更高版本**（代码使用 PEP 604 类型注解）。

```bash
cd backend

# 1. 创建并激活虚拟环境
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 2. 安装依赖
#    推荐：用锁文件精确安装运行时依赖（与 Docker 镜像完全一致，
#    --no-deps 可避免 mediapipe 额外拉取 GUI 版 OpenCV，保证只有一个 headless cv2）：
pip install --no-deps -r requirements-lock.txt
#    开发/测试再安装测试工具：
pip install -r requirements-dev.txt

# 3. 启动开发服务器（Flask 自带服务器，代码改动可重启生效）
python app.py
# 或用生产同款 WSGI 服务器：
gunicorn --bind 0.0.0.0:5000 --workers 1 --threads 4 --timeout 120 app:app
```

服务默认监听 `http://0.0.0.0:5000`。本地开发不启动前端容器时，可直接用 API 调试，或用 `docker compose up frontend-admin` 单独启动前端。

> 注意：不要直接 `pip install -r requirements.txt` 后再加装测试依赖——mediapipe 的依赖元数据声明了 GUI 版 `opencv-contrib-python`，直接解析安装会与 headless 版共存，二者互相覆盖 `cv2` 文件（OpenCV 官方不支持两个发行包共存）。锁文件 + `--no-deps` 是规避方式，Docker 镜像同样如此安装。

依赖文件说明：

| 文件 | 内容 |
|------|------|
| `backend/requirements.txt` | 运行时**直接依赖**清单（`==` 锁版本），用于声明依赖来源 |
| `backend/requirements-lock.txt` | 运行时依赖的**完整传递依赖锁版本**（pip freeze 生成）。Docker 镜像和推荐本地流程均用 `pip install --no-deps -r requirements-lock.txt` 安装，环境完全可复现 |
| `backend/requirements-dev.txt` | **开发/测试工具**（pytest、pytest-cov），不含运行时依赖，需在锁文件安装后再装 |

---

## 三、环境变量配置

所有配置项均有合理默认值，**不设置任何环境变量也能直接启动**。

- Docker Compose：复制根目录 `.env.example` 为 `.env` 后修改（compose 自动读取）。
- 本地开发：复制 `backend/.env.example` 为 `backend/.env`，或直接 export 环境变量。

| 变量名 | 默认值 | 说明 |
|--------|--------|------|
| `APP_ENV` | `production` | 运行环境：`development` / `testing` / `production` |
| `HOST` | `0.0.0.0` | 服务监听地址 |
| `PORT` | `5000` | 服务监听端口（容器内） |
| `LOG_LEVEL` | `INFO` | 日志级别：`DEBUG` / `INFO` / `WARNING` / `ERROR` |
| `UPLOAD_DIR` | `./uploads`（容器内 `/app/data/uploads`） | 上传原图保存目录 |
| `OUTPUT_DIR` | `./output`（容器内 `/app/data/output`） | 输出文件目录 |
| `TMP_DIR` | `./tmp`（容器内 `/app/data/tmp`） | 临时文件目录（导出暂存，用后即删） |
| `DB_PATH` | `./users.db`（容器内 `/app/data/users.db`） | SQLite 数据库文件路径 |
| `MAX_FILE_SIZE` | `10485760` | 最大上传大小（字节），默认 10MB |
| `MIN_IMAGE_SIZE` | `100` | 最小图片边长（像素） |
| `MAX_IMAGE_SIZE` | `8000` | 最大图片边长（像素） |
| `MAX_SESSIONS` | `100` | 最大并发会话数 |
| `SESSION_EXPIRE_SECONDS` | `1800` | 会话过期时间（秒），过期后自动清理文件 |
| `SESSION_CLEANUP_INTERVAL` | `300` | 过期会话清理间隔（秒） |
| `FACE_DETECTION_CONFIDENCE` | `0.5` | 人脸检测置信度阈值 |
| `JWT_SECRET` | 内置默认值 | JWT 签名密钥，**生产环境务必修改** |
| `JWT_EXPIRE_SECONDS` | `86400` | 登录 Token 有效期（秒），默认 24 小时 |
| `FRONTEND_PORT` | `8081` | （仅 Compose）前端页面宿主机端口 |
| `BACKEND_PORT` | `5000` | （仅 Compose）后端 API 宿主机端口 |
| `BACKEND_CONTAINER_PORT` | `5000` | （仅 Compose）后端容器内部监听端口，同时是 Nginx 反代上游端口；健康检查自动跟随，一般无需修改 |

日志与隐私说明：日志只记录会话 ID（sid）、操作类型、文件大小等元信息，**不会输出用户上传的照片内容或 base64 图像数据**；处理失败时服务端日志包含异常堆栈，返回给前端的是友好错误提示。

---

## 四、健康检查与最小验证流程

服务启动后，按以下步骤确认部署正常。

**先统一定义服务地址（所有验证命令都从该变量取地址，改端口只需改这里一次）：**

```bash
# 后端地址：端口与 docker compose 的 BACKEND_PORT 保持一致（默认 5000）。
# 若启动时设置了 BACKEND_PORT=5001，这里同样 export BACKEND_PORT=5001 即可。
BACKEND_PORT="${BACKEND_PORT:-5000}"
BASE="http://localhost:${BACKEND_PORT}"
# 前端地址：端口与 FRONTEND_PORT 保持一致（默认 8081）
FRONTEND_PORT="${FRONTEND_PORT:-8081}"
```

> 本地用 `python app.py` / `gunicorn` 直接启动时，`BACKEND_PORT` 应为服务实际监听端口（默认 5000）。

**1. 健康检查（确认服务与基础图片处理依赖可用）**

```bash
curl "$BASE/api/health"
```

正常返回（HTTP 200）：

```json
{
  "status": "ok",
  "service": "智能证件照制作系统",
  "checks": {
    "web": "ok",
    "numpy": "1.26.4",
    "opencv": "4.10.0",
    "mediapipe": "0.10.18",
    "image_codec": "ok",
    "storage": "ok"
  }
}
```

- `image_codec`：用 16×16 极小图片验证 OpenCV/numpy 编解码可用（毫秒级，**不执行人脸检测等完整人像处理**）。
- `storage`：验证上传/临时目录可写（Docker 卷挂载异常时能及时发现）。
- 任一关键检查失败返回 HTTP 503，Docker 健康检查会据此标记容器为 `unhealthy`。

**2. 注册并登录，把认证头和 Content-Type 存入 shell 变量**

```bash
curl -X POST "$BASE/api/register" \
  -H 'Content-Type: application/json' \
  -d '{"username":"testuser","password":"test123456"}'

TOKEN=$(curl -s -X POST "$BASE/api/login" \
  -H 'Content-Type: application/json' \
  -d '{"username":"testuser","password":"test123456"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["token"])')

# 认证头只需定义一次，后续命令直接 -H "$AUTH" 复用
AUTH="Authorization: Bearer $TOKEN"
JSON="Content-Type: application/json"
```

**3. 上传照片 → 处理 → 导出（最小图片处理流程）**

```bash
# 上传（支持 JPG/PNG/BMP，≤10MB）
SID=$(curl -s -X POST "$BASE/api/upload" -H "$AUTH" \
  -F "file=@/path/to/your/photo.jpg" | python3 -c 'import sys,json;print(json.load(sys.stdin)["session_id"])')

# 一键处理（替换背景 + 裁剪为一寸照）
curl -s -X POST "$BASE/api/process" -H "$AUTH" -H "$JSON" \
  -d "{\"session_id\":\"$SID\",\"action\":\"auto\",\"bg_color\":\"蓝底\",\"size\":\"一寸\"}"

# 导出证件照
curl -s -X POST "$BASE/api/export" -H "$AUTH" -H "$JSON" \
  -d "{\"session_id\":\"$SID\",\"format\":\"jpg\"}" -o 证件照.jpg
```

也可以直接打开前端页面 `http://localhost:${FRONTEND_PORT}`（默认 http://localhost:8081）完成可视化验证。

---

## 五、运行测试

```bash
cd backend

# 安装依赖（首次）：锁文件装运行时，再装测试工具
pip install --no-deps -r requirements-lock.txt
pip install -r requirements-dev.txt

# 运行全部测试
python -m pytest -v

# 只跑健康检查与最小图片处理流程相关用例
python -m pytest test_health.py -v

# 生成覆盖率报告
python -m pytest --cov=. --cov-report=term-missing
```

测试说明：

- 测试通过 [conftest.py](backend/conftest.py) 自动把上传目录、临时目录、数据库重定向到系统临时目录，**不会在仓库里产生残留文件**；每个用例后自动清理会话与临时文件。
- 关键测试文件：

| 文件 | 覆盖内容 |
|------|----------|
| `test_health.py` | 健康检查接口（依赖探活、无需认证）、最小端到端图片处理流程、失败/导出后的临时文件清理 |
| `test_app.py` | 各 API 的参数校验与正常/异常响应 |
| `test_ai_engine.py` | 人脸检测、背景替换、眼镜消除、画质增强算法 |
| `test_auth.py` | 注册/登录/JWT 认证中间件 |
| `test_persistence.py` | SQLite 数据模型与历史记录 |
| `test_integration.py` | 完整业务流程、多会话隔离、Docker 部署文件检查 |

临时文件策略：上传校验失败或处理异常时，已保存的文件会立即删除；导出文件先写入 `TMP_DIR`，响应结束后立即删除；过期会话由后台定时任务统一回收，因此磁盘上不会遗留失败任务的临时图片。

---

## 六、项目结构

```
Odysseus/
├── docker-compose.yml          # Docker Compose 编排（backend + frontend）
├── .env.example                # Compose 环境变量示例（端口、密钥等）
├── README.md
├── backend/
│   ├── Dockerfile              # 后端镜像（非 root 用户、HEALTHCHECK、仅运行时依赖）
│   ├── .dockerignore           # 排除测试、缓存、本地上传/数据库等
│   ├── requirements.txt        # 运行时直接依赖清单（锁定版本）
│   ├── requirements-lock.txt   # 完整传递依赖锁定（Docker 用它 --no-deps 安装）
│   ├── requirements-dev.txt    # 开发/测试工具（pytest 等）
│   ├── .env.example            # 后端环境变量示例
│   ├── config.py               # 配置管理（全部支持环境变量覆盖）
│   ├── app.py                  # Flask API（健康检查、上传/处理/导出、错误处理）
│   ├── ai_engine.py            # 核心 AI 算法（人脸检测/分割/眼镜消除/增强/裁剪）
│   ├── auth.py                 # JWT + bcrypt 认证
│   ├── models.py               # SQLite 数据模型
│   ├── conftest.py             # pytest 隔离配置
│   ├── test_*.py               # 自动化测试
│   ├── uploads/                # 运行时上传目录（.gitkeep 占位）
│   ├── output/                 # 运行时输出目录（.gitkeep 占位）
│   └── tmp/                    # 运行时临时目录（自动创建，不入库）
└── frontend-admin/
    ├── Dockerfile              # Nginx 前端镜像
    ├── .dockerignore
    ├── nginx.conf.template     # Nginx 配置模板（静态托管 + /api 反代，上游端口环境变量注入）
    ├── index.html              # Web 界面
    └── img/                    # 本地手工测试用示例图片（不打入镜像）
```

---

## 七、API 接口概览

所有接口基础路径 `/api`，错误响应统一为 `{"error": "错误描述"}`。除注册/登录/健康检查外，均需请求头 `Authorization: Bearer <token>`。

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/health` | 健康检查（无需认证） |
| POST | `/api/register` | 注册，body：`{"username","password"}` |
| POST | `/api/login` | 登录，返回 JWT token |
| POST | `/api/upload` | 上传照片（`multipart/form-data`，字段 `file`），返回 `session_id` |
| POST | `/api/process` | 执行处理，`action`：`replace_background` / `remove_glasses` / `enhance` / `crop` / `auto` / `reset` |
| POST | `/api/export` | 导出证件照，`format`：`jpg` / `png`，返回文件流 |
| POST | `/api/detect` | 人脸检测可视化 |
| GET | `/api/history?type=all/sessions/stats` | 历史记录 |

处理参数：背景色 `bg_color` 可选 `蓝底/白底/红底`；尺寸 `size` 可选 `一寸/二寸/小二寸`。

---

## 八、常见问题

**Q: macOS 上 5000 端口被占用？**
A: macOS 的 AirPlay 接收器会占用 5000 端口。在 `.env` 中设置 `BACKEND_PORT=5001`（或系统设置中关闭 AirPlay 接收器）。前端 8081 端口冲突时改 `FRONTEND_PORT`。

**Q: 容器一直显示 unhealthy？**
A: `docker compose logs backend` 查看日志；常见原因是数据卷权限问题或依赖缺失，健康检查的 `checks` 字段会指出具体失败项。

**Q: 生产环境要改什么？**
A: 务必设置 `JWT_SECRET` 为随机长字符串；建议 `LOG_LEVEL=INFO`；通过反向代理（前端 Nginx）对外暴露，不要直接把后端端口暴露到公网。

**Q: 眼镜消除效果有限？**
A: 本系统基于 OpenCV Inpainting（PDE 扩散）修复，适合细框眼镜；粗框/强反光场景存在固有局限，详见算法说明。
