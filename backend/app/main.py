"""FastAPI 应用入口（MVP-3 / v1.0-release：浅色简洁界面 + MySQL 持久化 + 安全基础 + Docker 8080 部署）。

本地启动：
    cd backend
    .venv/Scripts/python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
容器启动：
    docker compose up -d --build  →  http://127.0.0.1:8080
"""

from __future__ import annotations

import logging
import time
from logging.handlers import RotatingFileHandler

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.routes import router as api_router
from app.core.config import CITY_LIST, Settings, get_settings
from app.core.db import check_database, init_db

LOG_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
FILE_LOG_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"


def configure_logging(settings: Settings, level: int = logging.INFO) -> None:
    """统一日志：控制台 + backend/logs/app.log（轮转，UTF-8）。"""
    root = logging.getLogger()
    root.setLevel(level)

    if not any(getattr(handler, "_ctp_console", False) for handler in root.handlers):
        console = logging.StreamHandler()
        console.setFormatter(logging.Formatter(LOG_FORMAT, datefmt="%H:%M:%S"))
        console._ctp_console = True  # type: ignore[attr-defined]
        root.addHandler(console)

    try:
        settings.log_dir.mkdir(parents=True, exist_ok=True)
        log_path = str(settings.log_file)
        if not any(getattr(handler, "_ctp_file", None) == log_path for handler in root.handlers):
            file_handler = RotatingFileHandler(
                log_path, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
            )
            file_handler.setFormatter(logging.Formatter(FILE_LOG_FORMAT))
            file_handler._ctp_file = log_path  # type: ignore[attr-defined]
            root.addHandler(file_handler)
    except OSError as exc:  # 日志目录不可写时不影响服务
        root.warning("日志文件 %s 初始化失败（仅输出到控制台）：%s", settings.log_file, exc)

    # 第三方 HTTP / 向量库客户端的调试噪声降级，保留业务日志
    for noisy in ("httpx2", "httpx", "httpcore", "chromadb", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings)
    logger = logging.getLogger(__name__)

    # 启动时自动建表（失败只记录清晰错误，不影响 /api/health 与其余接口启动）
    init_db(settings)

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version or __version__,
        description=(
            "MVP-3（v1.0-release）：8 个城市静态知识库 + ChromaDB/本地混合检索 RAG + 轻量 Agent；"
            "支持生成学生穷游行程、景点美食速查、行程局部迭代与统一 Agent 入口；"
            "行程与对话日志持久化到 MySQL（trips / chat_logs）；"
            "支持 X-API-Key 校验（配置 APP_API_KEY 后生效）、提示词注入拦截与按 IP 内存限流。"
        ),
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(api_router, prefix=settings.api_prefix)

    @app.middleware("http")
    async def log_requests(request: Request, call_next):  # type: ignore[no-untyped-def]
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:  # noqa: BLE001 - 记录后再抛给 FastAPI 处理
            elapsed = (time.perf_counter() - started) * 1000
            logger.exception("HTTP %s %s -> 未捕获异常 %.0fms", request.method, request.url.path, elapsed)
            raise
        elapsed = (time.perf_counter() - started) * 1000
        client = request.client.host if request.client else "-"
        logger.info(
            "HTTP %s %s -> %d %.0fms client=%s",
            request.method,
            request.url.path,
            response.status_code,
            elapsed,
            client,
        )
        return response

    @app.get("/", include_in_schema=False)
    def root() -> dict[str, object]:
        return {
            "name": settings.app_name,
            "version": settings.app_version,
            "health": "/api/health",
            "docs": "/docs",
            "cities": "/api/v1/cities",
            "endpoints": {
                "plan": "POST /api/v1/plan",
                "guide": "POST /api/v1/guide/query",
                "agent_chat": "POST /api/v1/agent/chat",
                "trips": "GET /api/v1/trips · GET|DELETE /api/v1/trips/{plan_id}",
            },
            "knowledge_base": {
                "cities": [city.name for city in CITY_LIST],
                "source_dir": "data/cities",
            },
        }

    db_ready = False
    if settings.mysql_url:
        try:
            db_ready = check_database(settings)
        except Exception:  # noqa: BLE001
            db_ready = False
    app.state.db_ready = db_ready
    logger.info(
        "服务初始化完成：version=%s llm_configured=%s embedding_configured=%s db_ready=%s api_key_required=%s rate_limit=%d/min cities=%s",
        settings.app_version,
        bool(settings.llm_api_key),
        bool(settings.embedding_api_key),
        db_ready,
        bool(settings.app_api_key),
        settings.rate_limit_per_minute,
        "、".join(city.name for city in CITY_LIST),
    )
    return app


app = create_app()
