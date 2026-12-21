"""业务异常类型统一放在这里，路由层 / 应用层负责映射为 HTTP 状态码。"""

from __future__ import annotations

from collections.abc import Sequence


class KnowledgeBaseError(RuntimeError):
    """城市知识库缺失或格式异常。"""


class CityNotSupportedError(LookupError):
    """请求的城市不在静态知识库收录范围内。"""

    def __init__(self, raw_city: str, supported_names: Sequence[str] | None = None) -> None:
        self.raw_city = raw_city
        self.supported = list(supported_names or [])
        shown = (raw_city or "").strip() or "空"
        if self.supported:
            message = (
                f"暂不支持目的地「{shown}」。当前知识库已收录 {len(self.supported)} 个城市："
                f"{'、'.join(self.supported)}，请从这些城市中选择。"
            )
        else:
            message = f"暂不支持目的地「{shown}」，请从已收录城市中选择。"
        super().__init__(message)


class LLMNotConfiguredError(RuntimeError):
    """未配置大模型密钥。"""

    def __init__(
        self,
        message: str = "未配置大模型密钥：请在后端 backend/.env 中设置 LLM_API_KEY 后重试。",
    ) -> None:
        super().__init__(message)


class LLMCallError(RuntimeError):
    """调用大模型服务失败（网络、鉴权、限流、上游错误等）。"""


class LLMOutputError(RuntimeError):
    """大模型返回内容无法解析为合法 JSON 或无法通过字段校验（已修复重试一次）。"""


class EmbeddingError(RuntimeError):
    """向量化服务调用失败，调用方应自动降级到本地混合检索。"""


class DatabaseUnavailableError(RuntimeError):
    """MySQL 未配置、连接失败或读写异常（接口层映射为 503，不让服务崩溃）。"""


class InjectionBlockedError(ValueError):
    """检测到疑似提示词注入或越权指令。"""

    def __init__(self, rule: str) -> None:
        self.rule = rule
        super().__init__(f"检测到疑似提示词注入（命中规则「{rule}」），已拒绝处理。")
