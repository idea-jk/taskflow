# TaskFlow · 上传 GitHub + 多架构镜像自动构建

<p align="center">
  <img alt="github actions" src="https://img.shields.io/badge/GitHub%20Actions-auto%20build-2088FF?logo=githubactions&logoColor=white">
  <img alt="dockerhub" src="https://img.shields.io/badge/Docker%20Hub-taskflow-blue?logo=docker&logoColor=white">
  <img alt="ghcr" src="https://img.shields.io/badge/ghcr.io-taskflow-blue?logo=docker&logoColor=white">
  <img alt="arch" src="https://img.shields.io/badge/arch-amd64%20%7C%20arm64-blue">
</p>

<p align="center"><b>推一次代码，两个架构的镜像自动出好。</b><br>上传源码到 GitHub，由 Actions 自动构建 `linux/amd64` 与 `linux/arm64` 镜像并同时推送到 Docker Hub 与 GHCR，用户 `docker pull` 时自动匹配本机架构。</p>

---

## 为什么是它

- **不用自己装构建环境。** 仓库已内置 `.github/workflows/docker-build.yml`，push 后 GitHub 云端自动构建，本地无需 Docker 或 QEMU。
- **一次产出两个架构。** buildx + QEMU 生成单一 manifest，同时挂载 `linux/amd64`（x86_64）与 `linux/arm64`（aarch64）；x86 服务器与 ARM 机器（树莓派、国产 ARM 服务器、Apple Silicon）拉同一标签即可。
- **双仓库发布。** 同时推到 Docker Hub（`idea-jk/taskflow`）与 GHCR（`ghcr.io/idea-jk/taskflow`）；GHCR 用 GitHub 自带 `GITHUB_TOKEN`，Docker Hub 需额外配置一组 Secrets（见第三节）。只配 GHCR 也能正常构建，不会失败。
- **数据不进仓库、不进镜像。** `.gitignore` 与 `.dockerignore` 已排除 `data/`（数据库、附件、备份、证书）。

## 一、前置说明

| 项 | 说明 |
| --- | --- |
| 工作流文件 | 仓库内 `.github/workflows/docker-build.yml`，上传后自动识别 |
| 镜像地址 | Docker Hub：`idea-jk/taskflow`；GHCR：`ghcr.io/<你的用户名>/<仓库名>` |
| 凭据 | GHCR 用 GitHub 自带 `GITHUB_TOKEN`；Docker Hub 需配 `DOCKERHUB_USERNAME` + `DOCKERHUB_TOKEN` 两个 Secrets |
| 排除内容 | `.gitignore` / `.dockerignore` 已排除 `data/`，数据库与附件不会上传或进镜像 |

## 二、上传项目到 GitHub

在 **taskflow 目录**（不是 `/workspace` 根目录）执行。把 `你的用户名` 和 `taskflow` 换成实际值。

### 1. 初始化并首次提交

```bash
cd taskflow

git init
git add .
git commit -m "initial commit: TaskFlow"
```

> 提交前用 `git status` 确认没有把 `data/` 加进去。若显示有 `data/`，说明 `.gitignore` 未生效，检查该文件是否存在。

### 2. 在 GitHub 上创建仓库

1. 打开 <https://github.com/new>
2. Repository name 填 `taskflow`（或你想要的名字）
3. 选择 **Public**（私有仓库也能用 GHCR，但拉取镜像需登录；公开仓库可匿名拉取）
4. **不要**勾选 "Add a README / .gitignore / license"（本地已有，避免冲突）
5. 点 **Create repository**

### 3. 关联远程仓库并推送

```bash
git remote add origin https://github.com/你的用户名/taskflow.git
git branch -M main
git push -u origin main
```

如果 GitHub 要求登录，用 **Personal Access Token (PAT)** 代替密码（GitHub 已不允许账号密码直接推送）。生成方式：GitHub 头像 → Settings → Developer settings → Personal access tokens → Tokens (classic) → Generate new token，勾选 `repo` 权限。

## 三、配置推送权限

### 1. 开启 GHCR 的写入权限

首次推送镜像前，需确认 Actions 有写包权限：

1. 仓库页面 → **Settings** → 左侧 **Actions** → **General**
2. 找到 **Workflow permissions**，选择 **Read and write permissions**
3. 勾选 **Allow GitHub Actions to create and approve pull requests**
4. 点 **Save**

### 2. 配置 Docker Hub 凭据（实现 `docker pull idea-jk/taskflow:0.0.2`）

要让镜像同时发到 Docker Hub（这样拉取命令不用带 `ghcr.io/` 前缀），需添加两个仓库 Secrets：

1. 在 <https://hub.docker.com> 注册账号，并确认已创建名为 `taskflow` 的仓库（Public 可匿名拉取）
2. Docker Hub → 头像 → **Account Settings** → **Security** → **New Access Token**，任意名称，权限选 **Read & Write**，生成后**立即复制保存**（只显示一次）
3. GitHub 仓库 → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**，添加：
   - `DOCKERHUB_USERNAME`：Docker Hub 用户名（如 `idea-jk`）
   - `DOCKERHUB_TOKEN`：上一步生成的 Access Token（不是登录密码）

> 这两个 Secret 都配齐时，工作流会同时推送到 Docker Hub 和 GHCR；若暂不配置，则只推 GHCR，构建照常成功，不影响发版。Docker Hub 免费账号有拉取频率限制（匿名 100 次 / 6 小时，登录账号 200 次 / 6 小时），GHCR 无此限制。

## 四、触发自动构建

工作流在以下情况触发；**版本号由你自定义（打 tag），`:latest` 则永远自动指向最新那个版本**：

| 触发方式 | 操作 | 生成的镜像标签 |
| --- | --- | --- |
| 打版本 tag（推荐发版方式） | `git tag v0.0.1 && git push origin v0.0.1` | `0.0.1`、**`latest`**、`sha-xxxx`（镜像标签不带 v；并联动发布标题为 `v0.0.1` 的二进制 Release） |
| 手动触发（填版本号） | Actions → 选工作流 → **Run workflow**，填 `0.0.1` 或 `v0.0.1` | `0.0.1`、**`latest`**、`sha-xxxx`（自动去掉 v 前缀） |
| 推送到 main 分支 | `git push origin main` | `main`、`sha-xxxx`（开发快照，**不刷 latest**） |
| 手动触发（不填版本号） | **Run workflow**，版本号留空 | `main`、`sha-xxxx`（**不刷 latest**） |

**发版流程示例**：每次改完代码、想发一个新版本时，只需自定义版本号打一次 tag（tag 带 v，镜像标签与 Release 标题自动去/留对应格式）：

```bash
git add . && git commit -m "..."
git push origin main
git tag -a v0.0.1 -m "本次更新说明" && git push origin v0.0.1   # 出镜像 :0.0.1，Release 标题 v0.0.1，:latest 指向 0.0.1
# 下次发版：
git tag -a v0.0.2 -m "本次更新说明" && git push origin v0.0.2   # 出镜像 :0.0.2，Release 标题 v0.0.2，:latest 指向 0.0.2
```

> 推荐直接用同级的 `sync_taskflow.sh` 发版：它会交互询问「本次更新说明」，自动写入附注 tag 并推送，Release 正文随之带上说明，无需再去网页手动编辑；提交备注仍只显示日期。手动打 tag 时用 `-a -m "本次更新说明"` 即可达到同样效果。

这样 `idea-jk/taskflow:0.0.1`（Docker Hub）与 `ghcr.io/<你的用户名>/taskflow:0.0.1`（GHCR）都是固定不变的快照（**版本号不带 v**），而对应的 `:latest` **永远等于最新打的那个版本**。`:latest` 只在发版本时刷新，不会跑到某个未打 tag 的临时提交上。GitHub 发行版（Releases）标题则与 tag 一致为 `v0.0.1`。

查看进度：仓库页面 → **Actions** 标签 → 点击进入对应运行记录。首次构建会比后续慢（多架构下载基础镜像和依赖），约 10–20 分钟；后续有 `cache-from / cache-to: type=gha` 缓存会快很多。

构建完成后：Docker Hub 仓库 `idea-jk/taskflow` 出现新标签，以及 GitHub **Packages** 里能看到 `taskflow` 镜像，都说明推送成功。

### 让 GHCR 镜像公开（可选）

GHCR 新建的包默认跟随仓库可见性。若仓库是 Public 但镜像仍私有，需手动改：

包页面 → **Package settings** → **Change visibility** → 选 **Public**。
（Docker Hub 仓库建为 Public 即可匿名拉取，无需此步。）

## 五、拉取与使用镜像

### 直接运行（推荐）

```bash
# 拉取（Docker Hub，推荐；docker 自动按本机架构选 amd64 或 arm64）
docker pull idea-jk/taskflow:0.0.2
# 或始终拉最新版：docker pull idea-jk/taskflow:latest
# GHCR 同样可用：docker pull ghcr.io/你的用户名/taskflow:0.0.2

# 运行（数据持久化到宿主机 ./data）
mkdir -p data
docker run -d \
  --name taskflow \
  -p 8080:8080 \
  -v $(pwd)/data:/app/data \
  --restart unless-stopped \
  idea-jk/taskflow:0.0.2

# 浏览器访问 http://服务器IP:8080
```

### 用 docker-compose

项目里的 `docker-compose.yml` 默认用本地源码构建。要改用已发布的镜像，把 `build:` 整段替换为 `image:`：

```yaml
services:
  taskflow:
    image: idea-jk/taskflow:0.0.2
    container_name: taskflow
    restart: unless-stopped
    ports:
      - "8080:8080"
    volumes:
      - ./data:/app/data
    environment:
      TZ: Asia/Shanghai
```

然后 `docker compose up -d`。

### 私有仓库 / 私有镜像的拉取

若镜像是私有的，先登录 GHCR：

```bash
# 在 GitHub → Settings → Developer settings → Personal access tokens 生成
# 需要 read:packages 权限
echo <你的TOKEN> | docker login ghcr.io -u 你的用户名 --password-stdin
```

## 六、验证多架构是否构建成功

```bash
# 查看 manifest list 里包含的架构（Docker Hub / GHCR 均可）
docker buildx imagetools inspect idea-jk/taskflow:0.0.2
docker buildx imagetools inspect ghcr.io/你的用户名/taskflow:0.0.2
```

正常会看到两个平台：

```text
linux/amd64
linux/arm64
```

也可以在 ARM 机器（树莓派、国产 ARM 服务器、Apple Silicon 的 Docker）上直接 `docker pull` 并运行，观察是否正常启动。

## 七、常见问题

**Q：构建失败，提示 `permission denied` 推送 GHCR？**
第三节「开启 GHCR 的写入权限」没做。确认 Workflow permissions 为 Read and write。

**Q：Docker Hub 没推上去 / 拉不到 `idea-jk/taskflow`？**
确认第三节第 2 步两个 Secrets（`DOCKERHUB_USERNAME`、`DOCKERHUB_TOKEN`）都配齐且 Token 是 Access Token（非登录密码），并且 Docker Hub 上已建好 `taskflow` 仓库。未配这两个 Secret 时工作流只推 GHCR，不会出现 Docker Hub 镜像。

**Q：私有仓库构建后，别人拉取报 `unauthorized`？**
私有仓库的镜像默认也是私有的。要么把镜像改 Public（第四节），要么给对方 `read:packages` 的 PAT 登录。

**Q：arm64 构建很慢？**
首次构建 QEMU 模拟 + 下载依赖较慢，属正常。后续有 `cache-from / cache-to: type=gha` 缓存会快很多。所有 Python 依赖（含 numpy）在 arm64 上都有预编译 wheel，无需源码编译。

**Q：改了代码想重新出镜像？**
`git push` 到 main 或打新 tag 即可自动触发，无需手动操作。

**Q：怎么做到版本号我自己定，同时 `:latest` 永远是最新版？**
每次发版自定义一个版本号打 tag（如 `git tag v0.0.1 && git push origin v0.0.1`），workflow 会同时生成 `:0.0.1`（不带 v）固定快照并把 `:latest` 刷新为这次的代码；下次打 `v0.0.2`，就出 `:0.0.2`、`:latest` 自动跟到 `0.0.2`。平时只 `git push origin main` 只出开发快照、不刷 `:latest`，因此 `:latest` 永远等于最新打的版本，不会落到未打 tag 的临时提交上。

**Q：镜像里会包含我的数据吗？**
不会。`.dockerignore` 排除了 `data/`、数据库、附件、备份、证书。镜像只含程序源码和前端。

## 八、镜像架构与基础镜像说明

- 基础镜像 `python:3.11-slim` 官方同时提供 amd64 与 arm64 版本。
- 所有依赖（fastapi、uvicorn、openpyxl、httpx、numpy）均在两个架构上有 manylinux 预编译 wheel。
- 构建通过 QEMU 模拟 arm64，buildx 生成单一 manifest 同时挂载两个架构镜像。
- 用户拉取时 Docker 根据本机架构自动选择，无需关心细节。

<details>
<summary><b>工作流关键配置</b>（点击展开）</summary>

`.github/workflows/docker-build.yml` 的核心步骤：

| 步骤 | 作用 |
| --- | --- |
| 检出代码 | `actions/checkout` |
| 设置 QEMU | `docker/setup-qemu-action`，用于模拟 arm64 |
| 设置 Docker Buildx | `docker/setup-buildx-action` |
| 登录 GHCR | `docker/login-action`，用 `github.actor` + `GITHUB_TOKEN` |
| 登录 Docker Hub | `docker/login-action`，用 `DOCKERHUB_USERNAME` + `DOCKERHUB_TOKEN`（配齐才执行） |
| 规范化版本号与镜像列表 | 去掉 v 前缀；GHCR 必推，Docker Hub 凭证齐全则一并推 |
| 生成标签与元数据 | `docker/metadata-action`，版本号与 `latest` 不带 v，只随发版刷新 |
| 构建并推送 | `docker/build-push-action`，`platforms: linux/amd64,linux/arm64`，`cache-from/to: type=gha` |

</details>
