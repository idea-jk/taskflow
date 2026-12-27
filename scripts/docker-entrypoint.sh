#!/bin/sh
# TaskFlow 容器入口：把环境变量转成 app/main.py 的命令行参数。
# 所有路径统一指向 /app/data（由 docker-compose 挂载为持久卷），升级容器不丢数据。
set -e

DATA_DIR="/app/data"
mkdir -p "$DATA_DIR/certs" "$DATA_DIR/uploads" "$DATA_DIR/backups"

# 首次启动时，若数据卷里没有配置文件，从镜像内的 TOML 模板复制一份
# 老卷里已有 conf.ini 时保持不动（config.load_config 自动兼容旧扁平格式）
if [ ! -f "$DATA_DIR/conf.toml" ] && [ ! -f "$DATA_DIR/conf.ini" ] && [ -f "/app/conf/conf.toml" ]; then
  cp /app/conf/conf.toml "$DATA_DIR/conf.toml"
fi
CONF_FILE="$DATA_DIR/conf.toml"
if [ ! -f "$CONF_FILE" ] && [ -f "$DATA_DIR/conf.ini" ]; then
  CONF_FILE="$DATA_DIR/conf.ini"
fi

PORT="${TF_PORT:-8080}"
HTTPS="${TF_HTTPS:-false}"

echo "[entrypoint] TaskFlow 启动 port=$PORT https=$HTTPS conf=$CONF_FILE data=$DATA_DIR"

exec python app/main.py \
  -conf "$CONF_FILE" \
  -port "$PORT" \
  -db "$DATA_DIR/data.db" \
  -uploads "$DATA_DIR/uploads" \
  -backups "$DATA_DIR/backups" \
  -certs "$DATA_DIR/certs" \
  -https "$HTTPS"
