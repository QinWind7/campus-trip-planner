# syntax=docker/dockerfile:1
# 前端镜像：多阶段构建（node 构建静态文件 -> nginx:alpine 托管并反代 /api）
# 构建上下文为项目根目录（见根目录 docker-compose.yml）
FROM node:22-alpine AS build

WORKDIR /app

# 可选：当后端启用 APP_API_KEY 时，构建期注入同一个值（静态站点中的 Key 对访问者可见，仅作轻量门槛）
ARG VITE_API_KEY=""
ENV VITE_API_KEY=$VITE_API_KEY

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY frontend/ ./
RUN npm run build

# ---- 运行阶段 ----
FROM nginx:1.27-alpine

RUN rm -f /etc/nginx/conf.d/default.conf
COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

# 容器内监听 80；由 docker-compose 映射为宿主机 8080:80（不占用宿主机 80 端口）
EXPOSE 80

HEALTHCHECK --interval=15s --timeout=4s --start-period=5s --retries=3 \
    CMD wget -q -O /dev/null http://127.0.0.1/healthz || exit 1

CMD ["nginx", "-g", "daemon off;"]
