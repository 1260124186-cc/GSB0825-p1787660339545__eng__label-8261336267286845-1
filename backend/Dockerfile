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
    && rm -rf /var/lib/apt/lists/*

# 先复制 requirements.txt 并安装依赖（利用缓存层）
# 镜像仅安装运行时依赖，测试依赖见 requirements-dev.txt
COPY ./requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

# 复制其余代码（.dockerignore 会排除测试、缓存、上传文件等）
COPY . /app

# 创建必要目录
RUN mkdir -p /app/uploads /app/output

# 服务监听端口（可通过 PORT 环境变量调整）
ENV PORT=5000
EXPOSE 5000

# 通过环境变量 PORT 控制监听端口，保持 exec 以正确接收退出信号
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:${PORT} --workers ${GUNICORN_WORKERS:-1} --threads ${GUNICORN_THREADS:-4} --timeout ${GUNICORN_TIMEOUT:-120} app:app"]
