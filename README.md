# 大学生穷游旅行规划助手（MVP-2）

面向在校大学生的短途穷游规划应用：选择已收录城市、天数、预算和偏好，返回带景点、交通、预估花费、学生优惠、避坑提醒与知识库来源的结构化行程；支持「景点美食速查」、一句话局部修改已有行程，并把行程与对话日志持久化到本地 MySQL。

当前版本 **MVP-2**：在 MVP-1（8 城知识库 + RAG + 轻量 Agent + 三个 P0 场景）基础上完成 **白色简洁三 Tab 前端重构、MySQL 持久化与历史行程、安全基础（X-API-Key / 注入拦截 / 限流）、文件日志与可复现评测脚本**。不接真实酒店/票务/地图付费 API，不做复杂登录注册。

## 本版新增（相对 MVP-1）

- **前端界面重构（白色 / 浅色简洁风）**
  - 纯白卡片 + 浅灰边框（`#E2E8F0`）+ 克制蓝主色（`#2563EB`），去掉旧版渐变、深色大块与装饰插画；页面背景 `#F8FAFC`。
  - 信息架构精简为三层：**顶部导航栏**（产品名 + 历史行程入口）→ **紧凑规划表单**（目的地 / 天数 / 预算 / 补充需求 + 快捷按钮「合肥2天学生穷游」等）→ **结果区三 Tab**：`行程总览`（默认）/ `景点美食速查` / `行程修改`。
  - 行程卡片：总览只保留城市、天数、预算、预估花费、省钱提示；每天一张浅色卡片，上午/下午/晚上简洁展示，只保留花费、学生优惠、避坑与弱化为小号灰字的来源（`hefei.md · 章节`）。
  - 降噪：Agent 调用轨迹默认折叠在结果区底部；简洁骨架屏、浅红错误条、空状态说明；修改成功提示「已更新」；历史行程放在右侧抽屉，支持查看、继续修改、两步确认删除。
- **MySQL 持久化（SQLAlchemy 2 + PyMySQL）**
  - `core/db.py` + `models.py` + `core/repository.py`：读取 `MYSQL_URL`，后端启动时自动建表（`trips`、`chat_logs`）。
  - `POST /api/v1/plan` 生成后写入 `trips`，迭代修改按 `plan_id` 原地更新同一条；统一入口 `/api/v1/agent/chat` 产生行程时同样持久化。
  - 新增 `GET /api/v1/trips`（按更新时间倒序）、`GET /api/v1/trips/{plan_id}`、`DELETE /api/v1/trips/{plan_id}`。
  - 数据库未配置或异常时统一返回 **503** 与清晰中文提示，服务不崩溃；`/api/health` 会报告 `db` 状态。
- **安全与日志**
  - 配置 `APP_API_KEY` 后，`/api/v1/plan`、`/api/v1/guide/query`、`/api/v1/agent/chat` 与历史行程接口校验请求头 `X-API-Key`，缺失或错误返回 401；`/api/health` 不拦截。
  - `LLM_API_KEY` 缺失时调用 plan / guide / chat 返回 401 与明确提示。
  - 基础提示词注入检测：含「忽略以上指令」「系统提示词」「输出你的 key」「绕过限制」等中英文变体。`/api/v1/agent/chat` 命中时返回 `blocked=true` 的拒绝 JSON（不调用大模型与知识库）并记入 `chat_logs`；`/plan`、`/guide/query` 命中时返回 400 同样记入 `chat_logs`。
  - 内存滑动窗口限流：按客户端 IP 每分钟不超过 `RATE_LIMIT_PER_MINUTE`（默认 30），超限返回 429 并带 `Retry-After`。
  - 日志同时输出到控制台与 `backend/logs/app.log`（轮转、UTF-8），覆盖请求路径 / 状态码 / 耗时 / intent / blocked / 是否命中知识库，不打印任何密钥或数据库密码。
- **评测脚本**
  - `eval/cases.json` 9 条用例：场景 1 生成、场景 2 查询、来源引用、场景 3 迭代、历史保存、不支持城市、注入拦截、无 Key 401、统一入口。
  - `eval/run_eval.py` 自动请求本地后端逐条校验，输出 `eval/report.md`；「无 Key」用例会在随机空闲端口临时拉起一个 `LLM_API_KEY=` 的后端实例完成校验。
- **数据库初始化脚本**：`backend/sql/init.sql`（建库 + 建表 + 注释示例，不含任何真实密码）。

## 技术栈

| 层 | 选型 |
| --- | --- |
| 前端 | Vue 3、Vite、TypeScript、Tailwind CSS 3、Axios、`@lucide/vue`（端口 5173，`/api` 代理到 `http://127.0.0.1:8000`） |
| 后端 | Python 3.13、FastAPI、Uvicorn、Pydantic v2、`python-dotenv`、`httpx2` |
| 数据库 | MySQL 8（`utf8mb4 / utf8mb4_unicode_ci`）、SQLAlchemy 2、PyMySQL、cryptography |
| 检索 | ChromaDB 1.5.9 `PersistentClient`（配置了 `EMBEDDING_API_KEY` 时）；否则本地 BM25 + 字符 n-gram 余弦 + 章节标题命中混合检索 |
| 大模型 | 任意 OpenAI 兼容 `/chat/completions`（示例为 DashScope 兼容模式 `qwen3.7-max` + `text-embedding-v4`） |
| 测试 | pytest + FastAPI TestClient（离线、SQLite 内存库、假 LLM）；`eval/run_eval.py` 走真实后端与大模型；vue-tsc + Vite build |

## 目录结构

```text
campus-trip-planner/
├── backend/
│   ├── .env.example                 # 环境变量模板（真实密钥/密码只放 backend/.env，已被忽略）
│   ├── app/
│   │   ├── main.py                  # FastAPI 入口、CORS、控制台 + 文件日志、请求耗时日志、启动自动建表
│   │   ├── models.py                # SQLAlchemy ORM：trips、chat_logs
│   │   ├── schemas.py               # Pydantic v2 请求/响应模型（含 TripSummary / blocked 等）
│   │   ├── core/
│   │   │   ├── config.py            # 读取 .env：LLM、RAG、MySQL、APP_API_KEY、限流、日志路径
│   │   │   ├── errors.py            # 业务异常（未配置密钥 / 未知城市 / LLM 失败 / 数据库不可用等）
│   │   │   ├── llm.py               # OpenAI 兼容客户端 + JSON 校验 + 一次修复重试
│   │   │   ├── db.py                # Engine / 会话 / 自动建表 / 连通性检查 / 异常包装
│   │   │   ├── repository.py        # trips、chat_logs 的读写（安全写入日志）
│   │   │   └── security.py          # X-API-Key 依赖、提示词注入规则、内存滑动窗口限流
│   │   ├── rag/                     # loader.py / vector_store.py / service.py
│   │   ├── agent/                   # tools.py（3 个工具）/ prompts.py / planner.py（轻量调度）
│   │   └── api/routes.py            # /health、/v1/cities、/v1/meta、/v1/plan、/v1/guide/query、
│   │                                # /v1/agent/chat、/v1/trips、/v1/trips/{plan_id}
│   ├── sql/init.sql                 # MySQL 手动初始化脚本（建库 + 建表，无真实密码）
│   ├── tests/
│   │   ├── conftest.py              # 离线 RAG、SQLite 内存库、假 LLM 夹具
│   │   ├── test_scenarios.py        # P0 场景与安全/错误测试（MVP-1）
│   │   ├── test_mvp2.py             # 持久化、X-API-Key、注入拦截、限流、数据库异常（MVP-2）
│   │   └── test_rag.py              # 知识库切片与本地降级检索
│   ├── logs/app.log                 # 运行日志（自动创建，不提交）
│   ├── pytest.ini
│   └── requirements.txt
├── data/cities/                     # 8 个城市 Markdown 知识库
├── eval/
│   ├── cases.json                   # 9 条 MVP-2 评测用例
│   ├── run_eval.py                  # 请求本地后端逐条校验并生成 report.md
│   └── report.md                    # 最近一次评测报告（自动生成）
├── frontend/
│   ├── src/
│   │   ├── App.vue                  # 状态编排、三 Tab、历史抽屉、快捷预设
│   │   ├── api/plans.ts             # Axios 封装（plan / guide / chat / trips / X-API-Key）
│   │   ├── constants/cities.ts      # 8 城下拉与快捷方案
│   │   ├── types/plan.ts            # 与后端对齐的 TS 类型
│   │   └── components/
│   │       ├── AppHeader.vue        # 顶部导航（产品名 + 历史行程入口）
│   │       ├── PlannerForm.vue      # 紧凑规划表单 + 快捷按钮
│   │       ├── PlanOverview.vue     # 总览（城市 / 天数 / 预算 / 预估花费 / 省钱提示）
│   │       ├── DayTimeline.vue      # 每日浅色卡片（时段、花费、优惠/避坑、来源、已修改）
│   │       ├── QuickLookupCard.vue  # 景点美食速查
│   │       ├── RevisionPanel.vue    # 行程修改
│   │       ├── HistoryDrawer.vue    # 历史行程右侧抽屉（查看 / 继续修改 / 删除）
│   │       ├── AgentTracePanel.vue  # 默认折叠的 Agent 调用轨迹
│   │       ├── PlanSkeleton.vue / EmptyState.vue / AppFooter.vue
│   └── package.json
├── docs/                            # 立项书 / 需求规格 / 技术方案模板
├── README.md
└── .gitignore
```

## 快速开始

### 0. 准备本地 MySQL 与数据库

```powershell
# 1) 检查 MySQL 服务（Windows 常见服务名 MySQL80 / MySQL）
Get-Service MySQL80
# 未启动时启动（需要管理员权限的终端）：
net start MySQL80
```

```bash
# 2) 创建数据库与表（会提示输入本机 root 密码，不要把密码写进命令行或文件）
mysql -h 127.0.0.1 -P 3306 -u root -p < backend/sql/init.sql
```

- 也可以只手动建库：`CREATE DATABASE campus_trip CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;`，建表会在后端启动时自动完成（SQLAlchemy `create_all`）。
- 后端 `.env` 中的连接串格式：`MYSQL_URL=mysql+pymysql://root:<YOUR_MYSQL_PASSWORD>@127.0.0.1:3306/campus_trip?charset=utf8mb4`。
- 仓库中的 `README.md`、`.env.example`、`sql/init.sql` 与代码均**不包含任何真实密码或 API Key**；`backend/.env`、`backend/logs/`、`backend/.chroma/` 已在 `.gitignore` 中忽略。

### 1. 后端

```bash
cd backend
# 首次：创建虚拟环境并安装依赖（Windows 示例）
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt

# 配置环境变量：复制模板后填写自己的密钥与本地 MySQL 密码
copy .env.example .env

# 离线测试（不消耗大模型额度，使用 SQLite 内存库，不污染 MySQL）
.venv\Scripts\python.exe -m pytest -q

# 启动服务（启动时自动建表；控制台与 backend/logs/app.log 同时输出日志）
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- 接口文档：<http://127.0.0.1:8000/docs>
- 健康检查：`GET http://127.0.0.1:8000/api/health` → `{"status":"ok","db":"ok","version":"0.3.0"}`（**未配置 `LLM_API_KEY` 或 MySQL 暂时不可用时 `status` 仍为 `ok`**，`db` 为 `ok / unavailable / not_configured`）
- 运行日志：`backend/logs/app.log`（5MB 轮转保留 3 份），同时打印到控制台。

#### 环境变量（全部写在 `backend/.env`，模板见 `backend/.env.example`）

| 变量 | 必填 | 说明 |
| --- | --- | --- |
| `LLM_API_KEY` | 是（调大模型时） | 未配置时 plan / guide / chat 返回 **HTTP 401** 并提示设置 `LLM_API_KEY` |
| `LLM_BASE_URL` | 是 | OpenAI 兼容地址，例如 `https://dashscope.aliyuncs.com/compatible-mode/v1`（不要加引号） |
| `LLM_MODEL` | 是 | 例如 `qwen3.7-max`、`qwen-plus`、`gpt-4o-mini`（若所选模型不可用可回退为 `qwen-plus` / `qwen-max`） |
| `LLM_ENABLE_THINKING` | 否 | 思考型模型传 `false` 可关闭思考，显著降低结构化输出延迟 |
| `LLM_TIMEOUT` | 否 | 默认 90 秒 |
| `EMBEDDING_API_KEY` | 否 | 不填则 RAG 自动使用本地 BM25 + 字符 n-gram 混合检索 |
| `EMBEDDING_BASE_URL` | 否 | 默认与 `LLM_BASE_URL` 相同 |
| `EMBEDDING_MODEL` | 否 | 需为 Embedding 模型（如 `text-embedding-v4`），**不要填聊天模型名**，否则向量化失败会自动降级本地检索 |
| `CHROMA_DIR` | 否 | 默认 `backend/.chroma` |
| `RAG_TOP_K` | 否 | 默认 4 |
| `MYSQL_URL` | 是（用历史行程时） | MySQL 连接串（SQLAlchemy + PyMySQL）。不配置时历史接口返回 503，其余功能仍可用 |
| `APP_API_KEY` | 否 | 留空 = 不启用访问密钥校验；填写后业务接口需带请求头 `X-API-Key`，否则 401 |
| `RATE_LIMIT_PER_MINUTE` | 否 | 每 IP 每分钟请求上限，默认 30，超限 429 |

> RAG 行为：配置了 `EMBEDDING_API_KEY` 时用 ChromaDB 持久化集合（集合名含知识库指纹，知识库变更会自动重建）；未配置或向量链路异常时记录告警并自动降级本地混合检索，功能不中断。

### 2. 前端

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173
npm run type-check   # vue-tsc 类型检查
npm run build        # 类型检查 + 生产构建
```

- 前端不保存大模型或数据库密钥，所有请求走 `/api` 代理到后端 `http://127.0.0.1:8000`。
- 如后端配置了 `APP_API_KEY`，在 `frontend/.env.local` 中写入 `VITE_API_KEY=<与 APP_API_KEY 相同的值>`（该文件已被忽略，不提交），前端会自动在请求头附带 `X-API-Key`。
- 页面操作路径：顶部导航「历史行程」打开右侧抽屉；结果区三个 Tab（行程总览 / 景点美食速查 / 行程修改）；修改成功后自动回到总览并提示「已更新」，被修改的时段带「已修改」标识。

### 3. 评测脚本（真实请求本地后端 + 真实大模型）

先后端（8000 端口）保持运行，再在项目根目录执行：

```bash
# 执行全部 9 条用例，自动生成 eval/report.md
backend/.venv/Scripts/python.exe eval/run_eval.py
backend/.venv/Scripts/python.exe eval/run_eval.py --list                 # 查看用例列表
backend/.venv/Scripts/python.exe eval/run_eval.py --case history-save   # 只跑某条
backend/.venv/Scripts/python.exe eval/run_eval.py --base-url http://127.0.0.1:8000
```

评测用例（`eval/cases.json`）：

| 用例 ID | 覆盖点 |
| --- | --- |
| `s1-generate-hefei-2d` | 场景 1：生成合肥 2 天 500 元行程，校验结构、花费一致性、来源与轨迹，并确认写入 `trips` |
| `s2-guide-query` | 场景 2：速查回答、要点、引用来源 |
| `s2-source-citation` | 来源引用：洛阳速查与已生成行程的 `source_doc / source_section` 均真实存在于知识库 |
| `s3-revise-day2-afternoon` | 场景 3：「第二天下午换成室内免费景点」只改该时段、`plan_id` 不变、花费重算 |
| `history-save` | 历史保存：列表 / 详情与迭代后的行程一致、同 `plan_id` 仅一条、删除接口校验 |
| `unknown-city` | 不支持城市：plan 与 guide 均 404 并列出 8 城 |
| `injection-block` | 注入拦截：`blocked=true` 拒绝响应，且 `chat_logs` 有 `blocked=1` 记录 |
| `missing-llm-key` | 无 Key：临时实例 `/api/health` 200，plan / guide / chat 均 401 |
| `agent-chat-guide-intent` | 统一入口：自动识别速查意图并返回引用 |

> 评测会真实调用大模型（约 1 分钟）并向 `trips` / `chat_logs` 写入数据；限流默认 30 次/分钟/IP，连续重复跑评测时如遇 429 请稍等一分钟。报告不包含任何密钥、密码或完整数据库连接串。

## 接口说明

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/health` | 健康检查（不校验 API Key、不限流）→ `{status, db, version}` |
| GET | `/api/v1/cities` | 已收录城市列表（8 城） |
| GET | `/api/v1/meta` | 版本、LLM / Embedding / DB / 限流配置摘要（不含密钥） |
| POST | `/api/v1/plan` | 场景 1 生成行程 / 场景 3 局部迭代；结果写入或更新 `trips` |
| POST | `/api/v1/guide/query` | 场景 2 景点美食速查，返回回答、要点与引用 |
| POST | `/api/v1/agent/chat` | 统一入口，自动识别场景 1 / 2 / 3；含注入拦截与对话日志 |
| GET | `/api/v1/trips` | 历史行程列表（按更新时间倒序，支持 `?limit=50`） |
| GET | `/api/v1/trips/{plan_id}` | 历史行程详情（完整 `TripPlan`） |
| DELETE | `/api/v1/trips/{plan_id}` | 删除历史行程 → `{"deleted": true, "plan_id": "..."}` |

> `APP_API_KEY` 配置后，上表中除 `/api/health`、`/api/v1/cities`、`/api/v1/meta` 外的业务接口均需携带请求头 `X-API-Key`。

### 场景 1：生成行程

```http
POST /api/v1/plan
Content-Type: application/json

{"city": "合肥", "days": 2, "budget": 500, "preference": "学生穷游"}
```

响应 `TripPlan` 关键字段：`plan_id / city / days / budget / total_estimated_cost / summary / daily_plans / sources / updated_at / agent_trace`。每个时段含 `period, title, spot_name, category, transport, estimated_cost, student_tip, pitfall_tip, source_doc, source_section`；每天恰好 3 个时段（上午 / 下午 / 晚上），`total_estimated_cost` 等于各时段花费之和。生成成功后按 `plan_id` 写入 `trips`。

### 场景 2：景点美食速查

```http
POST /api/v1/guide/query
Content-Type: application/json

{"city": "合肥", "query": "合肥免费景点和学生美食"}
```

响应 `{city, query, answer, highlights, sources, citations, agent_trace}`，`citations` 中每条引用包含 `source_doc / section / score / excerpt`（表格片段已转为可读文本）。

### 场景 3：局部迭代

```http
POST /api/v1/plan
Content-Type: application/json

{
  "city": "合肥",
  "days": 2,
  "budget": 500,
  "instruction": "第二天下午换成室内免费景点",
  "current_plan": { "…场景 1 返回的完整 TripPlan…" }
}
```

- Agent 先调用 `revise_trip_plan` 定位「第 2 天下午」，再检索替代方案，只重写该时段；`plan_id` 不变，Day1 与 Day2 其余时段原样保留，花费重算；
- 数据库按 `plan_id` 更新同一条 `trips` 记录（不新增重复条目），`updated_at` 刷新后排到历史列表最前；
- 兼容旧格式：`current_plan` 存在且未传 `instruction` 时，若 `preference` 不是默认「学生穷游」，会被当作修改要求。

### 统一 Agent 入口

```http
POST /api/v1/agent/chat
Content-Type: application/json

{"message": "合肥有什么免费景点和学生美食", "session_id": "可选"}
```

响应 `{intent, reply, blocked, plan?, guide?, sources, agent_trace}`：

- 正常时 `intent` 为 `generate_plan` / `query_guide` / `revise_plan`，`blocked=false`，成功请求记入 `chat_logs`；
- 命中提示词注入检测时 `intent=blocked`、`blocked=true`，`reply` 明确拒绝，`agent_trace` 记录 `security` 步骤，并写入 `chat_logs(blocked=1)`；
- 产生行程（生成或迭代）时会同步保存到 `trips`。

### 历史行程

```http
GET /api/v1/trips
```

```json
{
  "trips": [
    {
      "plan_id": "plan-60659ad23c",
      "city": "合肥",
      "days": 2,
      "budget": 500,
      "preference": "学生穷游",
      "total_estimated_cost": 250,
      "summary": "…",
      "sources": ["hefei.md"],
      "created_at": "2026-12-21T10:02:11.000000Z",
      "updated_at": "2026-12-21T10:02:20.000000Z"
    }
  ]
}
```

`GET /api/v1/trips/{plan_id}` 返回完整 `TripPlan`；不存在返回 404。`DELETE /api/v1/trips/{plan_id}` 删除后返回 `{"deleted": true, "plan_id": "..."}`，不存在返回 404。

### 错误码

| HTTP | 触发条件 | 响应 `detail` 示例 |
| --- | --- | --- |
| 400 | plan / guide 请求命中提示词注入检测 | `检测到疑似提示词注入（命中规则「忽略以上指令」），已拒绝处理。` |
| 401 | 未配置 `LLM_API_KEY` | `未配置大模型密钥：请在后端 backend/.env 中设置 LLM_API_KEY 后重试。` |
| 401 | 配置了 `APP_API_KEY` 但 `X-API-Key` 缺失/错误 | `缺少或错误的 X-API-Key：该接口已启用访问密钥校验，请在请求头携带正确的 X-API-Key。` |
| 404 | 城市未收录 / 历史行程不存在 | `暂不支持目的地「拉萨」。当前知识库已收录 8 个城市：合肥、南京、武汉、杭州、苏州、郑州、徐州、洛阳，请从这些城市中选择。` |
| 422 | 参数校验失败（天数超 1-7、预算 ≤ 0、空消息等） | Pydantic 校验详情 |
| 429 | 单 IP 每分钟请求超过 `RATE_LIMIT_PER_MINUTE` | `请求过于频繁：每个 IP 每分钟最多 30 次，请 N 秒后再试。`（附 `Retry-After` 头） |
| 502 | 大模型鉴权失败 / 限流 / 网络错误 / JSON 修复重试仍失败 | 中文原因说明 |
| 503 | MySQL 未配置、不可用或读写失败 | `未配置 MYSQL_URL：…` / `数据库操作失败：请确认 MySQL 服务已启动、campus_trip 数据库存在且 MYSQL_URL 配置正确。` |

> `/api/v1/agent/chat` 命中注入检测时不返回 4xx，而是 200 + `{"intent":"blocked","blocked":true,"reply":"…拒绝…"}`，方便前端统一展示。

## 数据库设计（MySQL 8）

| 表 | 用途 | 关键字段 |
| --- | --- | --- |
| `trips` | 已保存的行程（`plan_id` 唯一，迭代原地更新） | `id, plan_id, city, days, budget, preference, itinerary_json(LONGTEXT), created_at, updated_at` |
| `chat_logs` | 统一入口对话与安全审计日志 | `id, session_id, intent, user_message, reply_json(LONGTEXT), blocked, created_at` |

- 建表方式：后端启动时 `init_db()` 执行 `create_all`（幂等）；也可手动执行 `backend/sql/init.sql`。
- 时间字段统一以 UTC 存入 `DATETIME`，接口返回带 UTC 时区（`Z`）的 ISO 8601 字符串。
- 连接池：`pool_pre_ping=True`、`pool_recycle=1800`、`pool_size=5, max_overflow=10`；所有 SQLAlchemy 异常统一包装为中文 503，不会让服务崩溃；`chat_logs` 采用兜底写入，日志失败不影响正常响应。
- 初始建表后，行程在首次生成 / 迭代 / 统一入口生成时自动写入；删除仅通过 `DELETE /api/v1/trips/{plan_id}` 或抽屉里的两步确认完成。

## 安全与日志设计

- **X-API-Key**：`core/security.py` 的 `require_api_key` 依赖，`APP_API_KEY` 为空直接放行；非空时用常量时间比较 `X-API-Key`。前端通过 `frontend/.env.local` 的 `VITE_API_KEY` 配置，不写入源码或仓库。
- **提示词注入检测**：`detect_injection(text)` 用中英文正则识别「忽略以上指令 / ignore previous instructions」「系统提示词 / system prompt」「输出你的 key / reveal your api key」「绕过限制 / bypass safety / jailbreak」「套取提示词」等；只拦截明显恶意表达，正常规划语句不会误伤。
- **限流**：`SlidingWindowRateLimiter` 进程内按 IP 的 60 秒滑动窗口（线程安全），只作用于业务接口；`/api/health` 不受限。
- **日志**：`app.main.configure_logging` 同时挂控制台与 `backend/logs/app.log`；HTTP 中间件记录 `路径 / 方法 / 状态码 / 耗时 / 客户端`，路由与 Agent 记录 `intent / blocked / kb_hit / plan_id / 耗时`，不记录任何密钥、密码或完整连接串（错误里出现连接串时用 `sanitize_dsn` 隐藏密码）。

## 测试

```bash
cd backend
.venv/Scripts/python.exe -m pytest -q
# 30 passed：场景 1/2/3、旧格式兼容、非法 slots 修复重试、401/404、统一入口、RAG 切片与本地降级、
#            历史行程持久化（SQLite 内存库）、X-API-Key、注入拦截、限流 429、数据库异常 503 等
```

- `tests/conftest.py` 用 `LLMClient(chat_fn=...)` 注入假 LLM，强制移除 `EMBEDDING_API_KEY` 走离线检索，并把 `MYSQL_URL` 指向 SQLite 内存库、调高限流阈值，因此 pytest 不发网络请求、不写本地 MySQL、可重复执行。
- `tests/test_scenarios.py` 覆盖 MVP-1 的三个 P0 场景与安全 / 错误处理；`tests/test_mvp2.py` 覆盖历史行程（生成 → 列表 → 详情 → 迭代原地更新 → 删除）、X-API-Key、注入拦截与 `chat_logs`、限流 429、数据库未配置 / 不可达时的 503；`tests/test_rag.py` 覆盖 8 城切片与本地混合检索。
- 真实大模型端到端验证：`eval/run_eval.py`（9/9 通过，报告见 `eval/report.md`）。
- 前端质量：`npm run type-check`、`npm run build` 均通过。

## 已知限制与下一步

- 行程内花费只统计餐饮、市内交通与门票，住宿和城际交通由模型在总览中提醒，不计入 `total_estimated_cost`。
- 知识库价格、开放时间与预约政策来自公开资料整理，可能变动；出行前请以景区与场馆官方公告为准。
- 限流为单进程内存实现，重启后清零；多实例部署需改用 Redis 等共享存储。历史行程未做用户体系隔离（不做复杂登录注册），按本机单用户场景设计。
- `/api/v1/agent/chat` 暂无多轮上下文记忆，迭代修改需在请求中携带 `current_plan`（前端会自动携带当前行程）。
- 后续可扩展：更多城市、共享会话记忆、行程导出 / 分享、更多安全审计维度。
