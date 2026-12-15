# 前端Vue服务 Dockerfile
# 多阶段构建: 先编译Vue, 再用nginx托管

# 阶段1: 编译Vue前端
FROM node:18-alpine AS builder
WORKDIR /app
COPY package*.json ./
RUN npm install
COPY . .
RUN npm run build

# 阶段2: Nginx托管静态文件
FROM nginx:alpine
# 按部署形态选择 nginx 配置：默认容器编排版（model-api DNS）；host 模式传 nginx.host-docker.conf（127.0.0.1:8000）
ARG NGINX_CONF=nginx.conf
COPY --from=builder /app/dist /usr/share/nginx/html
COPY ${NGINX_CONF} /etc/nginx/conf.d/default.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
