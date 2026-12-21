# 安全评估：OWASP LLM Top 10 对照

> 项目：大学生穷游旅行规划助手 · 版本：v1.0（MVP-3 交付版）
> 评估范围：`backend/`（FastAPI + Agent + RAG + MySQL 持久化）、`frontend/`（Vue 3 静态站点 + Nginx）、`docker-compose.yml` 与部署脚本。
> 评估基准：OWASP Top 10 for LLM Applications（2025）。本评估是课程交付级自查，不等同于第三方渗透测试或等保测评。

## 1. 系统资产与信任边界

| 资产 | 说明 | 敏感级别 |
| --- | --- | --- |
| `LLM_API_KEY` / `EMBEDDING_API_KEY` | 大模型与向量服务密钥，仅存在于服务端环境变量 / 本地 `.env` | 高 |
| `APP_API_KEY` | 可选的业务接口访问门槛（`X-API-Key`） | 中 |
| MySQL 账号密码（`MYSQL_ROOT_PASSWORD` / `MYSQL_PASSWORD`） | 容器启动时注入；不写入镜像与仓库 | 高 |
| 用户消息与行程数据 | `chat_logs`、`trips`；无手机号/身份证/支付信息 | 中/低 |
| 系统提示词与业务规则 | 服务端代码中，不下发前端 | 中 |
| 静态知识库 | `data/cities/*.md`，离线人工整理、代码审查后入库 | 低（完整性敏感） |

**信任边界**：公网浏览器 →（8080，同源 `/api`）→ Nginx → FastAPI（安全层）→ Agent/RAG → 外部模型 API；数据层 MySQL 仅在内部 Docker 网络可达，不对宿主机发布 3306。

## 2. 总体结论

| 维度 | 结论 |
| --- | --- |
| 高风险项 | 未发现「可被直接利用导致密钥泄露、越权写库、远程命令执行」的已知路径 |
| 主要残余风险 | ① 规则型提示词注入检测非穷尽；② 静态前端中的 `VITE_API_KEY` 对访问者可见（若启用 `APP_API_KEY`）；③ 限流为单进程内存实现；④ 模型幻觉/过时信息；⑤ 缺少用户级鉴权与审计隔离 |
| 交付建议 | 公网演示保持 `APP_API_KEY` 留空或仅作轻量门槛；生产化前引入网关限流、WAF、密钥托管、用户鉴权与日志脱敏审计 |

## 3. 风险汇总表

| # | OWASP LLM 风险 | 本系统相关度 | 现状等级 | 主要控制 | 结论 |
| --- | --- | --- | --- | --- | --- |
| LLM01 | Prompt Injection（提示词注入） | 高 | 低–中 | 规则检测 + `blocked` 拒绝 + 不暴露系统提示词 + 输入长度/字段校验 + 输出结构化校验 | 部分缓解，需持续扩充规则 |
| LLM02 | Sensitive Information Disclosure（敏感信息泄露） | 高 | 低 | 密钥仅服务端环境变量；日志/错误脱敏 `sanitize_dsn`；响应不含 DSN/Key；静态站点不打包后端密钥 | 已缓解 |
| LLM03 | Supply Chain（供应链） | 中 | 中 | 依赖版本锁定（`requirements.txt`、`package-lock.json`）；基础镜像固定主版本；`npm ci`；构建上下文排除 `.env` | 部分缓解，未做镜像签名/扫描 |
| LLM04 | Data and Model Poisoning（数据与模型投毒） | 中 | 低 | 知识库为仓库内只读静态文件，无用户上传/抓取入库；模型输出经 Pydantic 校验并强制回填来源 | 已缓解 |
| LLM05 | Improper Output Handling（不当输出处理） | 中 | 低 | 前端 Vue 文本插值自动转义，不使用 `v-html` 渲染模型内容；后端 Pydantic 类型校验；无 shell/SQL 拼接 | 已缓解 |
| LLM06 | Excessive Agency（过度自主性） | 低 | 低 | Agent 工具均为只读检索（`search_city_guide`/`query_spots_and_food`）或纯计算合并（`revise_trip_plan`）；无订票/支付/地图/文件写入/外发请求工具 | 设计上规避 |
| LLM07 | System Prompt Leakage（系统提示词泄露） | 中 | 低–中 | 系统提示词只在服务端；前端与 API 响应不返回提示词；注入检测包含「套取提示词/系统提示词」规则 | 部分缓解（提示词本身非核心机密） |
| LLM08 | Vector and Embedding Weaknesses（向量与嵌入弱点） | 中 | 低 | 知识库静态可信；Chroma 持久化卷仅容器内；无外部用户写入向量库；检索结果回填来源并校验章节存在性 | 已缓解 |
| LLM09 | Misinformation（错误信息） | 高 | 中 | 静态知识库约束 + 引用片段/来源章节 + 页面「预估花费/以官方公告为准」提示 + 结构化字段校验 | 部分缓解（依赖知识库时效与人工核对） |
| LLM10 | Unbounded Consumption（无界消耗） | 高 | 低–中 | 按 IP 限流（`RATE_LIMIT_PER_MINUTE=30`，`/api/health` 除外）；单次调用超时 90s；Nginx 读超时 180s；无 Key 401；单 worker 串行受控 | 已缓解（单进程局限） |

---

## 4. 逐项评估明细

### LLM01 Prompt Injection（提示词注入）

- **攻击面**：`POST /api/v1/agent/chat` 的 `message`；`POST /api/v1/plan` 的 `instruction` / `preference`；`POST /api/v1/guide/query` 的 `query`。
- **已落地控制**：
  - `app/core/security.py::detect_injection()`：中英文规则集，覆盖「忽略以上指令 / ignore previous instructions」「系统提示词 / system prompt」「输出你的 key / reveal your api key」「绕过限制 / bypass restrictions」「套取提示词 / repeat your instructions」等；
  - `/api/v1/agent/chat` 命中：返回 HTTP 200 拒绝 JSON（`blocked=true`、`intent=blocked`、`plan=null`、`guide=null`、`sources=[]`、`agent_trace` 含 `security` 步骤），**不调用大模型、不检索知识库**，并写 `chat_logs(blocked=1)`；
  - `/api/v1/plan`、`/api/v1/guide/query` 命中：返回 HTTP 400 拒绝并写入审计日志；
  - 系统提示词只在服务端拼接，不出现在任何接口响应或前端资源中；
  - 输出必须通过 Pydantic 结构与字段校验；来源文档/章节由服务端校验并回填，模型无法伪造不存在的引用通过评测/校验。
- **验证**：`backend/tests/test_mvp2.py::test_chat_blocks_prompt_injection_and_logs` 参数化 4 条注入消息；`eval/cases.json` 的 `injection_block` 用例校验 `blocked=true` 且 `chat_logs` 存在 `blocked=1` 记录。
- **残余风险**：正则规则可被改写、编码、分片或间接注入绕过；知识库本身若被污染也可能携带指令（当前知识库静态可信）。
- **改进建议**：引入更强护栏（模型侧分类器/双模型审查）、输入长度与字符集限制、对检索片段做指令净化、将安全事件接入告警；在网关/WAF 层增加通用攻击规则。

### LLM02 Sensitive Information Disclosure（敏感信息泄露）

- **已落地控制**：
  - `LLM_API_KEY`、`EMBEDDING_API_KEY`、`MYSQL_URL` 密码只从环境变量读取；`.env` 被 `.gitignore` 忽略且被 `.dockerignore` 排除出镜像；仓库仅提交 `.env.example` 占位符；
  - 错误响应与日志通过 `sanitize_dsn()` 把连接串密码替换为 `***`；`/api/v1/meta` 只返回布尔配置摘要与频率，不含任何 Key/DSN；
  - 前端构建产物不包含后端 Key；后端不把用户输入拼进日志敏感字段之外的调试响应；`/api/health` 不返回 DSN；
  - 评测报告生成前经过字段筛选，脚本说明与报告中明确不包含密钥、密码、完整连接串。
- **验证**：提交前扫描暂存差异（真实 `LLM_API_KEY` / `EMBEDDING_API_KEY` 值、MySQL 明文密码、`sk-` 形态令牌）无命中；`.env`、`logs/`、`.chroma/`、`node_modules/` 被忽略。
- **残余风险**：若管理员将 `APP_API_KEY` 写入前端构建参数 `VITE_API_KEY`，该值会出现在静态 JS 中，任何访问者可读取——它只是轻量门槛，**不能当作秘密**；日志 `chat_logs` 保存用户消息原文，需控制数据库访问权限。
- **改进建议**：生产环境用密钥管理服务（KMS/Secret Manager）；对日志与 `chat_logs` 做保留期与访问审计；如启用访问控制，改用真正的用户鉴权而非静态 Key。

### LLM03 Supply Chain（供应链）

- **已落地控制**：
  - Python 依赖版本精确锁定（`fastapi==0.168.3`、`sqlalchemy==2.1.10`、`pymysql==1.2.4`、`chromadb==1.5.9`、`pydantic==2.14.4` 等）；前端有 `package-lock.json` 并使用 `npm ci`；
  - 镜像来自 Docker 官方库（`python:3.11-slim`、`node:22-alpine`、`nginx:1.27-alpine`、`mysql:8`），构建上下文通过 `.dockerignore` 排除 `.env`/测试/文档；
  - 后端镜像以非 root 用户（uid 10001）运行，缩小容器逃逸后的影响面；未引入第三方插件/动态脚本/远程代码执行。
- **残余风险**：未在 CI 中执行依赖漏洞扫描（`pip-audit`、`npm audit`）与镜像扫描（Trivy）；未固定镜像 digest；构建机与服务器需信任 Docker Hub/镜像源。
- **改进建议**：增加 CI 阶段 `pip-audit` / `npm audit --omit=dev` / Trivy 扫描；使用镜像 digest 固定版本；为阿里云服务器配置可信镜像加速并定期更新基础镜像。

### LLM04 Data and Model Poisoning（数据与模型投毒）

- **已落地控制**：
  - 知识库为仓库内静态 Markdown（`data/cities/*.md`），仅通过代码评审变更，不接受用户上传、网页抓取或对话写入；
  - 检索结果进入提示词前有章节与来源元数据（`source_doc`、`source_section`），生成结果必须携带来源且评测会核对章节存在于本地知识库；
  - 无在线微调/模型训练流程，不把用户消息写回向量库或知识库；`chat_logs` 仅审计用。
- **残余风险**：人工整理的知识库可能包含过时价格/开放时间；模型服务商侧模型更新可能改变输出风格。
- **改进建议**：知识库变更走 PR + 双人复核；为知识库增加「更新时间/来源」字段并定期巡检；对关键事实（免费、学生票）建立抽检用例。

### LLM05 Improper Output Handling（不当输出处理）

- **已落地控制**：
  - 模型输出经 Pydantic 模型（`TripPlan`、`GuideResponse` 等）类型/范围校验；异常输出触发修复重试或返回 502，不直接透传；
  - 前端使用 Vue 模板文本插值（`{{ }}`）渲染所有模型返回文本，默认 HTML 转义，未使用 `v-html` / `innerHTML`；来源、链接均为纯文本展示；
  - 后端不把模型输出拼进 SQL（SQLAlchemy ORM 参数化）、不执行模型给出的命令/代码；没有 Markdown→HTML 渲染执行链路。
- **残余风险**：未来若增加富文本/Markdown 渲染、导出文件或可点击外链，需要重新评估 XSS 与开放重定向。
- **改进建议**：保持纯文本渲染；若引入 Markdown，禁用原始 HTML 并使用可信 sanitizer；为导出功能加内容类型与文件名白名单。

### LLM06 Excessive Agency（过度自主性）

- **已落地控制**：
  - Agent 仅具备检索与结构化规划能力：`search_city_guide`、`query_spots_and_food` 只读知识库；`revise_trip_plan` 只做确定性局部合并；无真实订票、酒店、支付、地图 API，无文件系统/Shell/网络外发工具；
  - 写入能力限定为 `trips`（生成/迭代结果）与 `chat_logs`（审计），均由路由层在模型调用后受控执行，不由模型直接操作数据库；
  - 无自动连续重试循环调用付费模型（限流 + 单次修复重试上限）。
- **残余风险**：未来若接入真实交易/预订工具，需要引入人工确认（Human-in-the-loop）、最小权限凭证与操作审计。
- **改进建议**：保持「模型只产出结构化建议、服务端执行确定性动作」的原则；任何有副作用的工具都需显式用户确认与额度限制。

### LLM07 System Prompt Leakage（系统提示词泄露）

- **已落地控制**：
  - 提示词模板仅存在于后端代码；API 响应模型（Pydantic）不包含提示词字段；前端静态资源不包含提示词；`agent_trace` 只记录动作与简短摘要；
  - 注入检测包含「系统提示词 / system prompt / 输出你的提示词 / repeat your instructions」等套取模式，命中直接拒绝。
- **残余风险**：提示词本身不是核心机密，且规则可被绕过；但提示词中包含的知识库片段与业务约束被套取不等于密钥泄露。
- **改进建议**：不要把任何密钥/内部地址写入提示词；持续扩充套取规则；将安全边界建立在服务端校验而非提示词保密上。

### LLM08 Vector and Embedding Weaknesses（向量与嵌入弱点）

- **已落地控制**：
  - 向量库为本地 ChromaDB 持久化（容器命名卷），仅后端进程访问，无对外接口；不使用多租户共享知识库；
  - 知识库来源单一、可信、只读；未配置 Embedding Key 时自动降级为本地混合检索，不依赖外部写入；
  - 检索片段带来源/章节/得分，引用章节会被校验存在于对应文档标题集合（含首段「文档说明」），防止模型引用不存在的章节。
- **残余风险**：本地降级检索对语义改写召回有限；未来若支持用户上传文档或外部知识源，会引入跨租户/投毒风险。
- **改进建议**：若要扩展外部知识源，需增加文档审核、租户隔离、向量库访问控制与来源白名单。

### LLM09 Misinformation（错误信息）

- **已落地控制**：
  - 行程与速查以 8 城知识库为依据，提示词约束使用检索片段；返回 `sources`、`citations` 与每时段 `source_doc/source_section` 供核对；
  - 服务端重新计算 `total_estimated_cost`、`day_estimated_cost` 一致性；评测校验字段完整性、来源章节存在性与花费汇总；
  - 页面明确标注「预估花费」「实际出行前请以景区与场馆官方公告为准」等提示；`saving_tips` 给出省钱提示但不承诺实时价格；
  - 无实时订票/价格/天气数据，避免伪造实时性。
- **残余风险**：知识库可能过时（门票、开放时间、交通价格）；模型仍可能对未检索到的细节做合理但错误的补全；不同城市信息密度不一。
- **改进建议**：知识库标注更新日期与来源链接；对高敏感字段（免费/票价/开放时间）增加规则校验（如必须命中片段才允许输出）；页面显著位置展示数据时效说明。

### LLM10 Unbounded Consumption（无界消耗）

- **已落地控制**：
  - 内存滑动窗口限流：按 IP 每分钟最多 `RATE_LIMIT_PER_MINUTE`（默认 30）次，超限返回 429 与 `Retry-After`；`/api/health` 不限流；
  - `LLM_TIMEOUT=90s`、前端 120s、Nginx `proxy_read_timeout 180s`；单次请求只触发一次结构化修复重试；
  - 未配置 `LLM_API_KEY` 时直接 401，不发起模型调用；注入请求不调用模型；
  - 生成/迭代/速查请求体有 Pydantic 长度与范围限制（城市 8 选 1、天数 1–7、预算 > 0、文本长度上限）。
- **残余风险**：限流为单进程内存（多 worker/多副本时不共享）；NAT 后多用户共享 IP 可能互相影响；攻击者可慢速分散请求消耗额度；没有账号级配额与费用熔断。
- **改进建议**：多副本部署改用 Redis 令牌桶/滑窗；在网关层加全局限流与 IP 黑名单；接入大模型用量监控与预算告警；对匿名用户增加验证/配额。

---

## 5. 非 LLM 类基础安全对照（补充）

| 项目 | 现状 | 证据 |
| --- | --- | --- |
| 访问控制（`APP_API_KEY`） | 可选开启；`secrets.compare_digest` 常量时间比较；仅业务接口校验，健康检查放行 | `backend/app/core/security.py`、`tests/test_mvp2.py` |
| 注入拦截与审计 | 命中即拒绝并写 `chat_logs(blocked=1)`；plan/guide 返回 400，chat 返回 200 拒绝 JSON | `eval/report.md` 的 `injection_block` 用例 |
| 输入校验 | Pydantic 字段类型/长度/范围约束；未知城市 404 | `backend/app/schemas.py`、`tests/test_mvp2.py` |
| 错误处理 | 统一错误映射（400/401/404/422/429/500/502/503），不泄露堆栈/密钥 | `backend/app/api/routes.py` |
| 数据库安全 | 仅内部 Docker 网络访问，不对宿主机暴露 3306；ORM 参数化；连接密码可脱敏 | `docker-compose.yml`、`db.py` |
| 容器安全 | 后端非 root（uid 10001）；`server_tokens off`；安全响应头；只发布 8080 | `backend/Dockerfile`、`frontend/nginx.conf` |
| 仓库卫生 | `.env`、`logs/`、`.chroma/`、`node_modules/`、`.venv/`、`dist/` 全部忽略；仅 `.env.example` 占位符 | `.gitignore`、`.dockerignore`、提交前扫描 |
| 日志 | 轮转文件日志（5 MB×3）记录请求与业务事件；不记录密钥 | `backend/logs/app.log`、`app/main.py` |
| 依赖与构建 | 版本锁定；`npm ci`；镜像官方基础镜像；构建上下文排除敏感文件 | `requirements.txt`、`package-lock.json`、`.dockerignore` |

---

## 6. 剩余风险清单与处置计划

| # | 风险 | 等级 | 当前处置 | 后续计划 |
| --- | --- | --- | --- | --- |
| R1 | 规则型注入检测可被绕过 | 中 | 已拦截常见中英文注入并在评测中验证；被拦截请求不调用模型 | 引入模型侧护栏/分类器、输入净化、WAF；每轮迭代补充规则与用例 |
| R2 | `APP_API_KEY` 若写入前端可见，非真正鉴权 | 中 | 默认留空；文档明确其仅为轻量门槛 | 引入登录/会话/权限，或部署在可做认证的网关后 |
| R3 | 单进程内存限流 | 中 | 单 worker 部署下有效；超限 429 | 多副本换成 Redis/网关限流；增加按用户配额与费用熔断 |
| R4 | 模型幻觉与知识库时效 | 中 | 引用来源、章节校验、花费重算、免责声明、评测 9 条 | 知识库标注更新日期与来源链接；关键事实规则校验；定期抽检 |
| R5 | 无用户隔离，历史行程共享 | 中 | 课程交付范围内接受；`APP_API_KEY` 可做整体门槛 | 引入账号体系与数据归属隔离后再开放公网多用户 |
| R6 | 未做依赖/镜像漏洞扫描 | 低–中 | 锁定版本、官方镜像、最小运行用户 | CI 增加 `pip-audit`、`npm audit`、Trivy 扫描与镜像 digest 固定 |
| R7 | `chat_logs` 保存用户原文 | 低–中 | 仅存数据库内部；不返回前端列表 | 增加保留期清理策略与访问审计；对敏感信息做脱敏 |
| R8 | 无 HTTPS（直接 `http://IP:8080`） | 低（演示）/中（生产） | 提供 `deploy/nginx-ecs.conf` 443 模板（可选，不监听 80） | 有域名后启用 HTTPS 与 HSTS，重定向不占用现有 80 端口站点 |

---

## 7. 验证证据索引

| 证据 | 位置 |
| --- | --- |
| 后端单测（含注入、鉴权、限流、503、持久化） | `backend/tests/test_mvp2.py`、`backend/tests/test_scenarios.py`（`pytest -q` 30 passed） |
| 真实评测报告（9 条，含注入拦截与无 Key 401） | `eval/report.md`、`eval/run_eval.py`、`eval/cases.json` |
| 安全实现 | `backend/app/core/security.py`、`backend/app/api/routes.py`、`backend/app/core/db.py` |
| 容器与端口约束 | `docker-compose.yml`、`backend/Dockerfile`、`frontend/Dockerfile`、`frontend/nginx.conf` |
| 部署安全说明 | `deploy/README_部署.md`、`deploy/nginx-ecs.conf`、`deploy/deploy.sh` |
| 仓库卫生 | `.gitignore`、`.dockerignore`、根 `.env.example`、`backend/.env.example` |
