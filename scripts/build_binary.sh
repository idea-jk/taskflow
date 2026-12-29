#!/usr/bin/env bash
# TaskFlow 单文件二进制构建脚本（目标环境：Ubuntu/Debian，x86_64 或 arm64）
# 产物架构与构建机 CPU 架构一致：x86_64 构建即 x86_64，arm64 构建即 arm64。
# 产物：dist_release/taskflow-single/ —— 二进制 taskflow（前端已内嵌）+ conf/conf.toml + README.txt
# 运行：把整个目录拷到目标机，执行  ./taskflow -c conf/conf.toml
set -euo pipefail

cd "$(dirname "$0")/.."
SRC_DIR="$(pwd)"
BUILD_DIR="$SRC_DIR/.build_venv"
OUT_DIR="$SRC_DIR/dist_release/taskflow-single"

# 自动识别构建机架构，用于 README 文案标注（区分 x86_64 / arm64）
ARCH_RAW="$(uname -m)"
case "$ARCH_RAW" in
  x86_64|amd64)  ARCH_LABEL="x86_64" ;;
  aarch64|arm64) ARCH_LABEL="arm64" ;;
  *)             ARCH_LABEL="$ARCH_RAW" ;;
esac

echo "==> [1/5] 准备构建虚拟环境"
if [ ! -x "$BUILD_DIR/bin/python" ]; then
  python3 -m venv "$BUILD_DIR"
fi
PY="$BUILD_DIR/bin/python"

echo "==> [2/5] 安装依赖与 PyInstaller"
"$PY" -m pip install --upgrade pip -q
"$PY" -m pip install -q -r requirements.txt
"$PY" -m pip install -q PyInstaller

echo "==> [3/5] PyInstaller 打包（web 已内嵌，单文件 onefile）"
rm -rf build dist
"$PY" -m PyInstaller --clean --noconfirm scripts/taskflow.spec

echo "==> [4/5] 组装单文件发行目录"
rm -rf "$OUT_DIR"
mkdir -p "$OUT_DIR/conf"
cp dist/taskflow "$OUT_DIR/taskflow"
chmod +x "$OUT_DIR/taskflow"

# 开箱即用的 TOML 配置：默认 HTTP（无证书也能直接跑），数据落在同目录 data/
cat > "$OUT_DIR/conf/conf.toml" <<'EOF'
# TaskFlow 配置文件（TOML 格式，与 taskflow 放在同一目录层级即可）
# 启动命令：./taskflow -c conf/conf.toml

[server]
# 服务端口
port = 8080
# 本地单文件运行默认 HTTP；如需 HTTPS 改为 true 并在 data/certs 放置证书
https = false

[cert]
# 证书目录与名称（放置 {名称}.crt 与 {名称}.key）
cert_dir = "data/certs"
cert_name = ""

[storage]
# 上传附件目录
upload_dir = "data/uploads"
# 数据库文件
db_path = "data/data.db"
# 备份目录（服务端自动备份包存放处）
backup_dir = "data/backups"

[log]
# 日志目录（运行日志存放处，默认 data/log）
log_dir = "data/log"
# 单个日志文件最大大小，超过后自动轮转；支持 5MB / 500KB / 字节数，默认 5MB
log_max_bytes = "5MB"
# 最多保留的日志文件个数（含当前文件；超出后自动删除最旧的），默认 6
log_max_files = 6
EOF

cat > "$OUT_DIR/README.txt" <<EOF
TaskFlow 单文件版（Linux ${ARCH_LABEL} 构建）
====================================================
目录内容：
  taskflow         主程序（单文件二进制，前端已内嵌，约 40MB）
  conf/conf.toml   配置文件（TOML 格式：端口 / 数据目录 / HTTPS）
  README.txt       本说明

【启动】在本目录执行：
  ./taskflow -c conf/conf.toml
  浏览器访问 http://服务器IP:8080
  首个注册的用户自动成为管理员。

【说明】
  - web 前端已内嵌进二进制，无需额外 web/ 目录。
  - data/ 数据目录（数据库/附件/备份/证书）在首次启动时自动创建于本目录。
  - -c 指定配置文件路径（相对路径相对程序根目录，也支持绝对路径）。
  - 旧版扁平格式的 conf.ini 仍可直接使用，无需改动。

【常用参数】
  -c conf/conf.toml  指定配置文件（默认 conf/conf.toml）
  -port 8080         覆盖配置里的端口
  -https false       强制 HTTP（无证书时务必 false）
  -db /path/db.db    覆盖数据库路径
  -uploads /path/up  覆盖附件目录
  -backups /path/bk  覆盖备份目录

【日志】
  运行日志自动写入 data/log/taskflow.log，按大小轮转，无需手动重定向：
  - log_max_bytes：单文件最大大小（支持 5MB / 500KB / 字节数，默认 5MB）
  - log_max_files：最多保留的日志文件个数（含当前，默认 6）
  在 conf/conf.toml 的 [log] 段调整即可生效。

【后台运行】
  nohup ./taskflow -c conf/conf.toml >/dev/null 2>&1 &
  # 或配合 systemd / supervisor 管理进程

【升级】停止进程后，仅替换 taskflow 文件，data/ 与 conf/conf.toml 保持不动。
EOF

echo "==> [5/5] 完成"
echo "发行目录：$OUT_DIR"
du -sh "$OUT_DIR/taskflow" 2>/dev/null || true
ls -la "$OUT_DIR"
