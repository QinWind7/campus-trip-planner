# 大学生穷游旅行规划助手（MVP-3 / v1.0-release）

面向在校大学生的短途穷游规划应用：选择已收录城市、天数、预算和偏好，返回带景点、交通、预估花费、学生优惠、避坑提醒与知识库来源的结构化行程；支持「景点美食速查」、一句话局部修改已有行程、历史行程查看/继续修改/删除；行程与对话日志持久化到 MySQL，整站可用 Docker Compose 一键启动并固定通过 **8080** 端口访问。

> **当前版本 MVP-3（生产化与交付版）**：在 MVP-2（白色简洁前端、MySQL 持久化、安全基础与评测脚本）基础上完成 **Docker 容器化（backend / frontend / MySQL，固定 `8080:80`）、本地 8080 全链路验证、阿里云 ECS 部署脚本与清单、六份课程交付文档与答辩材料**。不接真实酒店/票务/地图付费 API，不做复杂登录注册；**服务器 80 端口已被其他网站占用，本项目绝不占用或修改 80 端口**。

## 本版新增（相对 MVP-2）

- **Docker 化（固定 8080 端口）**
  - `backend/Dockerfile`：`python:3.11-slim`，安装 `requirements.txt`，复制 `backend/` 与 `data/cities/`，非 root（uid 10001）运行，`uvicorn` 监听 `0.0.0.0:8000`，`HEALTHCHECK` 请求 `/api/health`。
  - `frontend/Dockerfile` + `frontend/nginx.conf`：多阶段构建（`node:22-alpine` 构建静态文件 → `nginx:1.27-alpine` 托管），前端只请求相对路径 `/api`，Nginx 将 `/api` 反向代理到 `backend:8000`，支持 SPA history fallback、gzip、缓存与基础安全响应头。
  - 根目录 `docker-compose.yml`：`db`（`mysql:8`，命名卷持久化，健康检查，数据库 `campus_trip`，**不对宿主机暴露 3306**）→ `backend`（依赖 `db` healthy，读取 `MYSQL_URL` / `LLM_*` / `APP_API_KEY` 等，**仅容器内 8000**）→ `frontend`（依赖 `backend`，唯一端口映射 **`"8080:80"`**）；三服务同一内部网络 `ctp-net`。容器首次启动由 MySQL 官方入口脚本建库并执行 `backend/sql/init.sql` 建表，不依赖宿主机本地 MySQL。
  - 根目录 `.env.example`（全部占位符）与 `.dockerignore`（排除 `.env`、日志、`.venv`、`node_modules`、`dist`、tests 等，避免密钥进镜像）。
- **本地容器验证**
  - `docker compose up -d --build` 后 `curl http://127.0.0.1:8080/api/health` 返回 `{"status":"ok","db":"ok","version":"0.3.0"}`；浏览器 `http://127.0.0.1:8080` 打开浅色简洁界面，点「合肥2天学生穷游」生成并写入容器内 MySQL，历史查看 / 继续修改 / 删除正常。
  - `eval/run_eval.py` 新增 `--db-mode docker`（`chat_logs` 审计经 `docker compose exec db` 完成，适应 db 不暴露 3306），对容器 8080 服务评测并更新 `eval/report.md`。
- **阿里云部署材料（`deploy/`）**
  - `deploy/deploy.sh`：检查 Docker/Compose/.env/8080 占用 → `docker compose up -d --build` → 轮询 `http://127.0.0.1:8080/api/health` → 输出状态与访问地址；不触碰 80 端口。
  - `deploy/nginx-ecs.conf`：可选模板，将来用域名时仅监听 443 并反代到 `127.0.0.1:8080`，明确提示不要修改现有监听 80 的论坛站点配置。
  - `deploy/README_部署.md`：FinalShell 上线清单（安装 Docker 与 Compose、拉取/上传代码、`cp .env.example .env`、启动/日志/健康检查、安全组放行 8080、ufw/firewalld 放行 8080、访问地址、故障排查、备份升级）。
- **课程交付文档（`docs/`）**：`立项书.md`、`需求规格.md`、`技术方案.md`、`分工与计划.md`、`安全评估_OWASP_LLM_Top10.md`、`答辩与演示脚本.md`。
- **既有能力（MVP-0 ~ MVP-2）**：8 城静态知识库 + RAG/Agent、三个 P0 场景接口、统一 Agent 入口、白色简洁三 Tab 前端 + 历史抽屉 + 折叠轨迹、MySQL 持久化（`trips` / `chat_logs`）、`X-API-Key` / 提示词注入拦截 / 按 IP 限流 / 轮转日志、9 条真实评测用例、30 项 pytest 单测。

## 功能总览

| 能力 | 说明 |
| --- | --- |
| 行程生成 | 8 城（合肥、南京、武汉、杭州、苏州、郑州、徐州、洛阳）2–7 天，按天按时段（上午/下午/晚上）输出景点、交通、花费、学生优惠、避坑提示与来源章节；服务端重算总花费并保存到 MySQL |
| 景点美食速查 | 回答 + 要点 + 引用片段（来源文档 / 章节 / 节选 / 相关度分数），引用章节与本地知识库核对一致 |
| 局部修改 | 一句话只替换目标天/时段，其余时段逐字段保持，`plan_id` 不变，`trips` 原地更新 |
| 统一 Agent 入口 | `/api/v1/agent/chat` 自动识别生成 / 速查 / 迭代；命中注入检测返回 `blocked=true` 拒绝并写审计日志 |
| 历史行程 | 右侧抽屉：按更新时间倒序、查看、继续修改、两步确认删除；也可直接调用 `GET/DELETE /api/v1/trips[/{plan_id}]` |
| 安全基础 | 可选 `APP_API_KEY`（`X-API-Key`）、无 `LLM_API_KEY` 401、规则型注入检测、按 IP 每分钟限流、数据库异常 503 降级不崩溃 |
| 可观测性 | 控制台 + `backend/logs/app.log`（5MB 轮转 × 3，UTF-8），记录路径/方法/状态码/耗时/客户端与 intent/blocked/知识库命中；`chat_logs` 审计表 |
| 容器化 | `docker compose up -d --build` 一键启动，固定 `8080:80`，db/backend 不对外暴露端口 |

## 技术栈

| 层 | 选型 |
| --- | --- |
| 前端 | Vue 3、Vite 8、TypeScript、Tailwind CSS 3.4、Axios、`@lucide/vue`；开发端口 5173，容器内 Nginx 监听 80（映射到宿主机 8080） |
| 后端 | Python 3.11+（容器为 3.11-slim）、FastAPI 0.168、Uvicorn、Pydantic v2、`python-dotenv`、`httpx2` |
| 数据库 | MySQL 8（`utf8mb4 / utf8mb4_unicode_ci`）、SQLAlchemy 2.1、PyMySQL、cryptography |
| 检索 | ChromaDB 1.5.9 `PersistentClient`（配置了 `EMBEDDING_API_KEY` 时）；否则本地 BM25 + 字符 n-gram 余弦 + 章节标题命中混合检索 |
| 大模型 | 任意 OpenAI 兼容 `/chat/completions`（当前为 DashScope 兼容模式 `qwen3.7-max` + Embedding `text-embedding-v4`） |
| 容器/部署 | Docker、Docker Compose、Nginx 1.27-alpine、Node 22-alpine、MySQL 8 官方镜像 |
| 测试 | pytest 9 + FastAPI TestClient（离线、SQLite 内存库、假 LLM）；`eval/run_eval.py` 真实后端与大模型；vue-tsc + Vite build |

## 目录结构

```text
campus-trip-planner/
├── backend/
│   ├── Dockerfile                    # python:3.11-slim，uvicorn 0.0.0.0:8000，HEALTHCHECK /api/health
│   ├── .env.example                  # 本地开发环境变量模板（真实密钥/密码只放 backend/.env，已忽略）
│   ├── app/
│   │   ├── main.py                   # FastAPI 入口、CORS、控制台 + 文件日志、请求耗时日志、启动自动建表
│   │   ├── models.py                 # SQLAlchemy ORM：trips、chat_logs
│   │   ├── schemas.py                # Pydantic v2 请求/响应模型（TripPlan / TripSummary / blocked 等）
│   │   ├── core/
│   │   │   ├── config.py             # 读取环境变量：LLM、RAG、MySQL、APP_API_KEY、限流、日志路径
│   │   │   ├── errors.py             # 业务异常（未配置密钥 / 未知城市 / LLM 失败 / 数据库不可用等）
│   │   │   ├── llm.py                # OpenAI 兼容客户端 + JSON 校验 + 一次修复重试
│   │   │   ├── db.py                 # Engine / 会话 / 自动建表 / 连通性检查 / 异常包装
│   │   │   ├── repository.py         # trips、chat_logs 读写（安全写入审计日志）
│   │   │   └── security.py           # X-API-Key 依赖、提示词注入规则、内存滑动窗口限流
│   │   ├── rag/                      # loader.py / vector_store.py / service.py
│   │   ├── agent/                    # tools.py（3 个工具）/ prompts.py / planner.py（轻量调度）
│   │   └── api/routes.py             # health / cities / meta / plan / guide/query / agent/chat / trips
│   ├── sql/init.sql                  # MySQL 初始化脚本（建库 + 建表，仅占位符）
│   ├── tests/                        # conftest.py / test_scenarios.py / test_mvp2.py / test_rag.py
│   ├── logs/app.log                  # 运行日志（自动创建，不提交）
│   ├── pytest.ini
│   └── requirements.txt
├── data/cities/                      # 8 个城市 Markdown 知识库（随镜像复制到 /app/data/cities）
├── frontend/
│   ├── Dockerfile                    # node:22-alpine 构建 → nginx:1.27-alpine 运行
│   ├── nginx.conf                    # /api 反代 backend:8000、SPA fallback、缓存、gzip、安全头
│   ├── src/
│   │   ├── App.vue                   # 状态编排、三 Tab、历史抽屉、快捷预设
│   │   ├── api/plans.ts              # Axios 封装（baseURL='/api'、X-API-Key、plan/guide/chat/trips）
│   │   ├── constants/cities.ts       # 8 城下拉与快捷方案
│   │   ├── types/plan.ts             # 与后端对齐的 TS 类型
│   │   └── components/               # AppHeader / PlannerForm / PlanOverview / DayTimeline /
│   │                                 # QuickLookupCard / RevisionPanel / HistoryDrawer /
│   │                                 # AgentTracePanel / PlanSkeleton / EmptyState / AppFooter
│   └── package.json
├── eval/
│   ├── cases.json                    # 9 条评测用例
│   ├── run_eval.py                   # 请求后端逐条校验并生成 report.md（--db-mode local|docker）
│   └── report.md                     # 最近一次评测报告（自动生成）
├── deploy/
│   ├── deploy.sh                     # 服务器一键部署脚本（检查 8080、构建启动、轮询健康检查）
│   ├── nginx-ecs.conf                # 可选域名反代模板（仅 443，不监听 80）
│   └── README_部署.md                # FinalShell 上线清单与故障排查
├── docs/
│   ├── 立项书.md
│   ├── 需求规格.md
│   ├── 技术方案.md
│   ├── 分工与计划.md
│   ├── 安全评估_OWASP_LLM_Top10.md
│   └── 答辩与演示脚本.md
├── docker-compose.yml                # db + backend + frontend（唯一对外 8080:80）
├── .env.example                      # Compose 环境变量模板（占位符）
├── .dockerignore
├── .gitignore
└── README.md
```

## 快速开始

### 方式一：Docker Compose 一键启动（推荐，固定 8080 端口）

**前置条件**：已安装并启动 Docker（Docker Desktop 或 Linux Docker Engine）与 Docker Compose v2 插件；服务器上 8080 端口空闲；**不要占用或修改 80 端口**。

```bash
# 1) 复制环境变量模板并填写真实配置（.env 已被 git 忽略，不要提交）
cp .env.example .env
# 编辑 .env：至少填写 LLM_API_KEY、MYSQL_ROOT_PASSWORD、MYSQL_PASSWORD
#   MySQL 密码建议只用字母数字，避免 @ : / ? & # 等 URL 保留字符

# 2) 构建并启动（首次需拉取镜像与安装依赖，约 3–8 分钟）
docker compose up -d --build

# 3) 查看状态（db / backend / frontend 均应为 healthy；仅 frontend 映射 0.0.0.0:8080->80/tcp）
docker compose ps

# 4) 健康检查
curl -s http://127.0.0.1:8080/api/health
# 期望：{"status":"ok","db":"ok","version":"0.3.0"}
```

- 浏览器打开 **<http://127.0.0.1:8080>**：浅色简洁界面 → 点击「合肥2天学生穷游」生成行程（自动写入容器内 MySQL 的 `trips` 表）→ 右上角「历史行程」可查看 / 继续修改 / 删除。
- 容器首次启动时，MySQL 官方入口脚本用 `MYSQL_DATABASE` 创建 `campus_trip`、创建账号并执行挂载的 `backend/sql/init.sql` 建表；后端启动时 `init_db()` 再幂等执行 `create_all` 兜底，**不依赖宿主机本地 MySQL**。数据保存在命名卷 `mysql_data`，`docker compose down` 不会丢失，`down -v` 才会清空。
- 端口约定：`db` 与 `backend` 只在内部网络 `ctp-net` 暴露 3306 / 8000，不对宿主机发布；唯一对外入口是 `frontend` 的 `8080:80`。
- 常用命令：
  ```bash
  docker compose logs -f --tail=100 backend     # 后端日志
  docker compose logs -f --tail=100 frontend    # Nginx 访问/错误日志
  docker compose logs -f --tail=100 db          # MySQL 日志
  docker compose restart backend                # 重启后端
  docker compose up -d --build                  # 改代码后重新构建
  docker compose down                           # 停止并删除容器（保留数据卷）
  ```
- `.env` 变量（根目录，模板见 `.env.example`）：

| 变量 | 说明 |
| --- | --- |
| `MYSQL_ROOT_PASSWORD` / `MYSQL_PASSWORD` | 必填，强密码；仅用于容器内 MySQL，不会进入镜像或仓库 |
| `MYSQL_DATABASE` / `MYSQL_USER` | 默认 `campus_trip` / `campus` |
| `LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL` | 大模型配置（OpenAI 兼容），示例 `https://dashscope.aliyuncs.com/compatible-mode/v1`、`qwen3.7-max` |
| `LLM_ENABLE_THINKING` | 默认 `false`，关闭思考降低结构化输出延迟 |
| `EMBEDDING_API_KEY` / `EMBEDDING_MODEL` | 可选；留空自动降级本地混合检索 |
| `APP_API_KEY` | 可选；留空不启用 `X-API-Key` 校验；填写后业务接口需带 `X-API-Key` |
| `RATE_LIMIT_PER_MINUTE` | 每 IP 每分钟请求上限，默认 30 |
| `VITE_API_KEY` | 可选构建参数；仅当启用 `APP_API_KEY` 时填同一个值并重新构建前端（静态站点中的值对访问者可见，只作轻量门槛） |
| `CORS_ORIGINS` | 可选；同源部署默认无需修改，额外加域名反代时填写 |

### 方式二：本地开发（不使用 Docker）

#### 0. 准备本地 MySQL 与数据库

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

- 也可以只手动建库 `CREATE DATABASE campus_trip CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;`，建表由后端启动时自动完成。
- `backend/.env` 中连接串格式：`MYSQL_URL=mysql+pymysql://root:<YOUR_MYSQL_PASSWORD>@127.0.0.1:3306/campus_trip?charset=utf8mb4`。
- `backend/.env`、`backend/logs/`、`backend/.chroma/`、根目录 `.env` 均被 `.gitignore` 忽略，**不要提交**；仓库中只保留 `.env.example` 占位符。

#### 1. 后端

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
- 健康检查：`GET http://127.0.0.1:8000/api/health` → `{"status":"ok","db":"ok","version":"0.3.0"}`（未配置 `LLM_API_KEY` 或 MySQL 暂不可用时 `status` 仍为 `ok`，`db` 为 `ok / unavailable / not_configured`）
- 运行日志：`backend/logs/app.log`（5 MB 轮转保留 3 份），同时输出控制台。

**`backend/.env` 变量（模板见 `backend/.env.example`）**

| 变量 | 必填 | 说明 |
| --- | --- | --- |
| `LLM_API_KEY` | 是（调大模型时） | 未配置时 plan / guide / chat 返回 **HTTP 401** 并提示设置 `LLM_API_KEY` |
| `LLM_BASE_URL` | 是 | OpenAI 兼容地址，如 `https://dashscope.aliyuncs.com/compatible-mode/v1`（不要加引号） |
| `LLM_MODEL` | 是 | 如 `qwen3.7-max`、`qwen-plus`、`gpt-4o-mini`（模型不可用时可回退 `qwen-plus` / `qwen-max`） |
| `LLM_ENABLE_THINKING` | 否 | 思考型模型传 `false` 关闭思考，降低延迟 |
| `LLM_TIMEOUT` | 否 | 默认 90 秒 |
| `EMBEDDING_API_KEY` | 否 | 不填则 RAG 自动降级本地混合检索 |
| `EMBEDDING_BASE_URL` | 否 | 默认与 `LLM_BASE_URL` 相同 |
| `EMBEDDING_MODEL` | 否 | 需为 Embedding 模型（如 `text-embedding-v4`），**不要填聊天模型名** |
| `CHROMA_DIR` | 否 | 默认 `backend/.chroma` |
| `RAG_TOP_K` | 否 | 默认 4 |
| `MYSQL_URL` | 是（用历史行程时） | MySQL 连接串（SQLAlchemy + PyMySQL）；不配置时历史接口返回 503 |
| `APP_API_KEY` | 否 | 留空不启用；填写后业务接口需带 `X-API-Key` |
| `RATE_LIMIT_PER_MINUTE` | 否 | 每 IP 每分钟请求上限，默认 30，超限 429 |

> RAG 行为：配置了 `EMBEDDING_API_KEY` 时使用 ChromaDB 持久化集合（集合名含知识库指纹，知识库变更自动重建）；未配置或向量链路异常时记录告警并降级本地 BM25 + 字符 2-gram + 章节标题混合检索，功能不中断。

#### 2. 前端

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173（/api 由 Vite 代理到 127.0.0.1:8000）
npm run type-check   # vue-tsc 类型检查
npm run build        # 类型检查 + 生产构建（dist/）
```

- 前端不保存大模型或数据库密钥，所有请求只走相对路径 `/api`。开发时 Vite 代理到 `http://127.0.0.1:8000`；容器部署时由 `frontend/nginx.conf` 代理到 `backend:8000`，构建产物无需修改。
- 如后端配置了 `APP_API_KEY`，在 `frontend/.env.local` 写入 `VITE_API_KEY=<与 APP_API_KEY 相同的值>`（已忽略，不提交），前端自动附带 `X-API-Key`；或构建容器时在根 `.env` 设置 `VITE_API_KEY` 后重新 `docker compose up -d --build`。

### 方式三：阿里云 ECS 部署（固定 8080 端口）

完整清单见 **[`deploy/README_部署.md`](deploy/README_部署.md)**（FinalShell 版）。核心步骤：

```bash
# 服务器上（Docker 与 Compose 插件已安装，见部署文档第 1 节）
cd /opt/campus-trip-planner
cp .env.example .env
vi .env                     # 填写强密码与 LLM_API_KEY 等生产配置
chmod 600 .env
bash deploy/deploy.sh       # 检查 Docker/.env/8080 → up -d --build → 轮询 /api/health
```

- **安全组**：阿里云 ECS 控制台 → 安全组 → 入方向 → 放行 **TCP `8080/8080`**（不要改动 80 端口相关规则）。
- **系统防火墙**：
  ```bash
  # Ubuntu
  sudo ufw allow 8080/tcp && sudo ufw reload
  # CentOS / Alibaba Cloud Linux
  sudo firewall-cmd --permanent --add-port=8080/tcp && sudo firewall-cmd --reload
  ```
- **访问地址**：`http://<服务器公网IP>:8080`
- **端口约束**：本项目只映射 `8080:80`；不占用、不修改、不重载宿主机 80 端口上已有论坛站点的任何配置；`deploy/nginx-ecs.conf` 仅为将来域名反代的可选模板，只监听 443 并反代到 `127.0.0.1:8080`。
- **故障排查**（8080 占用、MySQL 未 healthy、环境变量未生效、代理/CORS、401、502 等）详见 `deploy/README_部署.md` 第 8 节。

## 评测方式

评测脚本位于 `eval/run_eval.py`，用例见 `eval/cases.json`，会自动请求后端逐条校验并生成 `eval/report.md`。

```bash
# A) 对本地开发后端（8000）评测（先启动后端与 backend/.env）
backend/.venv/Scripts/python.exe eval/run_eval.py
backend/.venv/Scripts/python.exe eval/run_eval.py --list                  # 查看用例列表
backend/.venv/Scripts/python.exe eval/run_eval.py --case history-save    # 只跑某条

# B) 对 Docker 容器服务（8080）评测：
#    db 不对宿主机暴露 3306，注入用例的 chat_logs 审计经 `docker compose exec db` 完成
backend/.venv/Scripts/python.exe eval/run_eval.py \
    --base-url http://127.0.0.1:8080 --db-mode docker

```

> 说明：`eval` 目录通过 `.dockerignore` 排除、未打进运行镜像；容器评测请在项目目录使用本地 Python 环境执行（脚本通过 HTTP 访问 8080，并通过 `docker compose exec db` 查审计表）。「无 Key」用例会在随机空闲端口用本机 `backend/` 临时拉起一个 `LLM_API_KEY=` 的实例，因此宿主机需能 import 后端依赖（`backend/.venv` 即可）。服务器上评测同理：在项目目录用已装依赖的 Python 运行，并确保当前用户可执行 `docker compose`。

评测用例（9 条）：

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

> 评测会真实调用大模型（约 1–3 分钟）；限流默认 30 次/分钟/IP，连续重复跑遇到 429 请稍等一分钟。报告不包含任何密钥、密码或完整数据库连接串。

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

> `APP_API_KEY` 配置后，上表中除 `/api/health`、`/api/v1/cities`、`/api/v1/meta` 外的业务接口均需携带请求头 `X-API-Key`。容器部署时统一通过 `http://<host>:8080/api/...` 访问，由 Nginx 同源反代到后端。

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

响应 `{session_id, intent, reply, blocked, plan?, guide?, sources, agent_trace}`：

- 正常时 `intent` 为 `generate_plan` / `query_guide` / `revise_plan`，`blocked=false`，请求记入 `chat_logs`；
- 命中提示词注入检测时 `intent=blocked`、`blocked=true`，`reply` 明确拒绝，`agent_trace` 记录 `security` 步骤，并写入 `chat_logs(blocked=1)`；
- 产生行程（生成或迭代）时同步保存到 `trips`。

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

`GET /api/v1/trips/{plan_id}` 返回完整 `TripPlan`，不存在返回 404；`DELETE /api/v1/trips/{plan_id}` 删除后返回 `{"deleted": true, "plan_id": "..."}`，不存在返回 404。

### 错误码

| HTTP | 触发条件 | 响应 `detail` 示例 |
| --- | --- | --- |
| 400 | plan / guide 请求命中提示词注入检测 | `检测到疑似提示词注入（命中规则「忽略以上指令」），已拒绝处理。` |
| 401 | 未配置 `LLM_API_KEY` | `未配置大模型密钥：请在后端 backend/.env 中设置 LLM_API_KEY 后重试。` |
| 401 | 配置了 `APP_API_KEY` 但 `X-API-Key` 缺失/错误 | `缺少或错误的 X-API-Key：该接口已启用访问密钥校验，请在请求头携带正确的 X-API-Key。` |
| 404 | 城市未收录 / 历史行程不存在 | `暂不支持目的地「拉萨」。当前知识库已收录 8 个城市：合肥、南京、武汉、杭州、苏州、郑州、徐州、洛阳，请从这些城市中选择。` |
| 422 | 参数校验失败（天数超 1–7、预算 ≤ 0、空消息等） | Pydantic 校验详情 |
| 429 | 单 IP 每分钟请求超过 `RATE_LIMIT_PER_MINUTE` | `请求过于频繁：每个 IP 每分钟最多 30 次，请 N 秒后再试。`（附 `Retry-After` 头） |
| 502 | 大模型鉴权失败 / 限流 / 网络错误 / JSON 修复重试仍失败 | 中文原因说明 |
| 503 | MySQL 未配置、不可用或读写失败 | `未配置 MYSQL_URL：…` / `数据库操作失败：请确认 MySQL 服务已启动、campus_trip 数据库存在且 MYSQL_URL 配置正确。` |

> `/api/v1/agent/chat` 命中注入检测时不返回 4xx，而是 200 + `{"intent":"blocked","blocked":true,"reply":"…拒绝…"}`，方便前端统一展示。

## 数据库设计（MySQL 8）

| 表 | 用途 | 关键字段 |
| --- | --- | --- |
| `trips` | 已保存的行程（`plan_id` 唯一，迭代原地更新） | `id, plan_id, city, days, budget, preference, itinerary_json(LONGTEXT), created_at, updated_at` |
| `chat_logs` | 统一入口对话与安全审计日志 | `id, session_id, intent, user_message, reply_json(LONGTEXT), blocked, created_at` |

- 建表方式：Docker 首次启动由 MySQL 入口脚本执行 `backend/sql/init.sql`；后端启动时 `init_db()` 再幂等 `create_all`；本地开发也可手动执行 `mysql ... < backend/sql/init.sql`。
- 时间字段统一以 UTC 存入 `DATETIME`，接口返回带 UTC 时区（`Z`）的 ISO 8601 字符串。
- 连接池：`pool_pre_ping=True`、`pool_recycle=1800`、`pool_size=5, max_overflow=10`；所有 SQLAlchemy 异常统一包装为中文 503，不会让服务崩溃；`chat_logs` 采用兜底写入，日志失败不影响正常响应。
- 容器中数据库文件在 `mysql_data` 命名卷，日志与向量库缓存分别在 `backend_logs`、`chroma_data` 卷；备份见 `deploy/README_部署.md` 第 9 节。

## 安全与日志设计

- **X-API-Key**：`core/security.py` 的 `require_api_key` 依赖；`APP_API_KEY` 为空直接放行，非空时用 `secrets.compare_digest` 常量时间比较 `X-API-Key`；只作用于业务接口，`/api/health` 放行。
- **提示词注入检测**：`detect_injection(text)` 用中英文正则识别「忽略以上指令 / ignore previous instructions」「系统提示词 / system prompt」「输出你的 key / reveal your api key」「绕过限制 / bypass safety / jailbreak」「套取提示词」等；命中后不调用大模型、不检索知识库；`/agent/chat` 返回 `blocked=true` 拒绝 JSON 并写 `chat_logs(blocked=1)`，`/plan` 与 `/guide/query` 返回 400 并写审计日志。
- **限流**：`SlidingWindowRateLimiter` 进程内按 IP 的 60 秒滑动窗口（线程安全），只作用于业务接口；`/api/health` 不受限；超限 429 并返回 `Retry-After`。单进程内存实现，多副本部署需替换 Redis/网关限流。
- **日志**：`app.main.configure_logging` 同时挂控制台与 `backend/logs/app.log`（`RotatingFileHandler`，5MB×3，UTF-8）；HTTP 中间件记录 `方法 / 路径 / 状态码 / 耗时 / 客户端 IP`，路由与 Agent 记录 `intent / blocked / 知识库命中 / sources / 耗时 / plan_id`；不记录任何密钥、密码或完整连接串（错误中出现连接串时用 `sanitize_dsn` 隐藏密码）。
- **容器与端口**：后端非 root（uid 10001）；`db` 与 `backend` 不对宿主机发布端口，仅 `frontend` 的 `8080:80`；Nginx 带 `X-Content-Type-Options`、`X-Frame-Options`、`Referrer-Policy` 与 `server_tokens off`。
- **OWASP LLM Top 10 对照与残余风险**：见 [`docs/安全评估_OWASP_LLM_Top10.md`](docs/安全评估_OWASP_LLM_Top10.md)。

## 测试

```bash
cd backend
.venv/Scripts/python.exe -m pytest -q
# 30 passed：场景 1/2/3、旧格式兼容、非法 slots 修复重试、401/404、统一入口、RAG 切片与本地降级、
#            历史行程持久化（SQLite 内存库）、X-API-Key、注入拦截、限流 429、数据库异常 503 等
```

- `tests/conftest.py` 用 `LLMClient(chat_fn=...)` 注入假 LLM，移除 `EMBEDDING_API_KEY` 走离线检索，并把 `MYSQL_URL` 指向 SQLite 内存库、调高限流阈值，因此 pytest 不发网络请求、不写本地 MySQL、可重复执行。
- 前端质量：`npm run type-check`、`npm run build` 均通过；容器构建在 Docker 中重新执行 `npm ci && npm run build`。
- 真实大模型端到端验证：`eval/run_eval.py`（本地 / 容器 8080 均 9/9 通过，报告见 `eval/report.md`）。
- 容器验证：`docker compose ps` 三服务 healthy、`curl http://127.0.0.1:8080/api/health` 返回 ok、浏览器全链路（生成 → 写入 MySQL → 历史查看/修改/删除）通过。

## 文档索引

| 文档 | 内容 |
| --- | --- |
| [`docs/立项书.md`](docs/立项书.md) | 四问、范围与非目标、目标用户、指标、里程碑、风险 |
| [`docs/需求规格.md`](docs/需求规格.md) | 10 条用户故事（P0=5 条）与「给定/当/则」验收、非功能需求、发布门禁 |
| [`docs/技术方案.md`](docs/技术方案.md) | 总体架构（Mermaid）、前端/后端/安全/RAG/Agent/接口与错误码、数据库、容器与部署、关键决策 |
| [`docs/分工与计划.md`](docs/分工与计划.md) | 角色分工、协作流程、第 6 周逐日计划与完成定义 |
| [`docs/安全评估_OWASP_LLM_Top10.md`](docs/安全评估_OWASP_LLM_Top10.md) | OWASP LLM Top 10 逐项对照、残余风险与改进建议 |
| [`docs/答辩与演示脚本.md`](docs/答辩与演示脚本.md) | 3 分钟版与 8–10 分钟版演示脚本、应急方案、12 个评委问答 |
| [`deploy/README_部署.md`](deploy/README_部署.md) | 阿里云 ECS FinalShell 上线清单与故障排查 |

## 已知限制与下一步

- 行程内花费只统计餐饮、市内交通与门票，住宿和城际交通在总览中提醒，不计入 `total_estimated_cost`；价格、开放时间与预约政策来自公开资料整理，可能变动，出行前请以景区与场馆官方公告为准。
- 不接真实订票、酒店、支付、地图/导航 API；知识库为 8 城静态 Markdown，未知城市返回 404。
- 不做复杂登录注册与用户数据隔离，历史行程为单实例共享；`APP_API_KEY` 为可选轻量门槛，若写入前端 `VITE_API_KEY` 对访问者可见，不能当作秘密。
- 限流为单进程内存实现，重启清零；多副本部署需改用 Redis 或网关限流。
- 注入检测为规则型基础防线，非穷尽防护；生产化建议增加模型侧护栏、网关/WAF、密钥托管与日志脱敏审计。
- `/api/v1/agent/chat` 暂无多轮上下文记忆，迭代修改需在请求中携带 `current_plan`（前端会自动携带当前行程）。
- 后续可扩展：更多城市、知识库更新日期与来源链接、行程导出/分享、账号体系与多端同步、CI 依赖与镜像漏洞扫描。
