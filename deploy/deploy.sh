#!/usr/bin/env bash
# =============================================================================
# 大学生穷游旅行规划助手 · 阿里云 ECS 一键部署脚本（MVP-3）
#
# 约定：
#   - 对外只使用宿主机 8080 端口（frontend 映射 8080:80），绝不占用或修改 80 端口；
#   - 本脚本不会改动系统上已有的 Nginx / 论坛等任何站点配置；
#   - 不包含任何真实密码或 API Key，所有敏感配置来自项目根目录 .env（不提交）。
#
# 用法（在服务器上进入项目根目录后执行）：
#   bash deploy/deploy.sh
# =============================================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

RED='\033[31m'; GREEN='\033[32m'; YELLOW='\033[33m'; NC='\033[0m'
info()  { printf "${GREEN}[INFO]${NC} %s\n" "$*"; }
warn()  { printf "${YELLOW}[WARN]${NC} %s\n" "$*"; }
fail()  { printf "${RED}[ERROR]${NC} %s\n" "$*" >&2; exit 1; }

# ---------- 1. 基础检查 ----------
command -v docker >/dev/null 2>&1 || fail "未安装 Docker。请先参考 deploy/README_部署.md 安装 Docker Engine。"
if docker compose version >/dev/null 2>&1; then
  COMPOSE=(docker compose)
elif command -v docker-compose >/dev/null 2>&1; then
  COMPOSE=(docker-compose)
else
  fail "未找到 Docker Compose。请安装 docker compose 插件（或 docker-compose）。"
fi

if ! docker info >/dev/null 2>&1; then
  fail "Docker 守护进程未运行。请执行：sudo systemctl enable --now docker（并确认当前用户在 docker 组）"
fi

[ -f "$ROOT_DIR/docker-compose.yml" ] || fail "未在 $ROOT_DIR 找到 docker-compose.yml，请在完整项目目录中执行本脚本。"

# ---------- 2. 环境变量检查（缺失则中止，不打印任何值） ----------
if [ ! -f "$ROOT_DIR/.env" ]; then
  cp "$ROOT_DIR/.env.example" "$ROOT_DIR/.env"
  fail "已从 .env.example 生成 .env，请先填写真实配置后再重新执行：vi $ROOT_DIR/.env（至少填写 LLM_API_KEY、MYSQL_ROOT_PASSWORD、MYSQL_PASSWORD）"
fi

missing_vars=()
while IFS= read -r line; do
  key="${line%%=*}"
  val="${line#*=}"
  case "$val" in
    *"<YOUR_"*|"") missing_vars+=("$key") ;;
  esac
done < <(grep -E '^(LLM_API_KEY|MYSQL_ROOT_PASSWORD|MYSQL_PASSWORD|MYSQL_USER|MYSQL_DATABASE)=' "$ROOT_DIR/.env" || true)
if [ "${#missing_vars[@]}" -gt 0 ]; then
  fail ".env 中以下配置尚未填写：${missing_vars[*]}。请编辑 .env 后重试（不要提交 .env）。"
fi

# ---------- 3. 检查 8080 端口是否被其他程序占用（绝不触碰 80 端口） ----------
if command -v ss >/dev/null 2>&1; then
  if ss -ltn 2>/dev/null | awk '{print $4}' | grep -Eq '[:.]8080$'; then
    if ! docker ps --format '{{.Names}} {{.Ports}}' 2>/dev/null | grep -q '0.0.0.0:8080->80/tcp'; then
      warn "8080 端口当前被其他进程占用，部署可能失败。请排查：ss -ltnp | grep ':8080 '"
      ss -ltnp 2>/dev/null | grep ':8080 ' || true
      fail "请先释放 8080 端口（不要修改监听 80 端口的论坛站点）。"
    fi
  fi
fi

# ---------- 4. 构建并启动 ----------
info "开始构建并启动容器（首次构建需要数分钟）…"
"${COMPOSE[@]}" up -d --build

# ---------- 5. 等待健康检查 ----------
info "等待服务就绪（docker compose ps 中 db / backend / frontend 应为 healthy）…"
HEALTH_URL="http://127.0.0.1:8080/api/health"
ok=0
for i in $(seq 1 60); do
  body="$(curl -fsS --max-time 3 "$HEALTH_URL" 2>/dev/null || true)"
  if printf '%s' "$body" | grep -q '"status":"ok"'; then
    ok=1
    info "健康检查通过：$body"
    break
  fi
  sleep 2
done

echo "---------------------------------------------"
"${COMPOSE[@]}" ps
echo "---------------------------------------------"

if [ "$ok" -ne 1 ]; then
  warn "180 秒内健康检查未通过，最近日志如下："
  "${COMPOSE[@]}" logs --tail=40 backend db || true
  fail "部署未通过健康检查。请根据上方日志排查（常见原因见 deploy/README_部署.md「故障排查」）。"
fi

info "部署完成！本机访问验证：curl $HEALTH_URL"
PUBLIC_IP="$(curl -fsS --max-time 3 http://100.100.100.200/latest/meta-data/eipv4 2>/dev/null || true)"
if [ -n "$PUBLIC_IP" ]; then
  info "公网访问地址：http://${PUBLIC_IP}:8080 （需已在阿里云安全组放行 TCP 8080）"
else
  info "公网访问地址：http://<你的服务器公网IP>:8080 （需已在阿里云安全组放行 TCP 8080）"
fi
info "提示：本脚本只使用 8080 端口，未改动系统 80 端口上的任何站点。"
