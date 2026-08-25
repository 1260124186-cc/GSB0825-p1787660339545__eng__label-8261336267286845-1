FROM nginx:1.25-alpine

# 官方 nginx 镜像在启动时会用 envsubst 渲染 /etc/nginx/templates/ 下的
# *.template 并输出到 /etc/nginx/conf.d/，因此上游后端端口可由
# 环境变量 BACKEND_UPSTREAM_PORT 注入（由 docker-compose 设置）。
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY index.html /usr/share/nginx/html/index.html

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
