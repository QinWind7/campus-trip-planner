"""MySQL 数据访问：行程（trips）与对话日志（chat_logs）。

所有函数把 SQLAlchemy 异常留给 db.session_scope 统一包装为 DatabaseUnavailableError；
对话日志写入用 safe 版本：记录失败只打日志，不影响正常响应返回。
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from pydantic import ValidationError
from sqlalchemy import delete, select

from app.core.db import session_scope
from app.core.errors import DatabaseUnavailableError
from app.models import ChatLogRecord, TripRecord
from app.schemas import TripPlan, TripSummary

logger = logging.getLogger(__name__)


def _as_utc(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def save_trip(plan: TripPlan, preference: str | None = None) -> str:
    """新增或按 plan_id 更新一条行程；返回 "created" 或 "updated"。"""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    payload = plan.model_dump_json()
    with session_scope() as session:
        record = session.scalar(select(TripRecord).where(TripRecord.plan_id == plan.plan_id))
        if record is None:
            record = TripRecord(
                plan_id=plan.plan_id,
                city=plan.city,
                days=plan.days,
                budget=float(plan.budget),
                preference=(preference or "学生穷游")[:300],
                itinerary_json=payload,
                created_at=now,
                updated_at=now,
            )
            session.add(record)
            action = "created"
        else:
            record.city = plan.city
            record.days = plan.days
            record.budget = float(plan.budget)
            if preference:
                record.preference = preference[:300]
            record.itinerary_json = payload
            record.updated_at = now
            action = "updated"
    logger.info("行程已写入 MySQL：plan_id=%s action=%s city=%s days=%d", plan.plan_id, action, plan.city, plan.days)
    return action


def _summary_from_record(record: TripRecord) -> TripSummary | None:
    try:
        plan = TripPlan.model_validate_json(record.itinerary_json)
    except (ValidationError, ValueError) as exc:
        logger.warning("行程记录解析失败（plan_id=%s）：%s", record.plan_id, exc)
        return None
    return TripSummary(
        plan_id=record.plan_id,
        city=plan.city,
        days=plan.days,
        budget=float(plan.budget),
        preference=record.preference or "学生穷游",
        total_estimated_cost=float(plan.total_estimated_cost),
        summary=plan.summary,
        sources=list(plan.sources),
        created_at=_as_utc(record.created_at),
        updated_at=_as_utc(record.updated_at),
    )


def list_trips(limit: int = 50) -> list[TripSummary]:
    """历史行程列表，按更新时间倒序。"""
    with session_scope() as session:
        records = list(
            session.scalars(
                select(TripRecord).order_by(TripRecord.updated_at.desc(), TripRecord.id.desc()).limit(limit)
            )
        )
    summaries: list[TripSummary] = []
    for record in records:
        summary = _summary_from_record(record)
        if summary is not None:
            summaries.append(summary)
    return summaries


def get_trip(plan_id: str) -> TripPlan | None:
    """按 plan_id 读取完整行程；不存在或内容损坏返回 None。"""
    with session_scope() as session:
        record = session.scalar(select(TripRecord).where(TripRecord.plan_id == plan_id))
    if record is None:
        return None
    try:
        return TripPlan.model_validate_json(record.itinerary_json)
    except (ValidationError, ValueError) as exc:
        logger.warning("行程记录解析失败（plan_id=%s）：%s", plan_id, exc)
        return None


def delete_trip(plan_id: str) -> bool:
    """按 plan_id 删除行程；返回是否确实删除了一条记录。"""
    with session_scope() as session:
        result = session.execute(delete(TripRecord).where(TripRecord.plan_id == plan_id))
        deleted = (result.rowcount or 0) > 0
    if deleted:
        logger.info("历史行程已删除：plan_id=%s", plan_id)
    return deleted


def save_chat_log(
    *,
    session_id: str,
    intent: str,
    user_message: str,
    reply: dict[str, Any],
    blocked: bool,
) -> None:
    """写入一条对话/安全审计日志。"""
    record = ChatLogRecord(
        session_id=(session_id or "anonymous")[:64],
        intent=(intent or "unknown")[:32],
        user_message=user_message or "",
        reply_json=json.dumps(reply, ensure_ascii=False, default=str),
        blocked=bool(blocked),
        created_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )
    with session_scope() as session:
        session.add(record)


def save_chat_log_safe(
    *,
    session_id: str,
    intent: str,
    user_message: str,
    reply: dict[str, Any],
    blocked: bool,
) -> bool:
    """对话日志兜底写入：数据库异常只记录错误日志，不影响接口返回。"""
    try:
        save_chat_log(
            session_id=session_id,
            intent=intent,
            user_message=user_message,
            reply=reply,
            blocked=blocked,
        )
        return True
    except DatabaseUnavailableError as exc:
        logger.error("对话日志写入失败（不影响响应）：intent=%s blocked=%s err=%s", intent, blocked, exc)
        return False


def list_recent_chat_logs(limit: int = 20) -> list[dict[str, Any]]:
    """最近对话日志（便于排查与测试）。"""
    with session_scope() as session:
        records = list(
            session.scalars(select(ChatLogRecord).order_by(ChatLogRecord.id.desc()).limit(limit))
        )
    return [
        {
            "id": record.id,
            "session_id": record.session_id,
            "intent": record.intent,
            "user_message": record.user_message,
            "reply_json": record.reply_json,
            "blocked": record.blocked,
            "created_at": _as_utc(record.created_at),
        }
        for record in records
    ]
