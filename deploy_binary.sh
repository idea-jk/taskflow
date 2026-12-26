#!/usr/bin/env bash
# 在目标机上部署 TaskFlow 二进制（随发行目录一起分发，重命名为 deploy.sh）
set -euo pipefail

INSTALL_DIR="${INSTALL_DIR:-/opt/taskflow}"
PORT="${PORT:-8080}"

echo "==> 安装目录：$INSTALL_DIR"
if [ "$(id -u)" -ne 0 ]; then
  echo "请使用 sudo 或 root 运行本脚本"; exit 1
fi

mkdir -p "$INSTALL_DIR/data/certs" "$INSTALL_DIR/data/uploads" "$INSTALL_DIR/data/backups"

# 复制程序文件（若从发行目录内直接运行，cp 到自身会报错，做个判断）
SRC="$(cd "$(dirname "$0")" && pwd)"
if [ "$SRC" != "$INSTALL_DIR" ]; then
  cp -f "$SRC/taskflow" "$INSTALL_DIR/taskflow"
  rm -rf "$INSTALL_DIR/web"
  cp -r "$SRC/web" "$INSTALL_DIR/web"
fi
chmod +x "$INSTALL_DIR/taskflow"

# 首次部署生成配置文件（不覆盖已有）
if [ ! -f "$INSTALL_DIR/data/conf.ini" ]; then
  cp "$INSTALL_DIR/conf.ini.example" "$INSTALL_DIR/data/conf.ini"
fi

# 生成/更新 systemd 单元（按实际安装目录与端口替换路径）
sed -e "s#/opt/taskflow#$INSTALL_DIR#g" -e "s#-port 8080#-port $PORT#g" \
  "$INSTALL_DIR/taskflow.service" > /etc/systemd/system/taskflow.service
systemctl daemon-reload
systemctl enable taskflow
systemctl restart taskflow

echo "==> 部署完成，服务状态："
systemctl status taskflow --no-pager -l || true
echo "浏览器访问 http://服务器IP:$PORT"
