# 大学生穷游旅行规划助手（MVP-1）

面向在校大学生的短途穷游规划应用：选择已收录城市、天数、预算和偏好，返回带景点、交通、预估花费、学生优惠、避坑提示和知识库来源的结构化行程；支持「景点美食速查」和一句话局部迭代已有行程。

当前版本 **MVP-1**：在 MVP-0 的基础上完成 **8 城静态知识库 + RAG 检索 + 轻量 Agent 调度 + 三个 P0 场景接口**。不接真实酒店/票务/地图付费 API，不引入 MySQL、Docker 或登录支付。

## 本版新增（相对 MVP-0）

- **8 城知识库**：`data/cities/` 下 `hefei.md`、`nanjing.md`、`wuhan.md`、`hangzhou.md`、`suzhou.md`、`zhengzhou.md`、`xuzhou.md`、`luoyang.md`，每个城市统一包含六大章节：①城市概览与适合学生穷游的理由 ②平价景点与学生优惠（含票价、预约方式）③平价美食与人均参考 ④交通方式（地铁/公交/共享单车/步行，机场车站到市区）⑤避坑提示 ⑥2 天 / 3 天学生预算参考（含住宿、餐饮、交通、门票）。
- **后端 RAG**：`core/config.py`（读取 `.env`）、`core/llm.py`（OpenAI 兼容封装 + JSON 解析 + 一次修复重试）、`rag/loader.py`（按章节切 chunk，保留 `city / section / source_doc` 元数据）、`rag/vector_store.py`（ChromaDB 持久化向量检索；无 `EMBEDDING_API_KEY` 自动降级本地 BM25 + 字符 n-gram 混合检索）、`rag/service.py`（`search_city_guide(city, query, top_k=4)`）。
- **轻量 Agent**：`agent/tools.py` 注册 `search_city_guide`、`query_spots_and_food`、`revise_trip_plan` 三个工具；`agent/planner.py` 识别意图 → 拆解需求 → 调 RAG 工具 → 调 LLM 生成结构化结果，并记录 `agent_trace`。
- **三个 P0 场景接口**：
  1. `POST /api/v1/plan`：无 `current_plan` 时为场景 1（RAG + LLM 生成完整行程）；带 `current_plan` + `instruction` 时为场景 3（只替换目标时段，`plan_id` 不变，未修改的天/时段原样保留）。
  2. `POST /api/v1/guide/query`：场景 2 景点美食速查，返回 `answer + highlights + sources + citations`。
  3. `POST /api/v1/agent/chat`：统一入口，自动判断场景 1 / 2 / 3，返回 `intent + reply + plan? + guide? + sources + agent_trace`。
  4. 保留 `GET /api/health`；新增 `GET /api/v1/cities`、`GET /api/v1/meta`（不含密钥）。
- **前端升级**：城市下拉 8 城（默认合肥）、来源标签（如 `hefei.md · 平价景点与学生优惠`）、景点美食速查卡片、迭代「已修改」标识、可折叠「Agent 调用轨迹」面板；保留加载态 / 错误态 / 空状态。
- **测试与验收**：`backend/tests/test_scenarios.py`（场景 1/2/3、401、未知城市、Agent 入口等）、`backend/tests/test_rag.py`、`eval/cases.json`（8 条验收用例）与 `eval/run_cases.py` 执行脚本。

## 技术栈

| 层 | 选型 |
| --- | --- |
| 前端 | Vue 3、Vite、TypeScript、Tailwind CSS 3、Axios、`@lucide/vue`（开发端口 5173，`/api` 代理到 `http://127.0.0.1:8000`） |
| 后端 | Python 3.13、FastAPI、Uvicorn、Pydantic v2、`python-dotenv`、`httpx2` |
| 检索 | ChromaDB 1.5.9 `PersistentClient`（配置了 `EMBEDDING_API_KEY` 时）；否则本地 BM25 + 字符 2-gram 余弦 + 章节标题命中混合检索 |
| 大模型 | 任意 OpenAI 兼容 `/chat/completions`（示例为 DashScope 兼容模式 `qwen3.7-max` + `text-embedding-v4`） |
| 测试 | pytest + FastAPI TestClient（默认离线、可重复）；`eval/run_cases.py` 走真实大模型验收；vue-tsc + Vite build |

## 目录结构

```text
campus-trip-planner/
├── backend/
│   ├── .env.example                 # 环境变量模板（真实密钥放 backend/.env，不提交）
│   ├── app/
│   │   ├── main.py                  # FastAPI 入口、CORS、控制台日志
│   │   ├── schemas.py               # Pydantic v2 请求/响应模型与 LLM 草稿模型
│   │   ├── core/
│   │   │   ├── config.py            # 读取 .env、8 城配置与城市别名解析
│   │   │   ├── errors.py            # 业务异常（未配置密钥 / 未知城市 / LLM 失败等）
│   │   │   └── llm.py               # OpenAI 兼容客户端 + JSON 校验 + 一次修复重试
│   │   ├── rag/
│   │   │   ├── loader.py            # 读取 data/cities/*.md 并按章节切片
│   │   │   ├── vector_store.py      # ChromaDB / 本地混合检索（自动降级）
│   │   │   └── service.py           # search_city_guide 对外检索服务
│   │   ├── agent/
│   │   │   ├── tools.py             # 3 个注册工具
│   │   │   ├── prompts.py           # 生成 / 速查 / 修订提示词
│   │   │   └── planner.py           # 意图识别、调度、校验与合并
│   │   └── api/routes.py            # /health、/v1/cities、/v1/plan、/v1/guide/query、/v1/agent/chat
│   ├── tests/
│   │   ├── conftest.py              # 离线 RAG、假 LLM 夹具
│   │   ├── test_scenarios.py        # P0 场景与安全/错误测试
│   │   └── test_rag.py              # 知识库切片与本地降级检索测试
│   ├── pytest.ini
│   └── requirements.txt
├── data/cities/                     # 8 个城市 Markdown 知识库
├── eval/
│   ├── cases.json                   # 8 条验收用例
│   └── run_cases.py                 # 验收脚本（真实大模型）
├── frontend/
│   ├── src/
│   │   ├── App.vue                  # 状态编排（生成 / 迭代 / 速查）
│   │   ├── api/plans.ts             # Axios 封装（plan / guide / agent chat / cities）
│   │   ├── constants/cities.ts      # 8 城下拉选项
│   │   ├── types/plan.ts            # 与后端对齐的 TS 类型
│   │   └── components/
│   │       ├── PlannerForm.vue      # 规划表单（8 城下拉 + 预算快捷值）
│   │       ├── PlanOverview.vue     # 总览（预算进度、来源、更新时间）
│   │       ├── DayTimeline.vue      # 时段卡片（来源标签、已修改标识）
│   │       ├── RevisionPanel.vue    # 迭代输入
│   │       ├── QuickLookupCard.vue  # 景点美食速查（调用 /api/v1/guide/query）
│   │       └── AgentTracePanel.vue  # 可折叠 Agent 调用轨迹
│   └── package.json
├── docs/                            # 立项书 / 需求规格 / 技术方案模板
├── README.md
└── .gitignore
```

## 快速开始

### 1. 后端

```bash
cd backend
# 首次：创建虚拟环境并安装依赖（Windows 示例）
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt

# 配置环境变量：复制模板后填入自己的密钥
copy .env.example .env
# 编辑 .env：至少填写 LLM_API_KEY；可选 EMBEDDING_API_KEY（不填自动走本地混合检索）

# 运行测试（默认离线，使用假 LLM，不消耗额度）
.venv\Scripts\python.exe -m pytest -q

# 启动服务（控制台会打印 Agent 轨迹、检索模式、LLM 耗时等日志）
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- 接口文档：<http://127.0.0.1:8000/docs>
- 健康检查：`GET http://127.0.0.1:8000/api/health` → `{"status":"ok"}`（**未配置 `LLM_API_KEY` 时也正常**）
- 环境变量说明（全部写在 `backend/.env`，密钥只留在后端）：

| 变量 | 必填 | 说明 |
| --- | --- | --- |
| `LLM_API_KEY` | 是（调大模型时） | 未配置时 plan / guide / agent 接口返回 **HTTP 401**，提示设置 `LLM_API_KEY` |
| `LLM_BASE_URL` | 是 | OpenAI 兼容地址，例如 `https://dashscope.aliyuncs.com/compatible-mode/v1` |
| `LLM_MODEL` | 是 | 例如 `qwen3.7-max`、`gpt-4o-mini` |
| `LLM_ENABLE_THINKING` | 否 | 思考型模型传 `false` 可关闭思考，显著降低结构化输出延迟；不填则不传该参数 |
| `LLM_TIMEOUT` | 否 | 默认 90 秒 |
| `EMBEDDING_API_KEY` | 否 | 不填则 RAG 自动使用本地 BM25 + 字符 n-gram 混合检索 |
| `EMBEDDING_BASE_URL` | 否 | 默认与 `LLM_BASE_URL` 相同 |
| `EMBEDDING_MODEL` | 否 | 需为 Embedding 模型（如 `text-embedding-v4`），**不要填聊天模型名**，否则向量化失败会自动降级本地检索 |
| `CHROMA_DIR` | 否 | 默认 `backend/.chroma`（已被 `.gitignore` 忽略） |
| `RAG_TOP_K` | 否 | 默认 4 |

> RAG 行为：配置了 `EMBEDDING_API_KEY` 时用 ChromaDB 持久化集合（集合名含知识库指纹，知识库变更会自动重建）；未配置或向量链路异常时记录告警并自动降级本地混合检索，功能不中断。

### 2. 前端

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173
npm run type-check   # vue-tsc 类型检查
npm run build        # 类型检查 + 生产构建
```

前端不保存任何 API Key；所有请求走 `/api` 代理到后端 `http://127.0.0.1:8000`。

### 3. 验收脚本（真实大模型）

后端 `.env` 配好 `LLM_API_KEY` 后，在项目根目录执行：

```bash
cd backend
.venv/Scripts/python.exe ../eval/run_cases.py            # 执行全部 8 条用例
.venv/Scripts/python.exe ../eval/run_cases.py --list     # 查看用例列表
.venv/Scripts/python.exe ../eval/run_cases.py --case plan-hefei-2d
```

验收脚本在进程内启动 FastAPI 应用并真实调用大模型，逐条检查状态码、字段完整性、来源文档、迭代前后差异、401/404 错误提示等。

## 接口说明

| 方法 | 路径 | 场景 | 说明 |
| --- | --- | --- | --- |
| GET | `/api/health` | 系统 | 健康检查，无密钥也返回 200 |
| GET | `/api/v1/cities` | 系统 | 已收录城市列表（8 城） |
| GET | `/api/v1/meta` | 系统 | 版本、模型配置是否就绪（不含密钥） |
| POST | `/api/v1/plan` | 场景 1 / 3 | 生成行程；携带 `current_plan` + `instruction` 时局部迭代 |
| POST | `/api/v1/guide/query` | 场景 2 | 景点美食速查，返回回答、要点与引用来源 |
| POST | `/api/v1/agent/chat` | 统一入口 | 根据 `message` 自动识别场景 1 / 2 / 3 |

### 场景 1：生成行程

```http
POST /api/v1/plan
Content-Type: application/json

{"city": "合肥", "days": 2, "budget": 500, "preference": "学生穷游"}
```

响应 `TripPlan` 的关键字段：

```json
{
  "plan_id": "plan-5604de7707",
  "city": "合肥",
  "days": 2,
  "budget": 500,
  "total_estimated_cost": 318,
  "summary": "...",
  "sources": ["hefei.md"],
  "daily_plans": [
    {
      "day_index": 1,
      "date_label": "第 1 天",
      "theme": "...",
      "day_estimated_cost": 120,
      "periods": [
        {
          "period": "上午",
          "title": "...",
          "spot_name": "李鸿章故居",
          "category": "人文故居/学生半价",
          "transport": "地铁 1 号线大东门站步行约 8 分钟",
          "estimated_cost": 10,
          "student_tip": "...",
          "pitfall_tip": "...",
          "source_doc": "hefei.md",
          "source_section": "二、平价景点与学生优惠（含票价、预约方式）"
        }
      ]
    }
  ],
  "agent_trace": [
    {"step": 1, "action": "intent", "tool": null, "detail": "识别意图：生成行程（合肥 · 2 天 · 预算 500 元）", "input": {}, "snippets": []},
    {"step": 3, "action": "tool", "tool": "query_spots_and_food", "detail": "查询景点美食…", "input": {}, "snippets": [{"source_doc": "hefei.md", "section": "...", "score": 0.78, "excerpt": "..."}]}
  ]
}
```

校验约束：每天恰好 3 个时段（上午 / 下午 / 晚上），每个时段必须带 `source_doc` 与 `source_section`（来自真实知识库章节）；`total_estimated_cost` 为各时段 `estimated_cost` 之和。

### 场景 2：景点美食速查

```http
POST /api/v1/guide/query
Content-Type: application/json

{"city": "合肥", "query": "合肥免费景点和学生美食"}
```

响应：

```json
{
  "city": "合肥",
  "query": "合肥免费景点和学生美食",
  "answer": "合肥穷游超友好，天鹅湖、骆岗公园…",
  "highlights": ["天鹅湖、骆岗公园等核心景点免费开放", "官亭路小吃街人均 20-30 元…"],
  "sources": ["hefei.md"],
  "citations": [
    {"source_doc": "hefei.md", "section": "二、平价景点与学生优惠（含票价、预约方式）", "score": 0.62, "excerpt": "…"}
  ],
  "agent_trace": []
}
```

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

- Agent 先调用 `revise_trip_plan` 定位到「第 2 天下午」，再检索室内免费景点替代方案，只重写该时段；
- 响应中 `plan_id` 不变，Day1 三个时段与 Day2 上午 / 晚上原样保留，花费按新时段重算；
- `agent_trace` 的 `validate` 步骤会写明「已替换 1 个时段…未修改的天数与其余时段原样保留…方案编号保持不变」。
- 兼容旧格式：`current_plan` 存在且未传 `instruction` 时，若 `preference` 不是默认「学生穷游」，会被当作修改要求。

### 统一 Agent 入口

```http
POST /api/v1/agent/chat
Content-Type: application/json

{"message": "合肥有什么免费景点和学生美食"}
```

响应 `{intent, reply, plan?, guide?, sources, agent_trace}`，`intent` 为 `generate_plan` / `query_guide` / `revise_plan` 之一。携带 `current_plan` 时，消息中的「换成 / 改成 / 调整 / 第二天下午…」会进入 `revise_plan`；消息中没有任何已知城市时返回 200 并提示可选择的城市列表。

### 错误码

| HTTP | 触发条件 | 响应 `detail` |
| --- | --- | --- |
| 401 | 未配置 `LLM_API_KEY` | `未配置大模型密钥：请在后端 backend/.env 中设置 LLM_API_KEY 后重试。` |
| 404 | 城市未收录 | `暂不支持目的地「拉萨」。当前知识库已收录 8 个城市：合肥、南京、武汉、杭州、苏州、郑州、徐州、洛阳，请从这些城市中选择。` |
| 422 | 参数校验失败（天数超 1-7、预算 ≤ 0、空消息等） | Pydantic 校验详情 |
| 502 | 大模型鉴权失败 / 限流 / 网络错误 / 两次 JSON 校验均失败 | 中文原因说明 |
| 500 | 知识库读取失败等未预期错误 | `城市知识库读取失败，请检查 data/cities 目录与文档格式。` |

## RAG 与 Agent 设计要点

- **切片**：`rag/loader.py` 按 `## ` 标题切章节、去除 HTML 注释，表格按「表头 + 行」拆成带表头的片段，超长段落按句切分（`max_chars=760`），保留 `city / city_slug / source_doc / section`。
- **向量检索**：`ChromaVectorStore` 使用 `PersistentClient` 持久化，集合名 `city_guides_{指纹}`；向量化按 10 条一批调用 `/embeddings`。无 Key 或任何异常自动降级。
- **本地降级检索**：BM25（`k1=1.5, b=0.75`）+ 中文 2-gram 余弦 + 章节标题命中，加权 `0.40 / 0.20 / 0.40`；城市隔离（只检索该城市片段）。
- **章节多样性**：`RAGService` 先多召回再按「不同章节优先」重排，避免同一章节的多张表占满 `top_k`，让「景点 + 美食」这类跨章节问题都能拿到对应片段。
- **LLM 结构化输出**：`chat_json(messages, validator, max_repair_retries=1)` 解析 JSON（兼容 ```json 代码块）；解析或 Pydantic 校验失败时，把错误和原输出回传给模型修复重试一次。`response_format` 不被支持时自动去掉重试。
- **工具**：`search_city_guide(city, query)` 通用检索；`query_spots_and_food(city, query)` 景点/美食专题检索；`revise_trip_plan(current_plan, instruction)` 解析「第 X 天 + 上午/下午/晚上」定位修改时段（支持「最后一天」「下午和晚上」、无效天数提示等）。
- **来源可信**：模型给出的 `source_doc / source_section` 会与真实章节列表比对归一化，保证每张卡片引用真实章节；`agent_trace` 记录每步输入摘要与命中片段（`step/action/tool/detail/input/snippets`）。
- **日志**：启动时打印版本、密钥是否就绪、收录城市；请求级日志覆盖意图识别、工具调用、RAG 命中与分数、LLM 模型 / 耗时 / token、迭代合并结果，全部输出到控制台，不打印任何密钥。

## 测试

```bash
cd backend
.venv/Scripts/python.exe -m pytest -q 
# 17 passed：场景 1/2/3、旧格式兼容、非法 slots 自动修复重试、401、404、Agent 入口、RAG 切片与本地降级
```

- `tests/conftest.py` 用 `LLMClient(chat_fn=...)` 注入假 LLM，并强制移除 `EMBEDDING_API_KEY` 走离线检索，因此 pytest 不发网络请求、不消耗大模型额度，且可重复。
- `tests/test_scenarios.py` 覆盖：合肥 2 天来源为 `hefei.md`；南京 3 天来源切换为 `nanjing.md`；速查返回引用；迭代只改 Day2 下午且 Day1 不变、`plan_id` 不变；非法输出自动修复；401 与 `/api/health`；未知城市友好提示；Agent 自动识别三种意图。
- 真实大模型端到端验证用 `eval/run_cases.py`（8/8 通过）。

## 已知限制与下一步

- 行程内花费只统计餐饮、市内交通与门票，住宿和城际交通由模型在 `summary` 中提醒，不计入 `total_estimated_cost`。
- 知识库价格与开放时间来自公开资料整理，可能变动，出行前请以官方公告为准；本版本不做实时价格校验。
- 未实现多轮对话记忆：`/api/v1/agent/chat` 每次请求独立，迭代修改需携带 `current_plan`。
- 思考型模型（如 `qwen3.7-max`）默认开启思考时单次生成较慢，建议在 `.env` 设置 `LLM_ENABLE_THINKING=false`。
- 下一步可扩展：更多城市、真实地图/票务接口（需明确付费与合规）、用户收藏与行程分享、按预算自动裁剪的迭代策略。
