# 阿里云 ECS 部署清单（FinalShell 版 · 固定 8080 端口）

> 目标：把「大学生穷游旅行规划助手」部署到阿里云 ECS，通过 `http://<服务器公网IP>:8080` 访问。
>
> **硬性约定：服务器 80 端口已被其他网站（论坛）占用，本项目只使用 8080 端口，绝不占用、修改或重载 80 端口上的任何站点配置。**
> 本文档与仓库所有脚本均不含真实密码或 API Key，请只在服务器的 `.env` 中填写生产配置（`.env` 已被 git 忽略）。

---

## 0. 准备清单

| 项目 | 要求 |
| --- | --- |
| 服务器 | 阿里云 ECS（Ubuntu 20.04+/Debian 11+ 或 Alibaba Cloud Linux/CentOS 7+），建议 ≥ 2 核 4 GB 内存、≥ 20 GB 磁盘（MySQL + 两个构建镜像需要空间） |
| 公网端口 | 安全组放行 **TCP 8080**（入方向），不要改动 80 端口相关规则 |
| 代码获取 | ① 服务器 `git clone` 仓库；② 或 FinalShell 把项目打包上传（二选一） |
| 大模型 Key | 一个可用的 OpenAI 兼容 `LLM_API_KEY`（如阿里云百炼 DashScope），**不要**写进仓库 |
| 操作工具 | FinalShell（SSH 连接服务器，内置文件管理可上传/下载） |

> 说明：本地开发用 Windows Docker Desktop 验证，服务器用 Linux Docker Engine，两者使用同一份 `docker-compose.yml`，端口映射固定 `8080:80`。

---

## 1. 安装 Docker 与 Docker Compose

SSH 登录服务器后，先确认系统版本：

```bash
cat /etc/os-release
docker --version 2>/dev/null || echo "Docker 未安装"
docker compose version 2>/dev/null || echo "Compose 插件未安装"
```

### 1.1 Ubuntu / Debian

```bash
# 1) 安装基础工具与 Docker 官方源
sudo apt-get update
sudo apt-get install -y ca-certificates curl gnupg
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
sudo chmod a+r /etc/apt/keyrings/docker.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

# 2) 安装 Docker Engine 与 Compose 插件
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

# 3) 启动并设为开机自启
sudo systemctl enable --now docker

# 4) 当前用户加入 docker 组（重新登录 SSH 后生效）
sudo usermod -aG docker "$USER"
```

> 国内服务器如果访问 Docker 官方源较慢，可使用阿里云镜像源（如 `mirrors.aliyun.com/docker-ce/linux/ubuntu`），按阿里云“容器镜像服务 → 镜像工具 → 安装 Docker”文档操作即可。

### 1.2 Alibaba Cloud Linux / CentOS 7+

```bash
# 安装 Docker（阿里云自带 docker-ce 源通常已配置；否则先按阿里云文档添加）
sudo yum install -y yum-utils
sudo yum-config-manager --add-repo https://mirrors.aliyun.com/docker-ce/linux/centos/docker-ce.repo
sudo yum install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"
```

### 1.3 验证 Docker 可用

```bash
# 重新登录 SSH 后执行（或使用 sudo docker ...）
docker version
docker compose version
docker run --rm hello-world
```

> 如果 `docker` 命令提示 permission denied，退出 FinalShell 重新连接即可（docker 组生效），或临时加 `sudo`。

---

## 2. 拉取 / 上传代码

### 方式 A：服务器 git clone（推荐）

```bash
sudo mkdir -p /opt && sudo chown "$USER":"$USER" /opt
cd /opt
git clone <你的仓库地址> campus-trip-planner
cd campus-trip-planner
git checkout v1.0-release   # 或 master
```

### 方式 B：FinalShell 上传

1. 在本地电脑进入项目根目录，打包（**排除** `node_modules`、`.venv`、`.git`、`backend/.env`、`backend/logs`、`backend/.chroma`、`frontend/dist`、`__pycache__`）。例如用 Git Bash：
   ```bash
   git archive --format=zip --output=campus-trip-planner.zip HEAD
   ```
2. 用 FinalShell 文件管理把 zip 上传到服务器 `/opt/`。
3. 在服务器解压：
   ```bash
   cd /opt
   unzip campus-trip-planner.zip -d campus-trip-planner
   cd campus-trip-planner
   ```

> 无论哪种方式，代码目录中**不应**包含 `backend/.env`、真实密钥或数据库密码。生产配置只在下一步的根目录 `.env` 中填写。

---

## 3. 配置生产环境变量（`cp .env.example .env`）

```bash
cd /opt/campus-trip-planner
cp .env.example .env
vi .env
```

至少填写以下项（其余可按需调整）：

| 变量 | 说明 | 示例 |
| --- | --- | --- |
| `MYSQL_ROOT_PASSWORD` | MySQL root 强密码（仅容器内部使用，不对宿主机暴露 3306） | 随机 24 位以上字母数字，避免 `@ : / ? & #` |
| `MYSQL_PASSWORD` | 应用账号 `campus` 的强密码 | 随机 24 位以上字母数字 |
| `MYSQL_DATABASE` | 数据库名，保持 `campus_trip` | `campus_trip` |
| `MYSQL_USER` | 应用账号，保持 `campus` | `campus` |
| `LLM_API_KEY` | 大模型 API Key（必填） | `<你的 DashScope Key>` |
| `LLM_BASE_URL` | OpenAI 兼容地址 | `https://dashscope.aliyuncs.com/compatible-mode/v1` |
| `LLM_MODEL` | 模型名（当前验证可用 `qwen3.7-max`） | `qwen3.7-max` |
| `LLM_ENABLE_THINKING` | 关闭思考可显著降低延迟 | `false` |
| `EMBEDDING_API_KEY` | 可选；留空自动降级本地混合检索 | 可留空 |
| `APP_API_KEY` | 可选访问门槛；留空不启用 `X-API-Key` 校验 | 可留空 |
| `RATE_LIMIT_PER_MINUTE` | 每 IP 每分钟请求上限 | `30` |

保存后确认敏感文件权限：

```bash
chmod 600 .env
grep -E '^(LLM_API_KEY|MYSQL_ROOT_PASSWORD|MYSQL_PASSWORD)=' .env | sed 's/=.*/=<已填写>/'   # 仅自查是否已填，不打印明文
```

> ⚠️ `.env` 已被 `.gitignore` 忽略，不要 `git add -f .env`，也不要把其中的值复制到文档、截图或聊天记录。
> 若启用 `APP_API_KEY`，前端构建需要同样的 `VITE_API_KEY`（写入 `.env` 后重新 `docker compose up -d --build`）；纯静态前端的 Key 对访问者可见，只适合作为轻量门槛。

---

## 4. 启动、日志与健康检查

### 4.1 一键脚本（推荐）

```bash
cd /opt/campus-trip-planner
bash deploy/deploy.sh
```

脚本会依次：检查 Docker/.env → 检查 8080 是否被其他进程占用 → `docker compose up -d --build` → 轮询 `http://127.0.0.1:8080/api/health` → 输出容器状态与公网访问提示。**不会触碰 80 端口或现有论坛配置。**

### 4.2 手动命令（等效）

```bash
cd /opt/campus-trip-planner

# 构建并后台启动（首次构建需数分钟：拉取 mysql:8 / python:3.11-slim / node:22-alpine / nginx:1.27-alpine 并安装依赖）
docker compose up -d --build

# 查看容器状态（db / backend / frontend 都应为 healthy；frontend 端口应为 0.0.0.0:8080->80/tcp）
docker compose ps

# 查看日志（-f 实时跟踪）
docker compose logs -f --tail=100 backend
docker compose logs -f --tail=100 frontend
docker compose logs -f --tail=100 db

# 健康检查（服务器本机）
curl -s http://127.0.0.1:8080/api/health
# 期望返回：{"status":"ok","db":"ok","version":"0.3.0"}
```

### 4.3 常用运维命令

```bash
docker compose restart backend          # 重启后端
docker compose up -d --build            # 更新代码后重新构建并启动
docker compose down                     # 停止并删除容器（保留 mysql_data 数据卷）
docker compose down -v                  # 危险：连同数据库数据卷一起删除，慎用
docker compose exec backend sh          # 进入后端容器
docker compose exec db sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -uroot "$MYSQL_DATABASE" -e "SHOW TABLES;"'
```

---

## 5. 阿里云安全组放行 TCP 8080

控制台路径：**云服务器 ECS → 实例 → 安全组 → 配置规则 → 入方向 → 手动添加**

| 项目 | 值 |
| --- | --- |
| 授权策略 | 允许 |
| 优先级 | 1（或按需） |
| 协议类型 | 自定义 TCP |
| 端口范围 | **8080/8080** |
| 授权对象 | `0.0.0.0/0`（对公网开放；仅自己访问可填本机公网 IP/32） |
| 描述 | `campus-trip-planner 8080` |

> 不要修改或删除已有的 80 端口相关规则，避免影响论坛站点。若使用轻量应用服务器，则在「轻量应用服务器 → 防火墙」中放行 TCP 8080。

---

## 6. Linux 系统防火墙放行 8080

### 6.1 Ubuntu（ufw）

```bash
sudo ufw status                      # 查看状态
sudo ufw allow 8080/tcp              # 仅放行 8080，不动 80
sudo ufw reload 2>/dev/null || true
sudo ufw status numbered
```

### 6.2 CentOS / Alibaba Cloud Linux（firewalld）

```bash
sudo firewall-cmd --state
sudo firewall-cmd --permanent --add-port=8080/tcp
sudo firewall-cmd --reload
sudo firewall-cmd --list-ports
```

> 如果 `firewalld` 未运行或 `ufw` 状态为 inactive，则系统防火墙未拦截，只需保证安全组已放行 8080。
> 再次提醒：**不要**执行 `firewall-cmd --add-service=http` 或修改 80 端口规则，不要重启/重载现有论坛的 Nginx/Apache 配置。

---

## 7. 访问验证

1. 服务器本机：
   ```bash
   curl -s http://127.0.0.1:8080/api/health
   curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8080/        # 期望 200
   curl -s http://127.0.0.1:8080/api/v1/cities                           # 期望返回 8 个城市
   ```
2. 浏览器打开：**`http://<服务器公网IP>:8080`**
   - 看到浅色简洁的「大学生穷游旅行规划助手」页面即成功；
   - 点击「合肥2天学生穷游」→ 等待生成（约 10–60 秒）→ 结果区出现行程总览与时间轴；
   - 右上角「历史行程」可查看 / 继续修改 / 删除；
   - 三 Tab：行程总览与时间轴 / 景点美食速查 / 行程修改。
3. 可选：在本地项目目录对线上服务跑评测（需本机有 `backend/.venv` 与可访问的 `LLM_API_KEY` 供「无 Key」临时实例对照）：
   ```bash
   backend/.venv/Scripts/python.exe eval/run_eval.py --base-url http://<服务器公网IP>:8080 --db-mode docker
   ```
   > 容器评测时 `--db-mode docker` 需要在服务器上执行（脚本会调用 `docker compose exec db` 审计 `chat_logs`），因此推荐直接在服务器上用项目 `.venv` 或任意 Python 环境跑，或按 `eval/report.md` 中的本地容器评测记录验收。

---

## 8. 故障排查

| 现象 | 排查命令 | 处理 |
| --- | --- | --- |
| **8080 被占用**，`deploy.sh` 提示端口冲突或 `Bind for 0.0.0.0:8080 failed` | `sudo ss -ltnp \| grep ':8080 '` | 找到占用进程 PID，确认不是重要服务后 `sudo kill <PID>`；或停止旧的同名容器 `docker compose down`。**不要**改成 80 端口，也不要停掉 80 上的论坛站点。 |
| **MySQL 未 healthy**：`docker compose ps` 显示 `db` 为 `starting`/`unhealthy`，后端日志报连接失败 | `docker compose logs --tail=100 db`；`docker compose ps` | ① 首次启动 MySQL 初始化需要 30–60 秒，稍等再看；② 检查 `.env` 中 `MYSQL_ROOT_PASSWORD`、`MYSQL_PASSWORD` 是否为空或含 `@ : / ? & #` 等 URL 保留字符（建议只使用字母数字）；③ 若修改过 `.env` 密码但旧数据卷已用旧密码初始化，需要重置数据卷（会清空历史数据）：`docker compose down -v && docker compose up -d --build`；④ 磁盘不足：`df -h`。 |
| **环境变量未生效**：改了 `.env` 但接口仍返回旧 Key/旧 APP_API_KEY | `docker compose config \| grep -E 'LLM_MODEL\|APP_API_KEY\|RATE_LIMIT'`；`docker compose exec backend env \| grep -E 'LLM\|MYSQL_URL'`（不要打印完整密钥） | 修改 `.env` 后需要重建容器：`docker compose up -d --force-recreate`；若改了 `VITE_API_KEY` 等构建参数，需要 `docker compose build --no-cache frontend && docker compose up -d`。`MYSQL_ROOT_PASSWORD` 只在首次初始化数据卷时生效。 |
| **接口 401**：提示「未配置 LLM_API_KEY」或 `X-API-Key` 错误 | `docker compose exec backend python -c "import os;print(bool(os.getenv('LLM_API_KEY')), bool(os.getenv('APP_API_KEY')))"` | ① `LLM_API_KEY` 为空/错误：填写 `.env` 后 `docker compose up -d --force-recreate`；② 配置了 `APP_API_KEY`：前端需要同时配置 `VITE_API_KEY` 并重新构建，或用 `curl -H 'X-API-Key: <值>'` 访问；`/api/health` 不受影响。 |
| **页面能打开但接口 502 / 请求超时** | `docker compose ps`；`docker compose logs --tail=80 backend`；`curl -s http://127.0.0.1:8080/api/health` | 后端未 healthy 或仍在启动（等 30 秒）；模型响应慢时 Nginx 读超时已放宽到 180 秒；检查服务器能否访问 `LLM_BASE_URL`（`curl -I https://dashscope.aliyuncs.com`）。 |
| **CORS 报错 / 前端写死 localhost** | 浏览器 F12 Console / Network | 本项目前端只请求相对路径 `/api`（由 Nginx 反代到 `backend:8000`），正常同源访问不会跨域；如额外配置了域名反代（`deploy/nginx-ecs.conf`），把域名加入 `.env` 的 `CORS_ORIGINS`（逗号分隔）并 `docker compose up -d --force-recreate`。 |
| **端口映射不是 8080** | `docker compose ps` / `docker port <frontend容器>` | 确认没有手动改 `docker-compose.yml` 的 `ports: ["8080:80"]`；确认没运行旧的 `docker run -p 80:80` 容器（`docker ps -a`）。 |
| **80 端口论坛站点异常** | 本项目不监听/不修改 80 | 检查是否误装了 `deploy/nginx-ecs.conf`（其只监听 443，且默认不启用）；本项目的 `deploy.sh` 与 `docker compose` 都不会操作宿主机的 Nginx。 |
| **构建失败 / 拉镜像超时** | `docker compose build --progress=plain backend` | 检查服务器到 Docker Hub / 镜像源的网络；可在 `/etc/docker/daemon.json` 配置 `registry-mirrors` 后 `sudo systemctl restart docker` 重试（只影响 Docker，不影响 80 上的站点）。 |
| **首次打开 404（SPA 路由）** | `docker compose logs frontend` | 确认 `frontend/nginx.conf` 的 `try_files $uri $uri/ /index.html;` 生效（镜像内已复制到 `/etc/nginx/conf.d/default.conf`）；重新 `docker compose up -d --build frontend`。 |

---

## 9. 数据备份与升级

```bash
# 备份数据库（导出的 sql 落在当前目录，注意妥善保管，不要提交到 Git）
docker compose exec -T db sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysqldump -uroot --single-transaction "$MYSQL_DATABASE"' > backup_$(date +%Y%m%d_%H%M%S).sql

# 更新代码后重新部署（数据卷保留）
cd /opt/campus-trip-planner
git pull --ff-only
bash deploy/deploy.sh
```

- 数据持久化在 Docker 命名卷（`mysql_data`、`backend_logs`、`chroma_data`），`docker compose down` 不会删除；只有 `down -v` 才会清空。
- 日志位于 `backend_logs` 卷（容器内 `/app/backend/logs/app.log`，轮转 5 MB × 3）：`docker compose logs backend` 或 `docker compose cp backend:/app/backend/logs/app.log ./app.log`。

---

## 10. 上线前检查清单

- [ ] 服务器 80 端口上的论坛站点保持原样，未被修改或重启
- [ ] `.env` 已填写强密码与真实 `LLM_API_KEY`，权限 600，未提交 Git
- [ ] 阿里云安全组入方向允许 TCP `8080/8080`
- [ ] 系统防火墙（ufw / firewalld）放行 `8080/tcp`（如启用）
- [ ] `docker compose ps`：`db`、`backend`、`frontend` 均为 `healthy`；`frontend` 端口为 `0.0.0.0:8080->80/tcp`
- [ ] `curl http://127.0.0.1:8080/api/health` 返回 `{"status":"ok","db":"ok",...}`
- [ ] 浏览器 `http://<公网IP>:8080` 能打开浅色界面，生成 / 速查 / 修改 / 历史查看删除均正常
