"""MySQL 连接管理（SQLAlchemy + PyMySQL）。

约定：
- 连接串从 MYSQL_URL 读取（backend/.env），代码与日志里不出现密码；
- 启动时调用 init_db() 自动建表；MySQL 暂不可用时只记录错误、不让服务崩溃；
- 所有数据库异常统一包装为 DatabaseUnavailableError，由路由层映射为 503；
- 单元测试可把 MYSQL_URL 指到 SQLite 内存库（sqlite+pysqlite:///:memory:）。
"""

from __future__ import annotations

import logging
import re
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.core.errors import DatabaseUnavailableError

logger = logging.getLogger(__name__)

_CREDENTIALS_RE = re.compile(r"(://[^:/@\s]+:)([^@\s]+)(@)")


class Base(DeclarativeBase):
    """所有 ORM 模型的基类。"""


_engine: Engine | None = None
_engine_url: str = ""
_session_factory: sessionmaker[Session] | None = None
_engine_lock = threading.Lock()


def sanitize_dsn(text_value: str) -> str:
    """隐藏连接串里的密码部分，避免写进日志或错误信息。"""
    return _CREDENTIALS_RE.sub(r"\1***\3", text_value or "")


def get_engine(settings: Settings | None = None) -> Engine:
    """按当前 MYSQL_URL 获取（并缓存）SQLAlchemy Engine。"""
    settings = settings or get_settings()
    url = (settings.mysql_url or "").strip()
    if not url:
        raise DatabaseUnavailableError(
            "未配置 MYSQL_URL：请在后端 backend/.env 中设置 MySQL 连接串（campus_trip 库）后重试。"
        )

    global _engine, _engine_url, _session_factory
    if _engine is not None and _engine_url == url:
        return _engine

    with _engine_lock:
        if _engine is not None and _engine_url == url:
            return _engine
        kwargs: dict[str, Any] = {"pool_pre_ping": True, "future": True}
        if url.startswith("sqlite"):
            kwargs["connect_args"] = {"check_same_thread": False}
            if ":memory:" in url:
                kwargs["poolclass"] = StaticPool
        else:
            kwargs.update(pool_recycle=1800, pool_size=5, max_overflow=10, pool_timeout=10)
        try:
            engine = create_engine(url, **kwargs)
        except Exception as exc:  # noqa: BLE001 - 连接串写错时给出清晰中文提示
            raise DatabaseUnavailableError(f"MYSQL_URL 配置有误：{sanitize_dsn(str(exc))[:240]}") from exc
        _engine = engine
        _engine_url = url
        _session_factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
        return engine


def reset_engine() -> None:
    """丢弃缓存的 Engine（测试切换数据库或重载配置时使用）。"""
    global _engine, _engine_url, _session_factory
    with _engine_lock:
        if _engine is not None:
            try:
                _engine.dispose()
            except Exception:  # noqa: BLE001 - 释放失败不影响重置
                pass
        _engine = None
        _engine_url = ""
        _session_factory = None


def init_db(settings: Settings | None = None) -> bool:
    """启动时自动建表。返回是否成功；失败只记录清晰错误，不抛异常中断服务启动。"""
    settings = settings or get_settings()
    url = (settings.mysql_url or "").strip()
    if not url:
        logger.warning("未配置 MYSQL_URL：行程历史与对话日志持久化不可用（其余接口仍可使用）。")
        return False
    try:
        from app import models  # noqa: F401, PLC0415 - 导入以注册 ORM 表到 Base.metadata

        engine = get_engine(settings)
        Base.metadata.create_all(bind=engine)
        logger.info("MySQL 数据表已就绪：trips、chat_logs（%s）", sanitize_dsn(url))
        return True
    except DatabaseUnavailableError as exc:
        logger.error("MySQL 初始化失败：%s", exc)
        return False
    except SQLAlchemyError as exc:
        logger.error(
            "MySQL 初始化失败：无法连接或建表（%s）。请确认 MySQL 服务已启动、数据库 campus_trip 已创建且 MYSQL_URL 正确。",
            sanitize_dsn(str(exc))[:240],
        )
        return False
    except Exception as exc:  # noqa: BLE001 - 启动阶段不让服务崩溃
        logger.error("MySQL 初始化出现未知错误：%s", sanitize_dsn(str(exc))[:240])
        return False


def check_database(settings: Settings | None = None) -> bool:
    """执行 SELECT 1 检查数据库连通性；失败抛出 DatabaseUnavailableError。"""
    try:
        engine = get_engine(settings)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except DatabaseUnavailableError:
        raise
    except SQLAlchemyError as exc:
        logger.error("数据库连接检查失败：%s", sanitize_dsn(str(exc))[:240])
        raise DatabaseUnavailableError(
            "MySQL 暂时不可用：请确认 MySQL 服务已启动、campus_trip 数据库存在且 MYSQL_URL 配置正确。"
        ) from exc


@contextmanager
def session_scope() -> Iterator[Session]:
    """事务会话：正常提交，异常回滚，并把数据库异常包装为 DatabaseUnavailableError。"""
    get_engine()
    factory = _session_factory
    if factory is None:  # pragma: no cover - get_engine 已保证初始化
        raise DatabaseUnavailableError("数据库尚未初始化，请稍后重试。")
    session = factory()
    try:
        yield session
        session.commit()
    except DatabaseUnavailableError:
        session.rollback()
        raise
    except SQLAlchemyError as exc:
        session.rollback()
        logger.error("数据库读写失败：%s", sanitize_dsn(str(exc))[:300])
        raise DatabaseUnavailableError(
            "数据库操作失败：请确认 MySQL 服务已启动、campus_trip 数据库存在且 MYSQL_URL 配置正确。"
        ) from exc
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
