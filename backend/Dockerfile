# syntax=docker/dockerfile:1
# 智能证件照制作系统 - 后端镜像
# 仅包含运行时依赖（测试依赖见 requirements-dev.txt，不打入镜像）

FROM python:3.11-slim

# Python 运行时环境变量（可在 docker-compose / docker run 时覆盖）
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    APP_ENV=production \
    HOST=0.0.0.0 \
    PORT=5000 \
    UPLOAD_DIR=/app/data/uploads \
    OUTPUT_DIR=/app/data/output \
    TMP_DIR=/app/data/tmp \
    DB_PATH=/app/data/users.db

WORKDIR /app

# OpenCV / MediaPipe 运行所需的系统库（headless 版本仅需少量共享库）
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender1 \
    && rm -rf /var/lib/apt/lists/*

# 先单独复制依赖清单并安装，充分利用 Docker 构建缓存。
# 使用锁文件 + --no-deps 精确安装：
#   1. 锁文件包含全部传递依赖，版本完全固定；
#   2. --no-deps 跳过依赖解析，避免 mediapipe 元数据声明的 GUI 版
#      opencv-contrib-python 被重新拉取，保证镜像中只有一个
#      opencv-contrib-python-headless 提供 cv2（二者共存会互相覆盖）。
COPY requirements-lock.txt requirements.txt /app/
RUN pip install --no-cache-dir --no-deps -r /app/requirements-lock.txt

# 复制应用代码（.dockerignore 已排除测试、缓存、本地上传等文件）
COPY . /app

# 数据目录（上传/临时文件/数据库），由非 root 用户持有
RUN mkdir -p /app/data/uploads /app/data/output /app/data/tmp \
    && useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 5000

# 容器健康检查：调用轻量健康接口（不执行人像处理）
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os,sys,urllib.request; url='http://127.0.0.1:%s/api/health' % os.environ.get('PORT','5000'); sys.exit(0 if urllib.request.urlopen(url, timeout=3).status == 200 else 1)"

# 使用 exec 形式启动 gunicorn，保证信号正确传递；端口可由 PORT 环境变量调整
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:${PORT:-5000} --workers 1 --threads 4 --timeout 120 --access-logfile - --error-logfile - app:app"]
