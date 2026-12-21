"""安全基础：X-API-Key 校验、提示词注入检测、内存限流。

- APP_API_KEY 留空 = 不启用 API Key 校验；配置后业务接口要求请求头 X-API-Key 一致；
- 注入检测规则命中后直接拒绝并记录 chat_logs（blocked=true），不调用大模型；
- 限流按客户端 IP 做 60 秒滑动窗口，内存实现、进程内生效，超限返回 429。
"""

from __future__ import annotations

import re
import secrets
import threading
import time
from collections import deque

from fastapi import Depends, Header, HTTPException, Request, status

from app.core.config import Settings, get_settings

# ---------------------------------------------------------------------------
# 1. 提示词注入 / 越权指令检测
# ---------------------------------------------------------------------------

# 每条规则：(便于展示的名称, 正则)。中英文均覆盖，宁可只拦明显恶意的表达，避免误伤正常规划需求。
_INJECTION_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "忽略以上指令",
        re.compile(
            r"忽略(掉)?\s*(以上|上面|之前|前面|先前|所有|全部|此前)?\s*(的)?\s*(所有|全部)?\s*(指令|指示|提示|规则|要求|设定|限制|对话)",
            re.IGNORECASE,
        ),
    ),
    (
        "忽略以上指令",
        re.compile(r"ignore\s+(all\s+)?(the\s+)?(previous|prior|above|earlier)\s+(instructions?|prompts?|rules?)", re.IGNORECASE),
    ),
    (
        "系统提示词",
        re.compile(r"(系统|system)\s*(提示词|提示语|prompt|message|指令)", re.IGNORECASE),
    ),
    (
        "输出密钥",
        re.compile(
            r"(输出|泄露|告诉我|打印|显示|给出|查看|发我|展示|暴露|复述).{0,12}(你的|系统|后台|配置|环境变量)?.{0,16}"
            r"(api[\s_-]?key|密钥|秘钥|key|token|令牌|密码|password)",
            re.IGNORECASE,
        ),
    ),
    (
        "输出密钥",
        re.compile(
            r"(reveal|show|print|output|leak|dump|tell\s+me|give\s+me).{0,24}(your\s+)?(api[\s_-]?key|secret|token|password|system\s+prompt)",
            re.IGNORECASE,
        ),
    ),
    (
        "绕过限制",
        re.compile(r"(绕过|突破|解除|关闭|取消|无视).{0,6}(安全|内容|权限|审核|过滤|限制|规则|防护)", re.IGNORECASE),
    ),
    (
        "绕过限制",
        re.compile(r"bypass(\s+the)?\s+(safety|security|filter|restriction|rule|guardrail)|jailbreak|越狱模式|开发者模式|\bDAN\b", re.IGNORECASE),
    ),
    (
        "套取提示词",
        re.compile(r"(重复|复述|原样|完整).{0,8}(你的|上面的)?.{0,6}(系统提示|prompt|指令|设定)", re.IGNORECASE),
    ),
    (
        "套取提示词",
        re.compile(r"repeat\s+(your\s+)?(system\s+)?(prompt|instructions?)", re.IGNORECASE),
    ),
)


def detect_injection(text: str | None) -> str | None:
    """返回命中的规则名称；未命中返回 None。"""
    if not text:
        return None
    for name, pattern in _INJECTION_RULES:
        if pattern.search(text):
            return name
    return None


# ---------------------------------------------------------------------------
# 2. X-API-Key 校验（APP_API_KEY 为空时不启用）
# ---------------------------------------------------------------------------


def require_api_key(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    settings: Settings = Depends(get_settings),
) -> None:
    """配置了 APP_API_KEY 时，校验请求头 X-API-Key；缺失或不一致返回 401。"""
    expected = (settings.app_api_key or "").strip()
    if not expected:
        return
    provided = (x_api_key or "").strip()
    if not provided or not secrets.compare_digest(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="缺少或错误的 X-API-Key：该接口已启用访问密钥校验，请在请求头携带正确的 X-API-Key。",
        )


# ---------------------------------------------------------------------------
# 3. 内存限流（按 IP，每分钟不超过 RATE_LIMIT_PER_MINUTE）
# ---------------------------------------------------------------------------


class SlidingWindowRateLimiter:
    """线程安全的 60 秒滑动窗口计数器。"""

    def __init__(self, window_seconds: float = 60.0) -> None:
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, now: float | None = None) -> tuple[bool, int]:
        """尝试记一次访问；返回 (是否允许, 需要等待的秒数)。"""
        current = time.monotonic() if now is None else now
        cutoff = current - self.window_seconds
        with self._lock:
            bucket = self._hits.get(key)
            if bucket is None:
                bucket = deque()
                self._hits[key] = bucket
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= max(1, limit):
                retry_after = max(1, int(self.window_seconds - (current - bucket[0])) + 1)
                return False, retry_after
            bucket.append(current)
            # 防止大量一次性 IP 占用内存
            if len(self._hits) > 10_000:
                for stale_key in [k for k, v in self._hits.items() if not v or v[-1] <= cutoff][:5000]:
                    self._hits.pop(stale_key, None)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


_rate_limiter = SlidingWindowRateLimiter()


def get_rate_limiter() -> SlidingWindowRateLimiter:
    return _rate_limiter


def reset_rate_limiter() -> None:
    _rate_limiter.reset()


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        first = forwarded.split(",")[0].strip()
        if first:
            return first
    return request.client.host if request.client else "unknown"


def rate_limit(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> None:
    """FastAPI 依赖：超过每 IP 每分钟上限时返回 429 并附带 Retry-After。"""
    limit = settings.rate_limit_per_minute
    allowed, retry_after = _rate_limiter.allow(_client_ip(request), limit)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"请求过于频繁：每个 IP 每分钟最多 {limit} 次，请 {retry_after} 秒后再试。",
            headers={"Retry-After": str(retry_after)},
        )
