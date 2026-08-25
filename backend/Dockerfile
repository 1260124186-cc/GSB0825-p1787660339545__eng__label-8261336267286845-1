# syntax=docker/dockerfile:1
FROM python:3.11-slim

WORKDIR /app

# 安装系统依赖
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# 先复制 requirements.txt 并安装依赖（利用缓存层）
COPY ./requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

# 复制应用代码（.dockerignore 已排除测试、缓存、临时文件等）
COPY . /app

# 创建所有运行时目录并设置权限
RUN mkdir -p /app/uploads /app/output /app/temp /app/data \
    && useradd -m -u 1000 appuser \
    && chown -R appuser:appuser /app

USER appuser

# 环境变量默认值（所有配置均可通过 docker-compose 或 -e 覆盖）
# DB_PATH 不设默认值，由 config.py 根据 DATA_DIR 自动推导为 $DATA_DIR/users.db
ENV APP_ENV=production \
    HOST=0.0.0.0 \
    PORT=5000 \
    LOG_LEVEL=INFO \
    UPLOAD_DIR=/app/uploads \
    OUTPUT_DIR=/app/output \
    TEMP_DIR=/app/temp \
    DATA_DIR=/app/data

EXPOSE 5000

# 健康检查：使用容器内的 PORT 环境变量
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -f http://localhost:${PORT}/api/health || exit 1

# 启动命令：通过 sh -c + exec 读取 HOST/PORT 环境变量，exec 确保信号正确传递
CMD ["sh", "-c", "exec gunicorn --bind ${HOST}:${PORT} --workers 1 --threads 4 --timeout 120 app:app"]
