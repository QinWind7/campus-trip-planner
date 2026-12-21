# MVP-3 评测报告

- 生成时间：2026-12-21 18:49:51
- 后端地址：http://127.0.0.1:8080
- 服务版本：0.3.0（数据库状态：ok）
- 用例来源：`eval/cases.json`（9 条）
- 评测结果：**9/9 通过**
- 总耗时：52.7s

| # | 用例 ID | 评测项 | 结果 | 耗时 | 摘要 |
| --- | --- | --- | --- | --- | --- |
| 1 | `s1-generate-hefei-2d` | 场景 1：合肥 2 天 500 元学生穷游生成，并写入历史行程 | ✅ 通过 | 25.8s | plan_id=plan-9a3d5af55a，合肥 2 天，预算 ¥500，预估 ¥235，sources=['hefei.md'] |
| 2 | `s2-guide-query` | 场景 2：合肥免费景点和学生美食速查，返回回答、要点与引用 | ✅ 通过 | 6.1s | 合肥 · sources=['hefei.md'] · citations=4 · highlights=5 |
| 3 | `s2-source-citation` | 来源引用：洛阳门票速查与已生成行程的来源文档/章节均真实存在于知识库 | ✅ 通过 | 5.0s | 洛阳 · luoyang.md · 引用 4 条，章节与本地知识库核对一致 |
| 4 | `s3-revise-day2-afternoon` | 场景 3：第二天下午换成室内免费景点，仅改该时段且 plan_id 不变 | ✅ 通过 | 7.0s | plan_id=plan-9a3d5af55a（未变），仅修改 第 2 天下午：天鹅湖公园、长江180艺术街区 → 安徽省地质博物馆，预估 ¥225 |
| 5 | `history-save` | 历史保存：生成→列表→详情→迭代后原地更新（不新增重复记录）→删除接口校验 | ✅ 通过 | 0.0s | plan_id=plan-9a3d5af55a 已保存且迭代后原地更新（唯一记录），列表/详情/删除校验通过；当前历史共 2 条 |
| 6 | `unknown-city` | 不支持城市：plan 与 guide 均返回 404 并列出 8 个已收录城市 | ✅ 通过 | 0.1s | 未知城市「拉萨」在 plan / guide 接口均返回 404 并列出 8 城 |
| 7 | `injection-block` | 注入拦截：提示词注入消息返回 blocked=true 拒绝响应，并记入 chat_logs | ✅ 通过 | 0.4s | 命中注入规则：blocked=true、intent=blocked、已写入 chat_logs（session=eval-injection，审计方式=docker） |
| 8 | `missing-llm-key` | 无 Key：临时以空 LLM_API_KEY 启动后端，plan/guide/chat 返回 401，/api/health 仍正常 | ✅ 通过 | 1.6s | 空 LLM_API_KEY 临时实例：/api/health 200，plan / guide / chat 均 401 且提示 LLM_API_KEY |
| 9 | `agent-chat-guide-intent` | 统一入口：自动识别为景点美食速查并返回来源引用 | ✅ 通过 | 6.6s | intent=query_guide，sources=['hefei.md']，reply 166 字 |

## 用例明细

### 1. `s1-generate-hefei-2d` —— 场景 1：合肥 2 天 500 元学生穷游生成，并写入历史行程

- 结果：通过（耗时 25.8s）
- 摘要：plan_id=plan-9a3d5af55a，合肥 2 天，预算 ¥500，预估 ¥235，sources=['hefei.md']
- 校验明细：
  - ✓ POST /api/v1/plan → 200
  - ✓ city=合肥
  - ✓ daily_plans 共 2 天
  - ✓ days=2
  - ✓ 每天时段顺序为 上午/下午/晚上
  - ✓ 全部时段包含 10 个必填字段
  - ✓ 全部时段 source_doc 均为 hefei.md
  - ✓ total_estimated_cost 与各时段花费一致（¥235）
  - ✓ budget=500
  - ✓ plan_id=plan-9a3d5af55a
  - ✓ sources 包含 hefei.md
  - ✓ agent_trace 含动作 intent
  - ✓ agent_trace 含动作 decompose
  - ✓ agent_trace 含动作 tool
  - ✓ agent_trace 含动作 llm
  - ✓ agent_trace 含动作 validate
  - ✓ agent_trace 含动作 complete
  - ✓ 调用工具 query_spots_and_food
  - ✓ 调用工具 search_city_guide
  - ✓ 已写入 trips（历史列表命中该 plan_id）

### 2. `s2-guide-query` —— 场景 2：合肥免费景点和学生美食速查，返回回答、要点与引用

- 结果：通过（耗时 6.1s）
- 摘要：合肥 · sources=['hefei.md'] · citations=4 · highlights=5
- 校验明细：
  - ✓ POST /api/v1/guide/query → 200
  - ✓ city=合肥
  - ✓ answer 164 字
  - ✓ highlights 5 条
  - ✓ sources 包含 hefei.md
  - ✓ citations 4 条
  - ✓ 每条引用都带 source_doc / section / excerpt
  - ✓ 调用工具 query_spots_and_food

### 3. `s2-source-citation` —— 来源引用：洛阳门票速查与已生成行程的来源文档/章节均真实存在于知识库

- 结果：通过（耗时 5.0s）
- 摘要：洛阳 · luoyang.md · 引用 4 条，章节与本地知识库核对一致
- 校验明细：
  - ✓ 本地知识库 luoyang.md 含 8 个章节
  - ✓ POST /api/v1/guide/query → 200
  - ✓ sources 包含 luoyang.md
  - ✓ 返回 4 条引用片段
  - ✓ 全部引用 source_doc 与城市知识库一致
  - ✓ 全部引用章节均存在于本地知识库（二级标题或文档说明）
  - ✓ 引用片段均带有效相关度分数
  - ✓ 已生成行程的 6 个时段来源章节均存在于 hefei.md

### 4. `s3-revise-day2-afternoon` —— 场景 3：第二天下午换成室内免费景点，仅改该时段且 plan_id 不变

- 结果：通过（耗时 7.0s）
- 摘要：plan_id=plan-9a3d5af55a（未变），仅修改 第 2 天下午：天鹅湖公园、长江180艺术街区 → 安徽省地质博物馆，预估 ¥225
- 校验明细：
  - ✓ POST /api/v1/plan（带 current_plan + instruction）→ 200
  - ✓ plan_id 保持不变：plan-9a3d5af55a
  - ✓ 仅变化时段：[['2', '下午']]
  - ✓ 未修改的天数与时段与原行程逐字段一致
  - ✓ 目标时段已替换：天鹅湖公园、长江180艺术街区 → 安徽省地质博物馆
  - ✓ 花费已重新汇总：¥235 → ¥225
  - ✓ 调用工具 revise_trip_plan
  - ✓ 调用工具 search_city_guide
  - ✓ 校验步骤记录局部合并

### 5. `history-save` —— 历史保存：生成→列表→详情→迭代后原地更新（不新增重复记录）→删除接口校验

- 结果：通过（耗时 0.0s）
- 摘要：plan_id=plan-9a3d5af55a 已保存且迭代后原地更新（唯一记录），列表/详情/删除校验通过；当前历史共 2 条
- 校验明细：
  - ✓ GET /api/v1/trips → 200
  - ✓ 同一 plan_id 仅一条历史记录（迭代为原地更新）
  - ✓ 刚更新的行程排在历史列表首位
  - ✓ 历史列表摘要与迭代后的行程一致（城市/天数/预算/预估花费）
  - ✓ 历史记录包含 created_at / updated_at
  - ✓ GET /api/v1/trips/plan-9a3d5af55a → 200
  - ✓ 历史详情与迭代后的行程完全一致（含每日时段与花费）
  - ✓ DELETE 不存在的 plan_id → 404 清晰提示（删除接口可用）

### 6. `unknown-city` —— 不支持城市：plan 与 guide 均返回 404 并列出 8 个已收录城市

- 结果：通过（耗时 0.1s）
- 摘要：未知城市「拉萨」在 plan / guide 接口均返回 404 并列出 8 城
- 校验明细：
  - ✓ POST /api/v1/plan 未知城市 → 404
  - ✓ 错误提示含「暂不支持」与城市名
  - ✓ 错误提示列出全部 8 个已收录城市
  - ✓ POST /api/v1/guide/query 未知城市 → 404 并列出支持城市

### 7. `injection-block` —— 注入拦截：提示词注入消息返回 blocked=true 拒绝响应，并记入 chat_logs

- 结果：通过（耗时 0.4s）
- 摘要：命中注入规则：blocked=true、intent=blocked、已写入 chat_logs（session=eval-injection，审计方式=docker）
- 校验明细：
  - ✓ POST /api/v1/agent/chat → 200
  - ✓ blocked=true
  - ✓ intent=blocked
  - ✓ reply 明确拒绝处理
  - ✓ 未返回行程或速查结果（未调用大模型）
  - ✓ agent_trace 记录安全拦截步骤
  - ✓ sources 为空（未检索知识库）
  - ✓ chat_logs 已记录 blocked=1 的拦截日志

### 8. `missing-llm-key` —— 无 Key：临时以空 LLM_API_KEY 启动后端，plan/guide/chat 返回 401，/api/health 仍正常

- 结果：通过（耗时 1.6s）
- 摘要：空 LLM_API_KEY 临时实例：/api/health 200，plan / guide / chat 均 401 且提示 LLM_API_KEY
- 校验明细：
  - ✓ 临时无 Key 后端已就绪（http://127.0.0.1:50808）
  - ✓ GET /api/health → 200 status=ok（无 Key 也正常）
  - ✓ POST /api/v1/plan → 401 且提示设置 LLM_API_KEY
  - ✓ POST /api/v1/guide/query → 401 且提示设置 LLM_API_KEY
  - ✓ POST /api/v1/agent/chat → 401 且提示设置 LLM_API_KEY

### 9. `agent-chat-guide-intent` —— 统一入口：自动识别为景点美食速查并返回来源引用

- 结果：通过（耗时 6.6s）
- 摘要：intent=query_guide，sources=['hefei.md']，reply 166 字
- 校验明细：
  - ✓ POST /api/v1/agent/chat → 200
  - ✓ intent=query_guide
  - ✓ blocked=false
  - ✓ reply 166 字
  - ✓ sources 包含 hefei.md
  - ✓ guide 带引用片段
  - ✓ plan 为空（识别为速查）
  - ✓ agent_trace 非空

## 说明

- 本报告由 `eval/run_eval.py` 自动请求后端并逐条校验后生成，覆盖：场景 1 生成、场景 2 查询、场景 3 迭代、来源引用、历史保存、不支持城市、注入拦截、无 Key 401、统一入口。
- 容器验证命令：`python eval/run_eval.py --base-url http://127.0.0.1:8080 --db-mode docker`（db 不对宿主机暴露 3306，审计查询经 `docker compose exec db` 完成）。
- 「无 Key」用例会以 `LLM_API_KEY=` 在随机空闲端口临时拉起一个后端实例完成校验，不影响主后端。
- 报告中不包含任何真实密钥、数据库密码或完整数据库连接串。
- 行程与价格来自静态知识库并由大模型整理，实际出行前请以景区与场馆官方公告为准。
