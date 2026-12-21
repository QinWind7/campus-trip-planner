"""应用配置：读取 backend/.env，暴露 LLM 配置与知识库路径。

- 所有密钥只从后端环境变量读取，前端永远拿不到；
- `get_settings()` 每次按当前环境变量构造（开销可忽略），方便测试覆盖；
- `.env` 不存在时也能以“未配置大模型”的状态启动，/api/health 仍可用。
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from app.core.errors import CityNotSupportedError

# backend/app/core/config.py -> core -> app -> backend -> 项目根目录
PROJECT_ROOT = Path(__file__).resolve().parents[3]
BACKEND_DIR = PROJECT_ROOT / "backend"
ENV_PATH = BACKEND_DIR / ".env"
CITY_DATA_DIR = PROJECT_ROOT / "data" / "cities"
DEFAULT_CHROMA_DIR = BACKEND_DIR / ".chroma"
DEFAULT_LOG_DIR = BACKEND_DIR / "logs"
DEFAULT_LOG_FILE = DEFAULT_LOG_DIR / "app.log"

DEFAULT_CORS_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)

# 已存在的外部环境变量优先，不被 .env 覆盖（方便测试和部署时临时覆盖）。
load_dotenv(ENV_PATH, override=False)


@dataclass(frozen=True)
class CityInfo:
    """一个已收录城市的知识库元信息。"""

    slug: str
    name: str
    source_doc: str
    aliases: tuple[str, ...]


CITY_LIST: tuple[CityInfo, ...] = (
    CityInfo("hefei", "合肥", "hefei.md", ("合肥", "合肥市", "hefei")),
    CityInfo("nanjing", "南京", "nanjing.md", ("南京", "南京市", "nanjing")),
    CityInfo("wuhan", "武汉", "wuhan.md", ("武汉", "武汉市", "wuhan")),
    CityInfo("hangzhou", "杭州", "hangzhou.md", ("杭州", "杭州市", "hangzhou")),
    CityInfo("suzhou", "苏州", "suzhou.md", ("苏州", "苏州市", "suzhou")),
    CityInfo("zhengzhou", "郑州", "zhengzhou.md", ("郑州", "郑州市", "zhengzhou")),
    CityInfo("xuzhou", "徐州", "xuzhou.md", ("徐州", "徐州市", "xuzhou")),
    CityInfo("luoyang", "洛阳", "luoyang.md", ("洛阳", "洛阳市", "luoyang")),
)

CITY_BY_ALIAS: dict[str, CityInfo] = {
    alias.lower(): city for city in CITY_LIST for alias in city.aliases
}
CITY_BY_SLUG: dict[str, CityInfo] = {city.slug: city for city in CITY_LIST}


def supported_city_names() -> list[str]:
    return [city.name for city in CITY_LIST]


def resolve_city(raw_city: str) -> CityInfo:
    """把用户输入的城市名归一化为已收录城市；未知城市抛出友好中文错误。"""
    cleaned = re.sub(r"\s+", "", raw_city or "").lower()
    info = CITY_BY_ALIAS.get(cleaned)
    if info is None and cleaned.endswith("市"):
        info = CITY_BY_ALIAS.get(cleaned[:-1])
    if info is None:
        raise CityNotSupportedError(raw_city, supported_city_names())
    return info


def find_city_in_text(text: str) -> CityInfo | None:
    """从一句自然语言中找出提到的已收录城市（长别名优先，避免误匹配）。"""
    lowered = (text or "").lower()
    for alias in sorted(CITY_BY_ALIAS, key=len, reverse=True):
        if alias and alias in lowered:
            return CITY_BY_ALIAS[alias]
    return None


def _read_env(name: str, default: str = "") -> str:
    value = os.getenv(name)
    if value is None:
        return default
    stripped = value.strip()
    return stripped if stripped else default


def _read_float(name: str, default: float) -> float:
    raw = _read_env(name, "")
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    return value if value > 0 else default


def _read_cors_origins() -> tuple[str, ...]:
    raw = _read_env("CORS_ORIGINS", "")
    if not raw:
        return DEFAULT_CORS_ORIGINS
    origins = tuple(origin.strip() for origin in raw.split(",") if origin.strip())
    return origins or DEFAULT_CORS_ORIGINS


def _read_optional_bool(name: str) -> bool | None:
    raw = _read_env(name, "").lower()
    if not raw:
        return None
    if raw in ("1", "true", "yes", "on"):
        return True
    if raw in ("0", "false", "no", "off"):
        return False
    return None


@dataclass(frozen=True)
class Settings:
    app_name: str = "大学生穷游旅行规划助手 API"
    app_version: str = "0.3.0"
    api_prefix: str = "/api"
    project_root: Path = PROJECT_ROOT
    city_data_dir: Path = CITY_DATA_DIR
    chroma_dir: Path = DEFAULT_CHROMA_DIR
    log_dir: Path = DEFAULT_LOG_DIR
    log_file: Path = DEFAULT_LOG_FILE
    cors_origins: tuple[str, ...] = DEFAULT_CORS_ORIGINS
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    llm_timeout: float = 90.0
    llm_enable_thinking: bool | None = None
    embedding_api_key: str = ""
    embedding_base_url: str = ""
    embedding_model: str = "text-embedding-v4"
    embedding_timeout: float = 30.0
    rag_top_k: int = 4
    mysql_url: str = ""
    app_api_key: str = ""
    rate_limit_per_minute: int = 30


def get_settings() -> Settings:
    """按当前环境变量构建配置（不缓存，便于测试覆盖环境变量）。"""
    llm_base_url = _read_env("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    embedding_base_url = _read_env("EMBEDDING_BASE_URL", "") or llm_base_url
    chroma_env = _read_env("CHROMA_DIR", "")
    chroma_dir = Path(chroma_env).expanduser() if chroma_env else DEFAULT_CHROMA_DIR
    rag_top_k = int(_read_float("RAG_TOP_K", 4))
    rate_limit = int(_read_float("RATE_LIMIT_PER_MINUTE", 30))
    return Settings(
        app_name="大学生穷游旅行规划助手 API",
        app_version="0.3.0",
        api_prefix="/api",
        project_root=PROJECT_ROOT,
        city_data_dir=CITY_DATA_DIR,
        chroma_dir=chroma_dir,
        log_dir=DEFAULT_LOG_DIR,
        log_file=DEFAULT_LOG_FILE,
        cors_origins=_read_cors_origins(),
        llm_api_key=_read_env("LLM_API_KEY", ""),
        llm_base_url=llm_base_url,
        llm_model=_read_env("LLM_MODEL", "gpt-4o-mini"),
        llm_timeout=_read_float("LLM_TIMEOUT", 90.0),
        llm_enable_thinking=_read_optional_bool("LLM_ENABLE_THINKING"),
        embedding_api_key=_read_env("EMBEDDING_API_KEY", ""),
        embedding_base_url=embedding_base_url.rstrip("/"),
        embedding_model=_read_env("EMBEDDING_MODEL", "text-embedding-v4"),
        embedding_timeout=_read_float("EMBEDDING_TIMEOUT", 30.0),
        rag_top_k=max(1, min(rag_top_k, 10)),
        mysql_url=_read_env("MYSQL_URL", ""),
        # 安全约定：APP_API_KEY 只从环境变量读取；留空表示不启用 X-API-Key 校验
        app_api_key=_read_env("APP_API_KEY", ""),
        rate_limit_per_minute=max(1, min(rate_limit, 100_000)),
    )
