"""FastAPI 应用入口（MVP-1：RAG + Agent，三个 P0 场景）。

本地启动：
    cd backend
    .venv/Scripts/python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
"""

from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.routes import router as api_router
from app.core.config import CITY_LIST, get_settings

LOG_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"


def configure_logging(level: int = logging.INFO) -> None:
    """让应用、Agent、RAG 与错误栈统一打印到控制台。"""
    root = logging.getLogger()
    if not root.handlers:
        logging.basicConfig(level=level, format=LOG_FORMAT, datefmt="%H:%M:%S")
    root.setLevel(level)
    # 第三方 HTTP / 向量库客户端的调试噪声降级，保留业务日志
    for noisy in ("httpx2", "httpx", "chromadb", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def create_app() -> FastAPI:
    configure_logging()
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version or __version__,
        description=(
            "MVP-1：8 个城市静态知识库 + ChromaDB 持久化向量检索（无 Embedding 时自动降级本地 BM25 混合检索）"
            "+ 轻量 Agent 调度。提供三个 P0 场景：生成学生穷游行程、景点美食速查、行程局部迭代。"
            "未配置 LLM_API_KEY 时 /api/health 仍可用，生成/速查接口返回 401。"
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
            },
            "knowledge_base": {
                "cities": [city.name for city in CITY_LIST],
                "source_dir": "data/cities",
            },
        }

    logging.getLogger(__name__).info(
        "服务初始化完成：version=%s llm_configured=%s embedding_configured=%s cities=%s",
        settings.app_version,
        bool(settings.llm_api_key),
        bool(settings.embedding_api_key),
        "、".join(city.name for city in CITY_LIST),
    )
    return app


app = create_app()
