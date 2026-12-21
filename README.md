# 大学生穷游旅行规划助手（MVP-0）

面向在校大学生的短途穷游规划应用：输入目的地、天数、预算和偏好，返回带景点、交通、预估花费、学生优惠、避坑提示和来源文档的结构化行程；支持用一句话迭代修改已有行程。

当前是 **MVP-0**：只搭通「Vue 3 前端 + FastAPI 最小后端 + 结构化 Mock 行程」。暂不接入真实大模型、MySQL、向量库，也不接真实订票、酒店、地图服务，不做登录注册与支付。

## 当前已实现

- 规划表单：目的地默认「合肥」、天数默认 2、预算默认 500、补充需求默认「学生穷游」；带天数步进、常用预算快捷值。
- 快捷按钮：「合肥2天学生穷游」，点击后自动填入并立即请求生成。
- 加载态：首次生成显示完整骨架屏；修改行程时按钮与迭代区显示加载状态。
- 结果总览卡片：城市、天数、预算、预估花费、预算进度、省钱提示、来源与更新时间。
- 每日时间轴：按天展示上午 / 下午 / 晚上卡片，每张卡片含景点、类别、交通、预估花费、学生优惠或省钱提示、避坑提示、来源文档标签。
- 行程迭代区：输入修改要求（如「第二天下午换成室内免费景点」），携带 `current_plan` 调用同一接口，返回替换后的行程并重算花费。
- 景点美食速查：占位卡片，为下一步 P0 场景 2 预留，本版本不发起查询请求。
- 静态知识库：`data/cities/hefei.md` 是一份可读的「合肥 2 天学生穷游」参考文档，同时通过隐藏注释标记提供结构化 Mock 素材。
- 响应式中文界面：校园手账风格，适配手机、平板和桌面端；无任何前端密钥。
- 工程化：`README.md`、`.gitignore`、`requirements.txt`、`docs/` 三个空模板、后端接口测试、前端类型检查与生产构建。

## 技术栈

| 层 | 选型 |
| --- | --- |
| 前端 | Vue 3、Vite、TypeScript、Tailwind CSS 3、Axios、Lucide 图标 |
| 后端 | Python 3.13、FastAPI、Uvicorn、Pydantic v2 |
| 测试 | pytest + FastAPI TestClient（后端）；vue-tsc + Vite build（前端） |
| 数据 | Markdown 静态城市知识库（MVP-0 仅合肥） |

## 目录结构

```text
campus-trip-planner/
├── backend/
│   ├── app/
│   │   ├── agents/__init__.py          # Agent 预留包（下一步）
│   │   ├── api/routes.py               # 健康检查 + /api/v1/plan
│   │   ├── rag/__init__.py             # RAG 预留包（下一步）
│   │   ├── services/
│   │   │   ├── base.py                 # PlannerService 协议，隔离接口与实现
│   │   │   ├── knowledge_base.py       # 读取并校验 data/cities/*.md
│   │   │   └── planner.py              # MockKnowledgePlanner：规则编排与迭代
│   │   ├── config.py
│   │   ├── main.py                     # FastAPI 入口、CORS
│   │   └── schemas.py                  # Pydantic v2 数据模型
│   ├── tests/test_api.py               # 16 项接口测试
│   ├── pytest.ini
│   └── requirements.txt
├── data/
│   └── cities/
│       └── hefei.md                    # 合肥 2 天学生穷游参考 + 结构化 Mock 素材
├── docs/
│   ├── 立项书.md                        # 空模板
│   ├── 需求规格.md                      # 空模板
│   └── 技术方案.md                      # 空模板
├── frontend/
│   ├── public/favicon.svg
│   ├── src/
│   │   ├── api/plans.ts                # Axios 实例、接口封装、错误文案
│   │   ├── components/                 # 表单、骨架屏、总览、时间轴、迭代区、速查占位
│   │   ├── types/plan.ts               # 与后端对齐的 TS 类型
│   │   ├── App.vue                     # 页面状态编排
│   │   ├── main.ts
│   │   └── style.css                   # Tailwind 入口与少量自定义样式
│   ├── index.html
│   ├── package.json / package-lock.json
│   ├── vite.config.ts                  # 5173 端口，/api 代理到 127.0.0.1:8000
│   ├── tailwind.config.js
│   ├── postcss.config.js
│   └── tsconfig.json
├── .gitignore
└── README.md
```

## 快速开始

环境要求：Python 3.11+（已验证 3.13.14）、Node.js 20+（已验证 22.23.4）、npm。无需数据库，也无需任何 API Key。

### 1. 启动后端（端口 8000）

Git Bash / macOS / Linux：

```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # macOS / Linux
# Git Bash on Windows 用：source .venv/Scripts/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Windows PowerShell：

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

如果 PowerShell 执行策略不允许激活脚本，可以不激活，直接用虚拟环境里的解释器：

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

后端启动后：

- 健康检查：<http://127.0.0.1:8000/api/health> 返回 `{"status":"ok"}`
- Swagger 文档：<http://127.0.0.1:8000/docs>

### 2. 启动前端（端口 5173）

另开一个终端：

```bash
cd frontend
npm install
npm run dev
```

打开 <http://localhost:5173>，点击左侧（移动端在表单顶部）的 **「合肥2天学生穷游」** 即可看到完整行程卡片。Vite 会把 `/api` 代理到 `http://127.0.0.1:8000`。

### 3. 测试与构建

```bash
# 后端接口测试（16 项）
cd backend
.venv/Scripts/python.exe -m pytest     # 已激活虚拟环境时直接运行 pytest

# 前端类型检查与生产构建
cd frontend
npm run type-check
npm run build
```

## 接口说明

### `GET /api/health`

```json
{ "status": "ok" }
```

### `POST /api/v1/plan`

请求体（`PlanRequest`）：

| 字段 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `city` | string | `合肥` | 目的地；MVP-0 仅支持合肥（兼容「合肥市」「hefei」） |
| `days` | int | `2` | 天数，1-7；1-2 天使用核心行程，3 天起从备选素材弹性扩展 |
| `budget` | number | `500` | 总预算，必须大于 0 |
| `preference` | string | `学生穷游` | 生成偏好；带 `current_plan` 时作为修改要求 |
| `current_plan` | TripPlan \| null | `null` | 已有行程；传入后进入迭代修改 |

默认请求示例：

```bash
curl -X POST http://127.0.0.1:8000/api/v1/plan \
  -H "Content-Type: application/json" \
  -d '{"city":"合肥","days":2,"budget":500,"preference":"学生穷游"}'
```

响应为 `TripPlan`（Pydantic v2 模型，字段与前端 `src/types/plan.ts` 一致）：

| 模型 | 字段 |
| --- | --- |
| `PeriodPlan` | `period`（上午/下午/晚上）、`title`、`spot_name`、`category`、`transport`、`estimated_cost`、`student_tip`、`pitfall_tip`、`source_doc` |
| `DayPlan` | `day_index`、`date_label`、`theme`、`periods`、`day_estimated_cost` |
| `TripPlan` | `plan_id`、`city`、`days`、`budget`、`total_estimated_cost`、`summary`、`daily_plans`、`sources`、`updated_at` |

默认 2 天行程摘要：Day 1 老城人文（逍遥津公园 14 + 李鸿章故居 37 + 官亭路小吃街 34 = 85 元），Day 2 博物看展（安徽博物院 14 + 合柴 1972 31 + 罍街 40 = 85 元），市内合计 **170 元**，来源均为 `hefei.md`。

错误约定：

- `404`：城市未收录，`detail` 为中文说明，例如「当前静态知识库仅收录「合肥」…」。
- `422`：参数校验失败（空城市、天数越界、预算不大于 0 等）。
- `500`：知识库文件缺失或表格格式错误，`detail` 为中文可读提示。

### 行程迭代示例

把上一次响应原样放进 `current_plan`，把修改要求放进 `preference`：

```json
{
  "city": "合肥",
  "days": 2,
  "budget": 500,
  "preference": "第二天下午换成室内免费景点",
  "current_plan": { "……": "上一次接口返回的完整 TripPlan" }
}
```

Mock 规则会：

1. 从「第 X 天 / Day N / DN」解析目标天数（未写默认第 2 天，超出当前天数则定位到最后一天）。
2. 解析最早出现的时段（上午 / 下午 / 晚上；未写时按「夜市、夜景」等词推断，默认下午）。
3. 在 `hefei.md` 的 `alternatives` 备选表中筛选支持该时段、且未出现在其他时段的素材，按命中关键词数量排序；若最高分恰好是当前景点，会换一个同样命中的其他备选。
4. 替换目标时段并重算当日小计、总花费、`summary` 与 `updated_at`；`plan_id` 保持不变。
5. 没有命中任何关键词时，换成该时段第一个不同的免费备选，并在 `summary` 中说明「当前 Mock 规则尚未识别更细的偏好」。

当前规则下的示例结果：

| 修改要求 | 变化 | 总花费 |
| --- | --- | --- |
| 第二天下午换成室内免费景点 | 合柴 1972 → 安徽省地质博物馆 | 170 → 168 元 |
| 再发一次同一要求 | 安徽省地质博物馆 → 安徽省美术馆 | 168 → 179 元 |
| 第二天晚上换成免费看夜景 | 罍街 → 天鹅湖公园 | 170 → 159 元 |
| 第一天下午换成免费公园 | 李鸿章故居 → 天鹅湖公园 | 170 → 162 元 |

说明：

- 前端的「修改行程」使用当前方案的 `city / days / budget`，想改天数或预算请直接用左侧表单重新生成。
- 若 `current_plan` 的城市或天数与请求不一致，后端会按新参数重新生成基础行程，并在 `summary` 中说明；若 `preference` 只是基础偏好「学生穷游」，同样视为重新生成。
- 前端从 `summary` 中按「省钱提示：」拆分总览正文与省钱提示，后续替换为真实大模型时请保留该标记。

## 费用口径与知识库

- 金额口径：`PeriodPlan.estimated_cost` 含该时段的餐饮、市内交通与门票；`DayPlan.day_estimated_cost` 等于当日各时段之和；`TripPlan.total_estimated_cost` 等于各日之和。
- **不含**出发地往返合肥的大交通与住宿。默认 2 天方案市内 170 元；`summary` 另按 1 晚青旅约 105 元、城际往返预留 120 元估算，全程参考约 395 元，比 500 元预算低 105 元。
- 知识库文件 `data/cities/hefei.md` 分为两部分：
  - 前半部分是给人看的合肥 2 天穷游参考：平价景点、学生优惠、交通、美食、住宿、500 元预算表、避坑提示。
  - 末尾「附：结构化规划素材」用 `<!-- planner:meta/core/alternatives -->` 注释包住三张 Markdown 表格，由 `backend/app/services/knowledge_base.py` 解析成核心行程与备选素材。修改表格即可调整 Mock 行程，无需改 Python 代码。
- 票价、开放时间、预约规则整理于 2026 年 12 月，主要参考安徽博物院、李鸿章故居陈列馆、安徽省地质博物馆等官方渠道及本地公开攻略；出行前请以官方最新公告为准。
- 增加新城市（后续）：新增 `data/cities/<slug>.md`（保持相同标记与表头）→ 在 `knowledge_base.py` 的 `CITY_SLUGS` 登记 → 调整前端城市提示。MVP-0 暂不开放多城市。

## 预留的 RAG / Agent 扩展点

- `backend/app/services/base.py` 定义了 `PlannerService` 协议；当前实现是 `MockKnowledgePlanner`。
- `backend/app/api/routes.py` 通过 `get_planner()` 依赖注入规划器。下一步只需提供新的 RAG / Agent 实现并替换这一处，`/api/v1/plan` 的请求与 `TripPlan` 响应契约不变。
- `backend/app/rag/__init__.py`、`backend/app/agents/__init__.py` 已预留包结构与演进说明，MVP-0 不引入 Embedding、向量库、大模型 SDK 或 MySQL 依赖。
- 后续任何模型密钥只能放在后端环境变量中；`.env` 已在 `.gitignore` 中忽略，前端不得出现任何密钥。

## 已知限制

- 仅收录合肥，行程由静态知识库 + 规则生成，不是实时价格或真实大模型输出。
- 3 天以上为备选素材的弹性扩展，超过备选数量后会复用景点；接入 RAG 后会按天数与偏好重新检索编排。
- 不做登录注册、支付、真实订票、酒店查询、地图 Key、图片上传。
- 「景点美食速查」目前是静态占位区域，不发起查询请求。
- 价格、开放时间、预约规则会变化，出发前请核对官方公告。
