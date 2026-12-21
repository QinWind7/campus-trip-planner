"""应用配置。

MVP-0 不读取任何密钥；后续接入大模型时，密钥只能放在后端环境变量中。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

# backend/app/config.py -> 项目根目录
PROJECT_ROOT = Path(__file__).resolve().parents[2]
CITY_DATA_DIR = PROJECT_ROOT / "data" / "cities"

DEFAULT_CORS_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)


def _load_cors_origins() -> tuple[str, ...]:
    raw = os.getenv("CORS_ORIGINS", "")
    if not raw.strip():
        return DEFAULT_CORS_ORIGINS
    origins = tuple(origin.strip() for origin in raw.split(",") if origin.strip())
    return origins or DEFAULT_CORS_ORIGINS


@dataclass(frozen=True)
class Settings:
    app_name: str = "大学生穷游旅行规划助手 API"
    app_version: str = "0.1.0"
    api_prefix: str = "/api"
    city_data_dir: Path = CITY_DATA_DIR
    cors_origins: tuple[str, ...] = field(default_factory=_load_cors_origins)


settings = Settings()
