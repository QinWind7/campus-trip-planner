"""兼容 OpenAI 协议的 LLM 调用封装。

职责：
- POST {LLM_BASE_URL}/chat/completions，支持 JSON 模式（response_format=json_object）；
- 容错解析：去掉 Markdown 代码块 / 截取首个 JSON 对象；
- 一次修复重试：JSON 解析或字段校验失败时，把错误回传给模型要求重新输出；
- 所有调用只记录模型名、耗时、token 用量与失败原因，不打印密钥。
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Callable, Sequence
from typing import Any, TypeVar

import httpx2 as httpx

from app.core.errors import LLMCallError, LLMOutputError

logger = logging.getLogger(__name__)

T = TypeVar("T")
ChatMessage = dict[str, str]
ChatFn = Callable[[list[ChatMessage], dict[str, Any] | None], str]

_CODE_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.DOTALL)


def extract_json_object(text: str) -> dict[str, Any]:
    """从模型文本中提取 JSON 对象；兼容 ```json 代码块和前后解释文字。"""
    raw = (text or "").strip().lstrip("\ufeff")
    if not raw:
        raise ValueError("模型返回内容为空")
    if raw.startswith("```"):
        raw = _CODE_FENCE.sub("", raw).strip()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as first_error:
        start = raw.find("{")
        end = raw.rfind("}")
        if start == -1 or end <= start:
            raise ValueError(f"未找到 JSON 对象（{first_error.msg}）") from first_error
        try:
            data = json.loads(raw[start : end + 1])
        except json.JSONDecodeError as second_error:
            raise ValueError(f"JSON 语法错误（{second_error.msg}）") from second_error
    if not isinstance(data, dict):
        raise ValueError("JSON 最外层必须是对象")
    return data


def _compact_error(exc: Exception) -> str:
    text = " ".join(str(exc).split())
    return text[:600] if text else exc.__class__.__name__


def _parse_provider_error(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return (response.text or "").strip()[:300]
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict):
            message = error.get("message") or error.get("code") or ""
            return str(message)[:300]
        if isinstance(error, str):
            return error[:300]
        if body.get("message"):
            return str(body["message"])[:300]
    return str(body)[:300]


class LLMClient:
    """OpenAI 兼容 Chat Completions 客户端。"""

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        timeout: float = 90.0,
        max_repair_retries: int = 1,
        chat_fn: ChatFn | None = None,
        extra_body: dict[str, Any] | None = None,
    ) -> None:
        self.api_key = api_key
        self.base_url = (base_url or "").rstrip("/")
        self.model = model or "gpt-4o-mini"
        self.timeout = timeout
        # 需求约定“一次修复重试”，这里保留参数但限制在 0-1 次，避免重复烧 token。
        self.max_repair_retries = max(0, min(max_repair_retries, 1))
        self._chat_fn = chat_fn
        # 兼容 DashScope 等厂商的额外请求参数（例如 {"enable_thinking": False} 降低延迟）
        self.extra_body: dict[str, Any] = dict(extra_body or {})

    # ------------------------------------------------------------------ HTTP
    def _complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float,
        max_tokens: int,
        response_format: dict[str, Any] | None,
    ) -> str:
        message_list = [dict(message) for message in messages]
        if self._chat_fn is not None:
            return self._chat_fn(message_list, response_format)

        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": message_list,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if response_format is not None:
            payload["response_format"] = response_format
        for key, value in self.extra_body.items():
            payload.setdefault(key, value)

        attempt = 0
        while True:
            attempt += 1
            started = time.perf_counter()
            try:
                response = httpx.post(url, headers=headers, json=payload, timeout=self.timeout)
            except httpx.TimeoutException as exc:
                logger.error("LLM 请求超时：model=%s timeout=%ss", self.model, self.timeout)
                raise LLMCallError("大模型请求超时，请稍后重试或缩短行程天数。") from exc
            except httpx.HTTPError as exc:
                logger.error("LLM 网络错误：model=%s error=%s", self.model, exc)
                raise LLMCallError("无法连接大模型服务，请检查网络或 LLM_BASE_URL。") from exc

            elapsed = time.perf_counter() - started

            if response.status_code >= 400:
                message = _parse_provider_error(response)
                logger.warning(
                    "LLM 返回错误：status=%s model=%s elapsed=%.1fs message=%s",
                    response.status_code,
                    self.model,
                    elapsed,
                    message,
                )
                # 部分兼容服务不支持 response_format=json_object，降级为纯提示词 JSON 再试一次。
                if (
                    attempt == 1
                    and "response_format" in payload
                    and response.status_code in (400, 422)
                    and any(token in message.lower() for token in ("response_format", "json_object", "json mode"))
                ):
                    payload.pop("response_format", None)
                    logger.warning("大模型不支持 response_format=json_object，去掉该参数后重试一次。")
                    continue
                # 不同厂商对额外参数（如 enable_thinking）支持不一致：去掉后重试一次
                if (
                    attempt == 1
                    and self.extra_body
                    and response.status_code in (400, 422)
                    and any(key in payload for key in self.extra_body)
                ):
                    for key in self.extra_body:
                        payload.pop(key, None)
                    logger.warning(
                        "大模型服务不接受额外参数 %s（HTTP %s），去掉后重试一次。",
                        sorted(self.extra_body),
                        response.status_code,
                    )
                    continue
                if response.status_code in (401, 403):
                    raise LLMCallError("大模型服务鉴权失败，请检查后端 LLM_API_KEY 是否有效。")
                if response.status_code == 429:
                    raise LLMCallError("大模型服务限流或额度不足（HTTP 429），请稍后重试。")
                raise LLMCallError(f"大模型服务返回错误（HTTP {response.status_code}）：{message}")

            try:
                body = response.json()
                choice = body["choices"][0]
                message_obj = choice.get("message") or {}
                content = message_obj.get("content")
                if isinstance(content, list):
                    content = "".join(
                        str(item.get("text", "")) if isinstance(item, dict) else str(item)
                        for item in content
                    )
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                logger.error("LLM 响应格式异常：status=%s body=%s", response.status_code, response.text[:200])
                raise LLMCallError("大模型返回格式异常，请稍后重试。") from exc

            if not isinstance(content, str) or not content.strip():
                logger.error("LLM 返回空内容：model=%s finish_reason=%s", self.model, choice.get("finish_reason"))
                raise LLMCallError("大模型返回内容为空，请稍后重试。")

            usage = body.get("usage") or {}
            logger.info(
                "LLM 调用成功：model=%s elapsed=%.1fs messages=%d tokens=%s content_len=%d finish=%s",
                self.model,
                elapsed,
                len(message_list),
                f"{usage.get('prompt_tokens', '-')}+{usage.get('completion_tokens', '-')}",
                len(content),
                choice.get("finish_reason"),
            )
            return content

    # ------------------------------------------------------------------ API
    def chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.3,
        max_tokens: int = 2000,
    ) -> str:
        return self._complete(messages, temperature=temperature, max_tokens=max_tokens, response_format=None)

    def chat_json(
        self,
        messages: Sequence[ChatMessage],
        *,
        validator: Callable[[dict[str, Any]], T] | None = None,
        temperature: float = 0.3,
        max_tokens: int = 4000,
        response_format: bool = True,
    ) -> Any:
        """调用模型并解析 JSON；解析或 validator 校验失败时自动修复重试一次。"""
        request_messages: list[ChatMessage] = [dict(message) for message in messages]
        response_format_payload = {"type": "json_object"} if response_format else None
        last_error = "未知错误"

        for attempt in range(self.max_repair_retries + 1):
            content = self._complete(
                request_messages,
                temperature=temperature,
                max_tokens=max_tokens,
                response_format=response_format_payload,
            )
            try:
                data = extract_json_object(content)
                if validator is not None:
                    return validator(data)
                return data
            except (ValueError, TypeError, KeyError) as exc:
                last_error = _compact_error(exc)
                logger.warning(
                    "LLM JSON 输出校验失败：attempt=%d/%d error=%s",
                    attempt + 1,
                    self.max_repair_retries + 1,
                    last_error,
                )
                if attempt >= self.max_repair_retries:
                    break
                request_messages = [
                    *request_messages,
                    {"role": "assistant", "content": content[:6000]},
                    {
                        "role": "user",
                        "content": (
                            f"上一次返回的内容无法通过 JSON/字段校验：{last_error}。"
                            "请只返回修正后的完整 JSON 对象，不要使用 Markdown 代码块，不要输出解释或多余文字。"
                        ),
                    },
                ]

        raise LLMOutputError(f"大模型未返回合法结构化结果（已自动修复重试 {self.max_repair_retries} 次）：{last_error}")
