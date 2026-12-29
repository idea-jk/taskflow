#!/usr/bin/env bash
# 在目标机上部署 TaskFlow 二进制（随源码目录一起分发，可重命名为 deploy.sh）
set -euo pipefail

INSTALL_DIR="${INSTALL_DIR:-/opt/taskflow}"
PORT="${PORT:-8080}"

echo "==> 安装目录：$INSTALL_DIR"
if [ "$(id -u)" -ne 0 ]; then
  echo "请使用 sudo 或 root 运行本脚本"; exit 1
fi

SRC="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$INSTALL_DIR/data/certs" "$INSTALL_DIR/data/uploads" "$INSTALL_DIR/data/backups" "$INSTALL_DIR/conf"

# 复制 onedir 目录版（taskflow/ 内含主程序与 _internal/；若从发行目录内直接运行则跳过）
if [ "$SRC" != "$INSTALL_DIR" ]; then
  APP_SRC="$SRC/taskflow"
  [ -d "$APP_SRC" ] || APP_SRC="$SRC"
  rm -rf "$INSTALL_DIR/_internal"
  cp -r "$APP_SRC/." "$INSTALL_DIR/"
fi
chmod +x "$INSTALL_DIR/taskflow"

# 首次部署生成配置文件（不覆盖已有；提供 TOML 模板，兼容老 conf.ini）
if [ ! -f "$INSTALL_DIR/conf/conf.toml" ] && [ ! -f "$INSTALL_DIR/data/conf.ini" ]; then
  if [ -f "$SRC/taskflow/conf/conf.toml" ]; then
    cp "$SRC/taskflow/conf/conf.toml" "$INSTALL_DIR/conf/conf.toml"
  elif [ -f "$SRC/conf/conf.toml" ]; then
    cp "$SRC/conf/conf.toml" "$INSTALL_DIR/conf/conf.toml"
  fi
fi
# 准备 systemd 单元模板
if [ -f "$SRC/taskflow.service" ]; then
  cp -f "$SRC/taskflow.service" "$INSTALL_DIR/taskflow.service"
fi

# 生成/更新 systemd 单元（按实际安装目录与端口替换路径）
if [ -f "$INSTALL_DIR/taskflow.service" ]; then
  sed -e "s#/opt/taskflow#$INSTALL_DIR#g" -e "s#-port 8080#-port $PORT#g" \
    "$INSTALL_DIR/taskflow.service" > /etc/systemd/system/taskflow.service
  systemctl daemon-reload
  systemctl enable taskflow
  systemctl restart taskflow
  echo "==> 部署完成，服务状态："
  systemctl status taskflow --no-pager -l || true
else
  echo "==> 未找到 taskflow.service，已复制程序与配置，请手动配置启动方式"
fi
echo "浏览器访问 http://服务器IP:$PORT"
