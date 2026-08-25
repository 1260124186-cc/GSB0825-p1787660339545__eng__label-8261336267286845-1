# 智能证件照制作系统

基于 OpenCV + MediaPipe 的智能证件照制作系统，提供完整的 Web 界面操作流程。

## 功能特性

- **人脸检测**：基于 MediaPipe Face Mesh，提取 468 个人脸关键点
- **背景替换**：支持蓝底/白底/红底，Alpha 混合羽化过渡
- **眼镜消除**：基于 OpenCV Inpainting 的镜框检测与修复
- **画质增强**：降噪 + 自适应均衡 + 美肤 + 锐化
- **智能裁剪**：自动裁剪为标准证件照尺寸（一寸/二寸/小二寸）
- **一键处理**：自动完成眼镜消除 → 画质增强 → 背景替换 → 裁剪
- **用户认证**：JWT Token 认证 + bcrypt 密码哈希
- **历史记录**：会话记录与操作历史持久化

## 环境要求

### 本地开发

- Python 3.11+
- pip

### Docker 部署

- Docker 20.10+
- Docker Compose v2+

## 快速开始

### 方式一：Docker 启动（推荐）

```bash
# 克隆项目
git clone <repo-url>
cd Athena

# （可选）复制环境变量配置并修改
cp backend/.env.example .env

# 构建并启动所有服务
docker compose up --build -d

# 查看服务状态
docker compose ps

# 查看日志
docker compose logs -f backend
```

启动后访问：

| 服务 | 地址 | 说明 |
|------|------|------|
| 前端界面 | http://localhost:8081 | Web 操作界面 |
| 后端 API | http://localhost:5000 | API 服务 |
| 健康检查 | http://localhost:5000/api/health | 服务状态检查 |

停止服务：

```bash
docker compose down
```

停止并清除数据卷：

```bash
docker compose down -v
```

### 方式二：本地开发启动

```bash
# 进入后端目录
cd backend

# 创建虚拟环境（推荐）
python3 -m venv .venv
source .venv/bin/activate  # Linux/macOS
# .venv\Scripts\activate   # Windows

# 安装依赖（生产依赖）
pip install -r requirements.txt

# 或安装开发依赖（包含测试工具）
pip install -r requirements-dev.txt

# 启动开发服务器
python app.py
```

服务默认监听 `http://0.0.0.0:5000`。

前端为纯静态页面，可直接用浏览器打开 `frontend-admin/index.html`，或使用任意 HTTP 服务器：

```bash
cd frontend-admin
python3 -m http.server 8081
```

## 配置说明

所有配置均可通过环境变量调整，无需修改代码。

### 核心环境变量

| 变量名 | 默认值 | 说明 |
|--------|--------|------|
| `APP_ENV` | `production` | 运行环境: `development` / `testing` / `production` |
| `HOST` | `0.0.0.0` | 服务监听地址 |
| `PORT` | `5000` | 服务监听端口 |
| `LOG_LEVEL` | `INFO` | 日志级别: `DEBUG` / `INFO` / `WARNING` / `ERROR` |
| `SECRET_KEY` | *(内置)* | Flask 密钥，生产环境务必修改 |

### 文件存储

| 变量名 | 默认值 | 说明 |
|--------|--------|------|
| `UPLOAD_DIR` | `./uploads` | 上传文件存储目录 |
| `OUTPUT_DIR` | `./output` | 导出文件存储目录 |
| `TEMP_DIR` | `./temp` | 临时文件目录 |
| `DATA_DIR` | `./data` | 数据目录 |
| `DB_PATH` | `./data/users.db` | SQLite 数据库路径 |

### 上传限制

| 变量名 | 默认值 | 说明 |
|--------|--------|------|
| `MAX_FILE_SIZE` | `10485760` | 最大上传文件大小（字节），默认 10MB |
| `MIN_IMAGE_SIZE` | `100` | 最小图片尺寸（像素） |
| `MAX_IMAGE_SIZE` | `8000` | 最大图片尺寸（像素） |

### 会话管理

| 变量名 | 默认值 | 说明 |
|--------|--------|------|
| `MAX_SESSIONS` | `100` | 最大同时会话数 |
| `SESSION_EXPIRE_SECONDS` | `1800` | 会话过期时间（秒），默认 30 分钟 |
| `SESSION_CLEANUP_INTERVAL` | `300` | 过期会话清理间隔（秒） |

### 用户认证

| 变量名 | 默认值 | 说明 |
|--------|--------|------|
| `JWT_SECRET` | *(内置)* | JWT 签名密钥，生产环境务必修改 |
| `JWT_EXPIRE_SECONDS` | `86400` | Token 过期时间（秒），默认 24 小时 |

### AI 引擎参数

| 变量名 | 默认值 | 说明 |
|--------|--------|------|
| `FACE_DETECTION_CONFIDENCE` | `0.5` | 人脸检测置信度阈值 |
| `SELFIE_SEG_MODEL` | `1` | 人像分割模型选择 (0/1) |
| `ENHANCE_DENOISE_STRENGTH` | `3` | 降噪强度 |
| `ENHANCE_BRIGHTNESS` | `3` | 亮度调整值 |
| `ENHANCE_CONTRAST` | `1.02` | 对比度调整系数 |
| `ENHANCE_SKIN_STRENGTH` | `0.2` | 美肤强度 |
| `ENHANCE_SHARPEN_STRENGTH` | `0.3` | 锐化强度 |
| `EXPORT_JPEG_QUALITY` | `95` | JPEG 导出质量 (1-100) |

### Docker 端口映射

| 变量名 | 默认值 | 说明 |
|--------|--------|------|
| `BACKEND_PORT` | `5000` | 后端对外映射端口 |
| `FRONTEND_PORT` | `8081` | 前端对外映射端口 |

### 使用 .env 文件

在项目根目录创建 `.env` 文件（可从 `backend/.env.example` 复制）：

```bash
cp backend/.env.example .env
```

Docker Compose 会自动读取根目录的 `.env` 文件。

## 运行测试

```bash
cd backend

# 安装开发依赖
pip install -r requirements-dev.txt

# 运行全部单元测试（不含 Docker 集成测试）
pytest -v

# 运行指定测试文件
pytest test_app.py -v

# 运行测试并生成覆盖率报告
pytest --cov=. --cov-report=term-missing -v

# 运行 Docker 容器集成测试（需要 Docker daemon 运行中）
# 会自动构建镜像、用随机端口启动、探测健康检查、验证非 root 数据库创建，结束后自动清理
RUN_DOCKER_TESTS=1 pytest test_docker_integration.py -v
```

### 测试文件说明

| 文件 | 说明 |
|------|------|
| `test_app.py` | Flask API 接口测试（含上传失败清理、临时目录暂存验证） |
| `test_ai_engine.py` | AI 算法模块单元测试 |
| `test_auth.py` | 用户认证模块测试 |
| `test_persistence.py` | 数据持久化测试 |
| `test_docker_config.py` | Dockerfile / docker-compose / .dockerignore 配置一致性静态检查 |
| `test_docker_integration.py` | 真实 Docker 容器集成测试（自定义端口、健康检查、非 root 数据库） |
| `test_integration.py` | 业务集成测试 |

## 最小验证流程

服务启动后，按以下步骤验证系统是否正常工作：

### 1. 健康检查

```bash
curl http://localhost:5000/api/health
```

预期响应：

```json
{
  "status": "ok",
  "service": "智能证件照制作系统",
  "checks": {
    "service": "ok",
    "opencv": "ok"
  },
  "version": "1.0.0"
}
```

### 2. 注册用户

```bash
curl -X POST http://localhost:5000/api/register \
  -H "Content-Type: application/json" \
  -d '{"username":"testuser","password":"test123456"}'
```

### 3. 登录获取 Token

```bash
curl -X POST http://localhost:5000/api/login \
  -H "Content-Type: application/json" \
  -d '{"username":"testuser","password":"test123456"}'
```

### 4. 通过浏览器验证

打开 http://localhost:8081 ，使用注册的账号登录，上传一张正面人脸照片，测试背景替换、画质增强、导出等功能。

## 项目结构

```
Athena/
├── docker-compose.yml          # Docker Compose 编排
├── README.md                   # 项目文档
├── .gitignore
├── backend/                    # 后端服务
│   ├── Dockerfile              # 后端容器镜像
│   ├── .dockerignore
│   ├── requirements.txt        # 生产依赖
│   ├── requirements-dev.txt    # 开发/测试依赖
│   ├── .env.example            # 环境变量示例
│   ├── config.py               # 配置管理
│   ├── app.py                  # Flask API 入口
│   ├── ai_engine.py            # 核心 AI 算法
│   ├── auth.py                 # 用户认证
│   ├── models.py               # 数据模型
│   ├── api_docs.py             # API 文档
│   ├── uploads/                # 上传文件（运行时）
│   ├── output/                 # 导出文件（运行时）
│   ├── temp/                   # 临时文件（运行时）
│   ├── data/                   # 数据库（运行时）
│   └── test_*.py               # 测试文件
└── frontend-admin/             # 前端服务
    ├── Dockerfile
    ├── .dockerignore
    ├── nginx.conf              # Nginx 配置
    ├── index.html              # Web 界面
    └── img/                    # 静态资源
```

## API 概览

所有接口基础路径: `/api`

| 方法 | 路径 | 认证 | 说明 |
|------|------|------|------|
| GET | `/api/health` | 否 | 健康检查 |
| POST | `/api/register` | 否 | 用户注册 |
| POST | `/api/login` | 否 | 用户登录 |
| POST | `/api/upload` | 是 | 上传照片 |
| POST | `/api/process` | 是 | 执行处理操作 |
| POST | `/api/export` | 是 | 导出证件照 |
| POST | `/api/detect` | 是 | 人脸检测可视化 |
| GET | `/api/history` | 是 | 获取历史记录 |
| GET | `/api/history/:sid` | 是 | 获取会话详情 |

完整 API 文档请参考源码或访问服务后的接口文档页面。

## 技术栈

- **后端**：Python 3.11 + Flask + OpenCV + MediaPipe + Gunicorn
- **前端**：HTML5 + CSS3 + JavaScript（原生）
- **部署**：Docker + Docker Compose + Nginx
- **数据库**：SQLite

## 安全注意事项

1. **生产环境务必修改默认密钥**：`SECRET_KEY` 和 `JWT_SECRET`
2. 日志中不记录用户上传的图片内容，仅记录元信息（会话 ID、文件大小、操作类型）
3. 上传文件经过 magic bytes 校验，防止伪造文件类型
4. 处理失败时自动清理临时文件，避免磁盘泄漏
5. Docker 容器以非 root 用户运行
