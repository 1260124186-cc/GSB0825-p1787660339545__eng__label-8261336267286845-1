FROM nginx:1.25-alpine

# 通过 nginx 官方镜像的模板机制在启动时用 envsubst 渲染配置：
# /etc/nginx/templates/*.template -> /etc/nginx/conf.d/*（去掉 .template 后缀）。
# 后端地址由 BACKEND_HOST / BACKEND_PORT 环境变量注入，与后端 PORT 保持同步。
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY index.html /usr/share/nginx/html/index.html

# 默认值：未显式传入环境变量时仍指向 backend:5000，保持向后兼容
ENV BACKEND_HOST=backend \
    BACKEND_PORT=5000

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
