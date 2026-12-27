# TaskFlow 部署指南

同一套代码，提供两种部署方式。数据目录统一外置（数据库、附件、备份、证书、配置都在 `data/`），升级只替换程序，不碰数据。

> 已在 Ubuntu 22.04 / x86_64 环境实测两种方式：容器可构建启动、健康检查通过、重启不丢数据；二进制可从任意目录启动、正确加载外置 `web/` 与 `data/`、注册登录正常。

---

## 方式一：Docker Compose（推荐）

适合有 Docker 的服务器，一键启停、自动重启、易升级。

### 1. 准备文件

把整个 `taskflow` 目录放到服务器，例如 `/opt/taskflow`：

```bash
cd /opt/taskflow
cp .env.example .env
```

编辑 `.env`：

```ini
TF_PORT=8080          # 浏览器访问端口
TF_HTTPS=false        # 默认 false，HTTPS 交给前置 Nginx
TZ=Asia/Shanghai
```

### 2. 启动

```bash
docker compose up -d --build
```

首次启动会在宿主机 `./data/` 生成 `conf.toml`、数据库和目录结构。

### 3. 访问

浏览器打开 `http://服务器IP:8080`，首个注册的用户自动成为管理员。

### 4. 常用操作

```bash
docker compose ps                 # 查看状态（含 health 列）
docker compose logs -f taskflow   # 查看日志
docker compose restart            # 重启
docker compose down               # 停止（数据保留在 ./data）
```

数据持久化：宿主机 `./data` 挂载到容器 `/app/data`，`docker compose down` 不会删数据；只有手动删除 `./data` 才会清空。

### 5. 升级

```bash
docker compose down
# 替换程序文件（*.py、web/、Dockerfile 等），保留 ./data
docker compose up -d --build
```

---

## 方式二：Linux 单文件二进制（Ubuntu/Debian x86_64）

适合没有 Docker 的内网/离线机器。**前端已内嵌进二进制，真正单文件运行**——拷走 `taskflow` 一个文件即可启动，不需要外置 `web/`。

### 1. 构建（在构建机上）

构建机需 Ubuntu/Debian x86_64、Python3（系统自带、支持共享库）、网络（装依赖）。构建脚本自动建 venv、装依赖与 PyInstaller、打包并组装发行目录。

```bash
cd /opt/taskflow
chmod +x scripts/build_binary.sh
./scripts/build_binary.sh
```

产物在 `dist_release/taskflow-single/`，结构（只有 3 项）：

```
taskflow-single/
├── taskflow     # 单文件二进制（前端已内嵌，约 40MB）
├── conf/        # 开箱即用的 TOML 配置（conf/conf.toml，默认 HTTP，端口 8080）
└── README.txt
```

> 若构建机 Python 是 pyenv/conda 编译且未启用 `--enable-shared`，PyInstaller 会失败。改用系统 `/usr/bin/python3`，并先 `sudo apt-get install -y python3-venv python3-dev`。

### 2. 运行（在目标机上）——最简单

把整个目录拷到目标机，在目录内执行：

```bash
cd taskflow-single
./taskflow -c conf/conf.toml
# 浏览器访问 http://服务器IP:8080
```

- `-c` 指定配置文件（相对路径相对二进制所在目录，支持绝对路径），等效于 `-conf`。
- 首次启动会在同目录自动生成 `data/`（数据库/附件/备份/证书）。
- 首个注册的用户自动成为管理员。

后台运行：

```bash
nohup ./taskflow -c conf/conf.toml > taskflow.log 2>&1 &
```

### 3. 常用参数

```bash
./taskflow -c conf/conf.toml -port 8080        # 覆盖端口
./taskflow -c conf/conf.toml -https false      # 强制 HTTP（无证书时）
./taskflow -c /etc/taskflow/conf/conf.toml     # 绝对路径配置
```

### 4. 注册为系统服务（可选，需 root）

`scripts/` 目录保留了 `taskflow.service` 与 `deploy_binary.sh`，如需开机自启可用 systemd：

```bash
# 把二进制与 conf/conf.toml 放到 /opt/taskflow，然后：
sudo cp scripts/taskflow.service /etc/systemd/system/taskflow.service
sudo systemctl daemon-reload && sudo systemctl enable --now taskflow
systemctl status taskflow
journalctl -u taskflow -f
```

service 里默认用 `-conf /opt/taskflow/conf/conf.toml` 等绝对路径，按实际安装位置调整。

### 5. 升级与配置

- **升级**：停止进程后，仅替换 `taskflow` 文件，`data/` 与 `conf/conf.toml` 保持不动。
- **HTTPS**：推荐前置 Nginx 做反代与证书终止（二进制保持 HTTP）。若要在程序内启用，把 `.crt`/`.key` 放 `data/certs/`，把 `conf/conf.toml` 的 `https` 改为 `true`。

系统已内置自动备份（设置 → 数据迁移与安全），建议宿主机再对 `data/` 目录做一次定时备份，双保险。

---

## 两种方案对比

| 维度 | Docker Compose | Linux 单文件二进制 |
|---|---|---|
| 依赖 | Docker + Compose | 无，仅 glibc（Ubuntu/Debian） |
| 启动 | `docker compose up -d` | `./taskflow -c conf/conf.toml` |
| 升级 | 替换镜像重起 | 替换二进制文件即可 |
| 数据 | `./data` 挂载卷 | `conf/conf.toml` 所在程序根目录的 `data/` |
| 前端 | 镜像内 | 已内嵌进二进制 |
| 适合 | 有容器平台、要快速弹性 | 内网/离线、要单文件拷走即用 |

两者程序完全一致，功能无差异。
