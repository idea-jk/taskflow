#!/bin/sh
# TaskFlow 容器入口：把环境变量转成 main.py 的命令行参数。
# 所有路径统一指向 /app/data（由 docker-compose 挂载为持久卷），升级容器不丢数据。
set -e

DATA_DIR="/app/data"
mkdir -p "$DATA_DIR/certs" "$DATA_DIR/uploads" "$DATA_DIR/backups"

# 首次启动时，若数据卷里没有 conf.ini，从镜像内的模板复制一份
if [ ! -f "$DATA_DIR/conf.ini" ] && [ -f "/app/conf.ini" ]; then
  cp /app/conf.ini "$DATA_DIR/conf.ini"
fi

PORT="${TF_PORT:-8080}"
HTTPS="${TF_HTTPS:-false}"

echo "[entrypoint] TaskFlow 启动 port=$PORT https=$HTTPS data=$DATA_DIR"

exec python main.py \
  -conf "$DATA_DIR/conf.ini" \
  -port "$PORT" \
  -db "$DATA_DIR/data.db" \
  -uploads "$DATA_DIR/uploads" \
  -backups "$DATA_DIR/backups" \
  -certs "$DATA_DIR/certs" \
  -https "$HTTPS"
