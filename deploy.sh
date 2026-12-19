#!/usr/bin/env bash
# ============================================================
# TraeSolo 一键更新部署脚本（Linux，host 模式）
#
# 功能：
#   1. git pull 拉取最新代码
#   2. 重新部署后端 Docker（model-api + rq-worker）
#   3. 重新部署前端 Docker（frontend）
#
# 用法：
#   chmod +x deploy.sh
#   ./deploy.sh
#
# 说明：
#   - 使用 docker-compose.host.yml（MariaDB/Redis 在宿主机）
#   - 后端代码以 volume 挂载 ./backend，重建容器即生效；
#     加 --build 兼容依赖（requirements.txt/Dockerfile）变更
#   - 前端必须 --build（npm build 在镜像构建阶段完成）
# ============================================================
set -euo pipefail

# 切到脚本所在目录（项目根目录）
cd "$(dirname "$0")"

COMPOSE_FILE="docker-compose.host.yml"
ENV_FILE=".env"
SERVICES="model-api rq-worker frontend"

echo "==> [1/3] 拉取最新代码"
if ! git pull --ff-only; then
    echo "!! git pull 失败（存在本地改动或网络问题）" >&2
    echo "   可执行: git stash && ./deploy.sh  或手动解决冲突后重试" >&2
    exit 1
fi

if [[ ! -f "$ENV_FILE" ]]; then
    echo "!! 缺少 $ENV_FILE（含 DATABASE_URL/ADMIN_PASSWORD 等），先按 .env.production.example 配置" >&2
    exit 1
fi

echo "==> [2/3] 重新部署后端 + 前端容器（build + force-recreate）"
docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" up -d --build --force-recreate $SERVICES

echo "==> [3/3] 健康检查（等待后端就绪，最多 120s）"
ok=0
for i in $(seq 1 24); do
    if curl -fsS -o /dev/null --max-time 5 http://127.0.0.1:8000/api/v1/health/live; then
        ok=1
        break
    fi
    sleep 5
done

echo ""
echo "---- 容器状态 ----"
docker ps --format '{{.Names}}\t{{.Status}}'

if [[ "$ok" -eq 1 ]]; then
    echo ""
    echo "✅ 部署完成：API 健康检查通过（http://127.0.0.1:8000，前端 http://127.0.0.1:5173）"
else
    echo ""
    echo "⚠️ 后端健康检查未通过，请排查：" >&2
    echo "   docker logs --tail 80 football-model-api" >&2
    exit 1
fi
