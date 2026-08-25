FROM nginx:1.25-alpine

# 后端上游地址，启动时由 envsubst 注入模板（仅替换已定义的环境变量）
ENV BACKEND_HOST=backend \
    BACKEND_PORT=5000

# 官方 nginx 镜像会在启动时对 /etc/nginx/templates/*.template 执行 envsubst，
# 输出到 /etc/nginx/conf.d/，$host 等 nginx 变量因未定义而保持原样
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY index.html config.js /usr/share/nginx/html/

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
