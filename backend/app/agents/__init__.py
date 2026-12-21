"""Agent 预留包。

下一步计划：
1. 定义行程规划 Agent 的工具：search_knowledge、build_plan、revise_plan；
2. 通过 PlannerService 协议替换当前的 MockKnowledgePlanner；
3. 继续复用 /api/v1/plan 的请求与 TripPlan 响应结构。

MVP-0 仅保留包结构，不接入真实大模型。
"""
