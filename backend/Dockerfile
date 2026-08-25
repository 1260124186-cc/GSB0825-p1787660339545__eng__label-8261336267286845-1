# syntax=docker/dockerfile:1
FROM python:3.11-slim

# ---- 运行期可调参数（构建默认值，可被 compose / -e 覆盖）----
ENV PORT=5000 \
    APP_ENV=production \
    LOG_LEVEL=INFO \
    UPLOAD_DIR=/app/uploads \
    OUTPUT_DIR=/app/output \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# 安装系统依赖（OpenCV/MediaPipe 运行库 + tini 作为 init 处理僵尸进程）
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender1 \
    tini \
    && rm -rf /var/lib/apt/lists/*

# 先复制运行依赖并安装（利用缓存层；仅安装运行依赖，不含测试依赖）
COPY ./requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

# 复制其余代码（.dockerignore 已排除缓存/测试/临时数据）
COPY . /app

# 创建临时目录并交给非 root 用户，避免以 root 运行服务
RUN mkdir -p "$UPLOAD_DIR" "$OUTPUT_DIR" \
    && useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 5000

# 容器级健康检查：调用轻量 /api/health（不执行完整人像处理）
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os,urllib.request,sys; \
u='http://127.0.0.1:%s/api/health' % os.getenv('PORT','5000'); \
sys.exit(0 if urllib.request.urlopen(u, timeout=4).getcode()==200 else 1)" || exit 1

# 通过 tini 转发信号，使用 shell 形式以支持 $PORT 环境变量
ENTRYPOINT ["tini", "--"]
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:${PORT:-5000} --workers ${GUNICORN_WORKERS:-1} --threads ${GUNICORN_THREADS:-4} --timeout ${GUNICORN_TIMEOUT:-120} app:app"]
