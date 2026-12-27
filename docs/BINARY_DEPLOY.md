# TaskFlow · 二进制打包部署指南

<p align="center">
  <img alt="linux" src="https://img.shields.io/badge/OS-Linux%20(glibc%20%3E%3D%202.34)-orange?logo=linux&logoColor=white">
  <img alt="arch" src="https://img.shields.io/badge/arch-x86__64-blue">
  <img alt="pyinstaller" src="https://img.shields.io/badge/PyInstaller-single__file-00D242">
</p>

<p align="center"><b>没有 Docker，也能一个文件跑起来。</b><br>前端已内嵌进二进制，拷走 `taskflow` 一个文件 + `conf/conf.toml` 即可启动，无需外置 `web/`。</p>

---

## 为什么用单文件二进制

适合**没有 Docker 的内网 / 离线机器**，或希望「拷一个文件就能跑」的场景：

- **真正单文件。** PyInstaller 通过 `taskflow.spec` 的 `datas=[("web", "web")]` 把前端打进二进制，运行时从 `sys._MEIPASS` 读取，不再依赖外置 `web/` 目录。
- **零运行时依赖。** 目标机只需 glibc ≥ 2.34（CentOS 9 / RHEL 9 / Rocky 9 / Ubuntu 22.04+ / Debian 12+ 均满足），不用装 Python、不用 pip。
- **数据与程序分离。** 首次启动在程序根目录自动生成 `data/`（数据库 / 附件 / 备份 / 证书 / 日志），升级只替换 `taskflow` 一个文件。

## 产物结构

构建脚本 `build_binary.sh` 会在 `dist_release/taskflow-single/` 组装发行目录，只有 3 项：

```text
taskflow-single/
├── taskflow     # 单文件二进制（前端已内嵌，约 40MB）
├── conf/        # 开箱即用的 TOML 配置（conf/conf.toml，默认端口 8080）
└── README.txt
```

## 一、构建（在构建机上）

构建机需 Linux（x86_64 或 arm64）、系统 Python3（支持共享库）、网络（装依赖）。**构建机 glibc 版本必须 ≤ 目标机的 glibc**（目标为 CentOS 9 时建议用 glibc 2.34，如 Rocky 9 / CentOS 9）；脚本自动建 venv、装依赖与 PyInstaller、打包并组装发行目录，产出架构与构建机 CPU 架构一致。

```bash
cd /opt/taskflow
chmod +x scripts/build_binary.sh
./scripts/build_binary.sh
```

> **坑提示：** 若构建机 Python 是 pyenv / conda 编译且未启用 `--enable-shared`，PyInstaller 会报缺 `libpython.so`。改用系统 `/usr/bin/python3`，并先执行：
>
> ```bash
> sudo apt-get install -y python3-venv python3-dev
> ```

构建产物说明：

| 文件 | 作用 |
| --- | --- |
| `taskflow.spec` | PyInstaller 配置，`datas=[("web", "web")]` 内嵌前端，`onefile` 产出单文件 |
| `scripts/build_binary.sh` | 一键建 venv → 装依赖 → `pyinstaller` → 组装 `dist_release/taskflow-single/` |
| `scripts/deploy_binary.sh` / `scripts/taskflow.service` | 可选的部署脚本与 systemd 服务模板 |

### 用 GitHub Actions 一次构建双架构

不想分别准备 x86_64 与 arm64 构建机时，推送到 GitHub 后使用 `.github/workflows/binary-build.yml`：打 `v` 开头的 tag（如 `v1.0.0`）或在 Actions 页面手动运行，会用两个原生 runner 各自启动 **glibc 2.34 的 `rockylinux:9` 容器**并行构建：

| runner | 构建容器 | 产出架构 | 产物 |
| --- | --- | --- | --- |
| `ubuntu-latest` | `rockylinux:9`（amd64） | x86_64 | `taskflow-linux-x86_64.tar.gz`（含 sha256） |
| `ubuntu-24.04-arm` | `rockylinux:9`（arm64） | arm64 | `taskflow-linux-arm64.tar.gz`（含 sha256） |

> **为什么要在容器里构建？** 二进制的 glibc 兼容下限取决于构建环境的 glibc 版本。GitHub 原生 runner 是 Ubuntu 24.04（glibc 2.39），直接在其上打包会导致 CentOS 9（glibc 2.34）报 `GLIBC_2.38 not found`。固定用 `rockylinux:9`（glibc 2.34，与 CentOS 9 / RHEL 9 同源）构建，产物即可在 CentOS 9 及 glibc ≥ 2.34 的系统上运行。同理，本地自行构建时也建议在 glibc ≤ 2.34 的机器上执行 `scripts/build_binary.sh`。

每个归档内含 `taskflow` + `conf/conf.toml` + `README.txt`，下载目标机对应架构解压即可运行。构建前会校验二进制架构与 runner 一致，防止产错架构。arm64 runner 为 GitHub 原生环境（非 QEMU 模拟），公共仓库免费、私有仓库计入免费分钟。

## 二、运行（在目标机上）—— 最简单

把整个 `taskflow-single/` 目录拷到目标机，在目录内执行：

```bash
cd taskflow-single
./taskflow -c conf/conf.toml
# 浏览器访问 http://服务器IP:8080
```

- `-c` 指定配置文件（相对路径相对二进制所在目录，也支持绝对路径），等效于 `-conf`。
- 首次启动会在同目录自动生成 `data/`（数据库 / 附件 / 备份 / 证书）。
- 首个注册的用户自动成为管理员。

后台运行（日志已自动写入 `data/log/taskflow.log` 并轮转，无需手动重定向）：

```bash
nohup ./taskflow -c conf/conf.toml >/dev/null 2>&1 &
```

> 二进制支持**从任意目录**启动：`./taskflow -c /opt/taskflow/conf/conf.toml` 时，数据目录随配置里的相对路径解析，前端从二进制内部读取，不依赖当前目录是否有 `web/`。

## 三、常用参数

```bash
./taskflow -c conf/conf.toml -port 8080        # 覆盖端口
./taskflow -c conf/conf.toml -https false      # 强制 HTTP（无证书时）
./taskflow -c /etc/taskflow/conf/conf.toml     # 绝对路径配置
./taskflow -c conf/conf.toml -db data/test.db  # 指定数据库
```

### 配置 `conf/conf.toml`（TOML 格式，兼容旧 `conf.ini`）

| 项 | 默认 | 说明 |
| --- | --- | --- |
| `port` | 8080 | 监听端口 |
| `https` | true | 无证书时自动降级为 HTTP |
| `cert_dir` | data/certs | 证书目录，放置 `{名称}.crt` 与 `{名称}.key` |
| `cert_name` | 空 | 证书名称 |
| `upload_dir` | data/uploads | 附件目录 |
| `db_path` | data/data.db | SQLite 数据库路径 |
| `backup_dir` | data/backups | 自动备份包目录 |
| `log_dir` | data/log | 运行日志目录 |
| `log_max_bytes` | 5MB | 单个日志文件最大大小，超过后自动轮转；支持 `5MB` / `500KB` / 字节数 |
| `log_max_files` | 6 | 最多保留的日志文件个数（含当前文件），超出后自动删除最旧的 |

日志记入 `data/log/taskflow.log`，包含启动信息、访问日志、异常与后台任务记录，按大小轮转，无需手动清理或重定向。

## 四、注册为系统服务（可选，需 root）

`scripts/` 目录保留了 `taskflow.service` 与 `deploy_binary.sh`，如需开机自启可用 systemd：

```bash
# 把二进制与 conf/conf.toml 放到 /opt/taskflow，然后：
sudo cp scripts/taskflow.service /etc/systemd/system/taskflow.service
sudo systemctl daemon-reload
sudo systemctl enable --now taskflow
systemctl status taskflow
journalctl -u taskflow -f
```

`taskflow.service` 里默认用 `-conf /opt/taskflow/conf/conf.toml` 等绝对路径，按实际安装位置调整。

## 五、升级与配置

- **升级**：停止进程后，**仅替换 `taskflow` 文件**，`data/` 与 `conf/conf.toml` 保持不动。
- **HTTPS**：推荐前置 Nginx 做反代与证书终止（二进制保持 HTTP）。若要在程序内启用，把 `.crt` / `.key` 放 `data/certs/`，把 `conf/conf.toml` 的 `https` 改为 `true`。
- **备份**：系统已内置自动备份（设置 → 数据迁移与安全），建议宿主机再对 `data/` 做一次定时备份，双保险。

## 常见问题

**Q：启动时报 `libpython.so` 缺失 / PyInstaller 打包失败？**
构建机 Python 不是 `--enable-shared` 编译的。改用系统 `/usr/bin/python3` 并安装 `python3-venv python3-dev` 后重跑 `./scripts/build_binary.sh`。

**Q：`./taskflow -c conf/conf.toml` 提示找不到 web 资源？**
不会发生在单文件二进制上——前端已内嵌。若出现，说明用的是源码运行方式，请确认 `web/` 与 `index.html` 放一起。

**Q：目标机需要装 Python 吗？**
不需要。单文件二进制自带解释器与依赖，目标机只需基础 glibc ≥ 2.34（CentOS 9 / RHEL 9 / Rocky 9 / Ubuntu 22.04+ / Debian 12+ 自带）。

**Q：启动时报 `version 'GLIBC_2.38' not found` / `GLIBC_2.39 not found`？**
二进制是在比目标机更新的 glibc 环境（如 Ubuntu 24.04，glibc 2.39）上构建的，高版本 glibc 链接的符号在低版本系统上不存在。解决办法：用 `.github/workflows/binary-build.yml`（已固定 `rockylinux:9` / glibc 2.34 容器构建）重新打 tag 发布，或在本机 glibc ≤ 2.34 的环境下执行 `scripts/build_binary.sh`。切勿在高于目标机 glibc 的构建机上打包。

**Q：二进制是 arm64 的怎么办？如何一次构建 x86_64 与 arm64 两个架构？**
`build_binary.sh` 产出与构建机同架构的二进制（x86_64 构建即 x86_64，arm64 构建即 arm64）。要一次得到两个架构，推送项目到 GitHub 后用 `.github/workflows/binary-build.yml`：打 `v` 开头的 tag 或在 Actions 页面手动触发，会用两个原生 runner 分别构建并上传 `taskflow-linux-x86_64.tar.gz` 与 `taskflow-linux-arm64.tar.gz`（各含 `taskflow` + `conf/conf.toml` + `README.txt` 及 sha256 校验文件），下载对应架构解压即可。也可以直接用 [GITHUB.md](GITHUB.md) 的多架构 Docker 镜像。

**Q：升级后账号 / 附件不见了？**
升级时误删了 `data/`。`data/` 存放数据库、附件、备份、证书，务必保留；只替换 `taskflow` 文件即可。
