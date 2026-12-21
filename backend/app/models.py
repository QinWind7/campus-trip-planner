"""SQLAlchemy ORM 模型（MySQL 8，utf8mb4）。

表结构：
- trips：保存/更新用户行程（plan_id 唯一；迭代修改更新同一条记录）；
- chat_logs：统一 Agent 入口的对话与安全审计日志（blocked 标记是否被注入检测拦截）。
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text, func
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

# SQLite（离线单元测试）用 TEXT，MySQL 用 LONGTEXT 存完整行程 JSON
LongText = Text().with_variant(LONGTEXT, "mysql")


def _utc_now() -> datetime:
    """统一使用无时区的 UTC 时间入库，接口返回时再补上 UTC 时区。"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class TripRecord(Base):
    """一条已保存的行程（以 plan_id 唯一标识，迭代修改原地更新）。"""

    __tablename__ = "trips"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    plan_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    city: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    days: Mapped[int] = mapped_column(Integer, nullable=False)
    budget: Mapped[float] = mapped_column(Float, nullable=False)
    preference: Mapped[str] = mapped_column(String(300), nullable=False, default="学生穷游")
    itinerary_json: Mapped[str] = mapped_column(LongText, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utc_now, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_utc_now, server_default=func.now(), index=True
    )


class ChatLogRecord(Base):
    """统一 Agent 入口的一次对话记录（含被安全拦截的请求）。"""

    __tablename__ = "chat_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), nullable=False, default="anonymous", index=True)
    intent: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    user_message: Mapped[str] = mapped_column(Text, nullable=False)
    reply_json: Mapped[str] = mapped_column(LongText, nullable=False)
    blocked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utc_now, server_default=func.now())
