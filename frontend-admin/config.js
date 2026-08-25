/**
 * 前端 API 基址配置
 *
 * 默认值 '' 表示同源访问（Docker 部署时由 Nginx 反向代理 /api 到后端）。
 * 本地开发时，前端静态服务与后端端口不同，需改为后端地址，例如：
 *   window.IDPHOTO_API_BASE = 'http://localhost:5000';
 */
window.IDPHOTO_API_BASE = window.IDPHOTO_API_BASE || '';
