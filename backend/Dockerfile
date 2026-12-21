# syntax=docker/dockerfile:1
# 后端镜像：python:3.11-slim + FastAPI/Uvicorn（容器内监听 0.0.0.0:8000）
# 构建上下文为项目根目录（见根目录 docker-compose.yml 的 build.context），
# 以便同时复制 backend/ 与 data/cities/ 静态知识库。
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# 先装依赖，充分利用构建缓存
# PIP_INDEX_URL 可在构建时覆盖（默认使用腾讯云 PyPI 镜像，国内服务器构建更快）
ARG PIP_INDEX_URL=https://mirrors.cloud.tencent.com/pypi/simple
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -i "${PIP_INDEX_URL}" -r /app/backend/requirements.txt

# 后端代码 + 城市静态知识库（config.py 以 /app 为项目根目录：/app/backend 与 /app/data/cities）
COPY backend/ /app/backend/
COPY data/cities/ /app/data/cities/

# 运行期目录与非 root 用户（与 docker-compose 的命名卷对应）
RUN mkdir -p /app/backend/logs /app/backend/.chroma \
    && useradd --system --uid 10001 --create-home --shell /usr/sbin/nologin appuser \
    && chown -R appuser:appuser /app
USER appuser

WORKDIR /app/backend
# 仅容器内网络暴露 8000，不对宿主机发布（由 frontend 容器内 Nginx 反向代理）
EXPOSE 8000

# 健康检查：GET /api/health 返回 200 即健康（使用 Python 标准库，无需额外安装 curl）
HEALTHCHECK --interval=15s --timeout=5s --start-period=25s --retries=5 \
    CMD ["python", "-c", "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status == 200 else 1)"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
