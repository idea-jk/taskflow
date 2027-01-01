# TaskFlow · 笃行不怠

<p align="center">
  <img src="docs/assets/taskflow-banner.png" width="900" alt="TaskFlow · 笃行不怠">
</p>

<p align="center">  
  <img alt="python" src="https://img.shields.io/badge/Python-3.11-3776AB?logo=python\&logoColor=white">  
  <img alt="fastapi" src="https://img.shields.io/badge/FastAPI-009688?logo=fastapi\&logoColor=white">  
  <img alt="sqlite" src="https://img.shields.io/badge/SQLite-003B57?logo=sqlite\&logoColor=white">  
  <img alt="arch" src="https://img.shields.io/badge/arch-linux%2Famd64%20%7C%20arm64-blue">  
  <img alt="ghcr" src="https://img.shields.io/badge/ghcr.io-taskflow-blue">  
</p>

<p align="center">**把需求、任务与每天的节奏，收进一个轻快的工作台。**  
一个 Docker 容器、或一个单文件二进制，开箱即用；数据落在本机 SQLite，自托管可控。</p>

> 「需求 → 任务 → 完成」核心闭环，做轻做简。仅供个人与团队自托管使用。

---

## 为什么是它

多数任务系统要么太重（部署一堆中间件、前端还要单独构建），要么太散（需求、任务、灵感、复盘各在一个地方）。TaskFlow 把这些收进同一套界面，且**不需要前端构建**、**不依赖外部数据库**：

- **开箱即用。** FastAPI + 原生 JS + SQLite，一个容器 `docker compose up -d` 或一个二进制 `./taskflow -c conf/conf.toml` 就跑起来，前端已内嵌。
- **一条主线走到底。** 首页待办与时间线 → 收集箱速记 → 需求 → 任务（含子任务）→ 完成与工时，闭环清晰不绕。
- **角色权限够细。** 管理员按角色分配 6 个板块的细粒度功能，普通成员只看自己的数据；「查看全部数据」严格管理员专属。
- **自托管、数据可控。** 数据库、附件、备份、证书、配置全在宿主机 `data/`；升级只替换程序，不碰数据。
- **桌面与手机同源。** 同一套数据与视图，PC / 移动端布局自适应，列表、详情、看板、AI 助手在两端一致可用。
- **可选的 AI 助手。** 云端 API 与本地 Ollama 自由切换，密钥只存后端、不下发前端；自带知识库与调用配额。

## 功能

| 模块              | 能力                                                                                                                                                                                                           |
| --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 首页 · 待办清单       | 按计划结束时间排序展示待办，标注逾期 / 今日到期，点击直达任务详情；空态提示「🎉 当前没有待办事项，太棒了！」只出现在待办清单板块上方                                                                                                                                        |
| 首页 · 时间线 / 每日回顾 | 聚合需求与任务操作历史，含「活跃热力图」（GitHub 贡献图样式，近 1 年记录密度、月份 / 星期坐标轴、近 90 天活跃与一致性）、「时间线足迹」（默认筛选「完成任务」，可切全部足迹 / 需求动态，支持前一天 / 今天 / 后一天翻页）与「明日聚焦」（逾期 / 即将到期 / 高优 top3）；统计卡含今日完成（按任务去重）/ 今日工时 / 近 90 天活跃 / 本月完成；全部基于现有数据，后端零改动 |
| 收集箱             | 一句话速记、`#标签` 自动分类；一键「转需求 / 转任务」自动带入标题与内容预填，保存后移除该速记；按账户隔离                                                                                                                                                     |
| 需求管理            | 卡片 / 表格两视图同源；新建 / 编辑 / 删除、优先级、状态、计划时间、操作历史；一键「转任务」、一键「取消需求」；按标题、内容、时间段、优先级、状态组合筛选；表单内含「✍️ AI 润色内容」                                                                                                           |；新建 / 编辑需求按未删除需求标题判重，前后端一致
| 任务管理            | 卡片 / 表格两视图同源；主 / 子任务、工时约束、进度、代码对比、附件、完成信息；按条件筛选；预计工时 ≥0.5h 且不超过计划天数×24h（超出计划天数×8h 软提醒）；实际工时 ≥0.1h 且不超过实际起止天数×24h（超预计工时软提醒，不阻断逾期完成）；前后端一致校验                                                                                  |；新建 / 编辑任务与子任务按未删除任务标题判重，前后端一致
| 问题              | 独立板块（侧栏独立菜单 + 独立权限模块），一条问题最多关联 1 个任务或子任务；新建 / 编辑任务、子任务时可在弹窗「关联问题」折叠小节里勾选已有问题、取消解绑、或就地新建（随任务一次提交）；任务列表只显示该任务直接关联的问题条数（未处理高亮，点击跳转并自动筛选）；三态处理：待处理 → 处理中 → 已处理（点「处理」必填解决说明，记录处理人与时间，可重新打开并计入重开次数）；任务完成时只提示未处理问题、不阻断；任务删除时问题不删、自动退回未关联并记历史；首页左栏出「未处理问题」小卡（级别分布 + 前 3 条 + 空态）  |
| 附件与图片           | 按 SHA256 内容去重，同内容只存一份；`attachments` 多态关联到需求 / 任务 / 头像；图片灯箱预览支持缩放与拖拽；零引用文件定时 GC                                                                                                                               |
| 权限与账户           | 首位注册者自动为管理员；独立 `permissions` 表按角色配置 6 板块细粒度功能；管理员保底权限防自锁；强制下线、连续失败锁定；「查看全部数据」仅管理员可见可用                                                                                                                        |
| 导出与迁移           | 需求 / 任务按筛选结果导出 Excel（有筛选仅导出命中数据，首页无导出）；旧 JSON 迁移、Excel 导入为需求（含模板）、服务端定时自动备份与一键本地恢复                                                                                                                           |
| AI 助手           | 对话式润色、生成验收标准、需求拆解为任务、自然语言查询与语义搜索；云端 API / 本地 Ollama 可切换；知识库向量检索、调用记录与配额保护、结果缓存                                                                                                                               |
| 外观与移动端          | 浅色 / 深色 / 跟随系统；自定义登录背景（渐变预设含代码清风、纯色、图片地址 / API）；移动端自定义下拉浮层、主从视图与底部弹层，规避 WebView 原生控件漂移                                                                                                                       |

## 界面与交互

- **PC 端**：左侧固定导航（首页 / 需求管理 / 任务管理 / 收集箱 / AI 助手 / 设置），可折叠为图标栏；右上工具栏统一提供「查看全部数据」（仅管理员）、视图切换与导出。
- **移动端**：左侧竖列导航 + 抽屉，AI 助手与收集箱入口与侧栏权限同步；需求 / 任务采用「主从视图」，点列表项进入详情、顶部「‹ 返回列表」返回；宽表自动转为卡片式，无横向溢出。
- **日期选择**：需求 / 任务筛选、需求 / 任务表单、完成任务弹窗统一使用品牌化日期选择器，支持单选 / 日期范围与「今天 / 近 7 天 / 本月 / 清空」快捷项，值格式仍为 `YYYY-MM-DD`；首页时间线采用「前一天 / 今天 / 后一天」翻页与热力图下钻定位。

> 界面视觉稿见 `TaskFlow-功能联想图集.html` 与 `TaskFlow-日期选择器设计图.html`（在本项目交付目录中）。

## 快速开始

### 前置条件

- Docker Engine 20.10+ 且支持 `docker compose` v2
- 无需前端构建、无需外部数据库

### 三步启动

```bash
git clone https://github.com/idea-jk/taskflow.git
cd taskflow
cp .env.example .env && docker compose up -d --build
```

首次启动会在宿主机 `./data` 生成 `conf.toml`、数据库与目录结构。浏览器打开 <http://localhost:8080>，首个注册的用户自动成为管理员。

换端口不必改文件：

```bash
TF_PORT=9000 docker compose up -d
# 打开 http://localhost:9000
```

### 确认部署成功

```bash
docker compose ps                 # STATUS 列应显示 healthy
docker compose logs -f taskflow   # 实时日志，Ctrl+C 退出
curl -s http://localhost:8080/api/appearance/public
```

### 直接跑源码（开发用）

```bash
pip install -r requirements.txt
python app/main.py -https false
```

常用参数：

```bash
python app/main.py -port 8080           # 指定端口
python app/main.py -https false         # 强制 HTTP
python app/main.py -conf conf/conf.toml       # 指定配置文件
python app/main.py -db data/test.db     # 指定数据库
```

若 `data/certs/` 下放置了证书则自动启用 HTTPS。

### 升级与卸载

```bash
docker compose down                                  # 停止（./data 数据保留）
# 替换程序文件（*.py、web/、Dockerfile 等），保留 ./data
docker compose up -d --build                          # 重建启动
# 彻底清空数据（账号 / 附件 / 数据库全部丢失）：
rm -rf ./data
```

> **更新代码后头像 / 附件不显示？** 服务端已对 `index.html`、`app.js`、`style.css` 禁用缓存并按内容加版本号，正常刷新即可；若仍异常用 `Ctrl+F5`（Mac `Cmd+Shift+R`）强制刷新。**仅替换代码文件时不要删除 `data/`**，否则账号、头像和附件会丢失。

## 部署

同一套代码，数据目录统一外置、升级不丢数据。两种独立部署方式各有专文：

| 方式                    | 适合场景                                                                |
| --------------------- | ------------------------------------------------------------------- |
| Linux 单文件二进制          | 无 Docker 的内网 / 离线机器，前端已内嵌，拷走 `taskflow` 一个文件即可运行                    |
| 上传 GitHub + 多架构镜像自动构建 | 推送源码后由 GitHub Actions 自动构建 `linux/amd64` 与 `linux/arm64` 镜像并推送 GHCR |

Docker Compose 的常用命令见上方「快速开始」与「升级与卸载」。三种方式程序完全一致，功能无差异。

## 配置

### 服务配置 `conf/conf.toml`（TOML 格式，兼容旧 `conf.ini`）

| 项            | 默认           | 说明                              |
| ------------ | ------------ | ------------------------------- |
| `port`       | 8080         | 监听端口                            |
| `https`      | true         | 是否启用 HTTPS，无证书时自动降级为 HTTP       |
| `cert_dir`   | data/certs   | 证书目录，放置 `{名称}.crt` 与 `{名称}.key` |
| `cert_name`  | 空            | 证书名称，留空则自动查找                    |
| `upload_dir` | data/uploads | 附件目录                            |
| `db_path`    | data/data.db | SQLite 数据库路径                    |
| `backup_dir` | data/backups | 服务端自动备份包目录                      |

### Compose 环境变量 `.env`

| 变量         | 默认            | 说明                                 |
| ---------- | ------------- | ---------------------------------- |
| `TF_PORT`  | 8080          | 宿主机映射端口                            |
| `TF_HTTPS` | false         | 容器内是否启用 HTTPS，交给前置 Nginx 时保持 false |
| `TZ`       | Asia/Shanghai | 时区                                 |

<details>

<summary>**命令行参数**（点击展开）</summary>

| 参数             | 说明                                           |
| -------------- | -------------------------------------------- |
| `-port`        | 指定监听端口，如 `-port 8080`                        |
| `-https`       | `true` / `false`，`false` 强制 HTTP             |
| `-conf` / `-c` | 指定配置文件，如 `-c conf/conf.toml`；二进制下 `-c` 为单文件启动的常用写法 |
| `-db`          | 指定数据库文件，如 `-db data/test.db`                 |

</details>

## 使用指南

### 首页

- **待办清单**：竖列展示未完成的任务，按计划结束时间排序，逾期与今日到期有标签；点击任意条目进入任务详情。空态提示只在待办清单上方显示。
- **统计卡**：今日完成（按任务去重）、今日工时、近 90 天活跃天数、本月完成四项统计。
- **节奏 · 活跃热力图**：展示近 1 年（52 周）每天操作记录数的 5 级色阶，含月份 / 星期坐标轴、近一年记录总数与「了解我们如何统计记录」说明；附近 90 天活跃天数、活跃率与最长连续天数，以「一致性」替代易归零的连续天数；点击格子可下钻到该日期。PC 端铺满显示 52 周，移动端显示最近 26 周。
- **时间线足迹**：默认只展示「完成任务」，可切换「全部足迹 / 需求动态」；以「前一天 / 今天 / 后一天」翻页，展示所选日期及前 2 天的记录，含操作类型、详情与时间。
- **明日聚焦**：从待办中挑出逾期、近 3 天到期或高优先级的最多 3 项，点击直达任务详情。

### 收集箱

- 输入框随手记一句（Enter 保存，Shift+Enter 换行），用 `#标签` 分类，例如 `#学习 #工作`，自动解析提取。
- 每条速记可按权限「转需求」「转任务」「编辑」「删除」；转需求 / 转任务会带入标题与内容预填表单，保存成功后自动移除该条速记。

### 需求与任务

- **筛选**：输入标题 / 内容 / 时间段 / 优先级 / 状态后点击「查询」才执行，卡片与表格视图均生效；「重置」清空条件。
- **卡片 / 表格**：任务管理提供卡片与表格两种视图，共享同一份筛选数据；通过任务详情「开始任务」「完成任务」或编辑表单流转状态。
- **详情**：列表点击整条进入详情，详情内「编辑」修改内容；移动端顶部有「‹ 返回列表」。
- **流转**：需求可「转任务」「取消需求」；任务可「开始任务」「完成任务」并填写实际时间与工时；实际起止日期不限制在计划区间内（允许逾期 / 提前完成），实际工时下限 0.1h、上限按实际起止天数 × 24h，超预计工时仅提示不阻断；关联任务全部完成时需求自动置为「已完成」（可在设置关闭）。

### 问题（独立板块）

- **入口**：侧栏「问题」（任务与灵感之间，带未处理数量红点）；移动端竖栏同样有入口。
- **列表**：按最新保存时间倒序；顶部页签 全部 / 未处理 / 待处理 / 处理中 / 已处理，可按严重级别（致命 / 严重 / 一般 / 轻微）、关联任务（含「未关联任务」）、处理人（全部 / 未指派 / 各成员）、关键词筛选；分页沿用 10/20/50，上一页 / 下一页紧跟条数与每页条数同一行。
- **关联与处理人**：新建 / 编辑问题时可选「关联任务 / 子任务」（下拉按主任务 → 子任务缩进展示），一条问题只关联 1 个任务节点，可随时改绑或清空；「处理人」从系统启用成员中可搜索下拉选择（含「未指派」，输入关键字实时过滤，回车 / 点击选中，Esc 收起），老数据中的自定义处理人在编辑时保留原值。
- **任务弹窗里的「关联问题」**：新增 / 编辑任务、子任务时，弹窗底部有折叠小节（默认收起，头部显示「问题 N · 未处理 M」）；展开后可勾选已有问题（取消勾选 = 解绑）、或填标题 + 级别「＋ 新建并关联」，保存任务时一次性提交（`POST /api/issues/apply-task`，失败不阻断任务保存）。
- **任务列表徽标**：任务列表每行只显示该任务**直接关联**的问题条数（不含子任务汇总，子任务行各自计算）；有未处理时显示「问题 2 · 未处理 1」并使用强调色，全部处理转灰；任务表格视图同样显示「关联问题」列；点击徽标跳到问题页并按该任务自动筛选。
- **处理**：点「处理」打开「问题处理」弹窗，必须填写解决说明（≥ 2 个字），写入处理人、处理时间与说明；已处理可「重新打开」回到待处理（清空处理信息、历史保留、重开次数 +1）。任务完成时若仍有未处理问题只提示，不自动处理、不阻断。
- **删除策略**：任务 / 子任务删除时，关联问题不删，自动回到「未关联」并在问题历史记一条「原关联任务已删除」。
- **首页小卡**：首页左栏「待办提示」下方显示「未处理问题」小卡（未处理总数、级别分布、前 3 条，点击条目直接编辑）；全部处理后转为绿色空态，不再红色提醒。

### 权限设置

- 管理员进入「设置 → 功能权限」，按角色 Tab（管理员 / 普通成员）配置 7 个板块（工作台 / 需求管理 / 任务管理 / 问题 / 收集箱 / 设置 / AI 助手）的细粒度功能。
- 「问题」模块权限项：查看 / 新建 / 编辑（含关联）/ 处理（含重开）/ 删除；默认管理员全开，普通成员有查看、新建、编辑、处理，**删除仅管理员**；老库升级时自动为存量角色补齐默认权限。
- **字典管理**：覆盖「优先级 / 需求状态 / 任务状态 / 问题状态」，code 为英文业务值（`todo/doing/done/cancelled`、`todo/doing/done`、`open/doing/closed`），name 为界面显示名，可自定义显示名与排序；老库启动时自动把需求中文状态迁移为英文 code，备份恢复同样自动归一。
- 支持板块三态全选、依赖校验（勾子项自动带「查看」）、变更预览（未保存项高亮 + 计数）、权限覆盖率条；「查看全部数据」为管理员专属的数据范围层，仅管理员角色显示与计入。
- 已废弃的 `home.stats`、`home.export` 等权限项在老库启动时自动清理；管理员保底权限 `home.view`、`setting.view`、`setting.perm` 在界面禁用，防止误操作自锁。

### 设置其它板块

- **账户管理**：头像 / 昵称 / 密码修改，成员管理（降为成员、禁用、强制下线）。
- **数据迁移与安全**：旧 JSON 迁移、Excel 导入为需求、自动备份与恢复、安全策略、孤儿文件清理。
- **外观 / 审计日志 / AI 设置**：主题与登录背景、关键操作留痕、AI 网关与知识库配置。

## HTTP API

所有错误统一返回 JSON。个人数据接口需登录并带会话 Cookie；导出、备份、权限等写操作按细粒度权限鉴权。

<details>

<summary>**认证、账户与配置**</summary>

| 方法           | 路径                        | 说明               |
| ------------ | ------------------------- | ---------------- |
| POST         | /api/auth/register        | 注册（首位注册者自动成为管理员） |
| POST         | /api/auth/login           | 登录               |
| POST         | /api/auth/logout          | 退出登录             |
| GET          | /api/auth/me              | 当前用户             |
| PUT          | /api/auth/password        | 修改密码             |
| PUT          | /api/auth/profile         | 修改资料 / 头像        |
| GET / PUT    | /api/users                | 用户列表 / 成员管理      |
| GET          | /api/users/names          | 启用成员昵称列表（供处理人下拉，普通成员可读） |
| GET / PUT    | /api/settings/permissions | 读取 / 保存权限矩阵      |
| GET / PUT    | /api/settings/security    | 安全策略             |
| GET / PUT    | /api/settings/appearance  | 外观设置             |
| GET          | /api/appearance/public    | 公开外观（健康检查常用）     |
| GET / DELETE | /api/audit                | 审计日志             |

</details>

<details>

<summary>**收集箱、需求与任务**</summary>

| 方法           | 路径                              | 说明            |
| ------------ | ------------------------------- | ------------- |
| GET / POST   | /api/inbox                      | 收集箱列表 / 新增速记  |
| PUT / DELETE | /api/inbox/{iid}                | 编辑 / 删除速记     |
| GET / POST   | /api/requirements               | 需求列表 / 新建     |
| PUT / DELETE | /api/requirements/{rid}         | 编辑 / 逻辑删除需求   |
| POST         | /api/requirements/{rid}/to-task | 需求转为任务        |
| POST         | /api/requirements/{rid}/cancel  | 取消需求          |
| GET / POST   | /api/tasks                      | 任务列表 / 新建     |
| PUT / DELETE | /api/tasks/{tid}                | 编辑 / 级联逻辑删除任务 |
| POST         | /api/tasks/{tid}/start          | 开始任务          |
| POST         | /api/tasks/{tid}/complete       | 完成任务          |
| GET          | /api/tasks/{tid}/descendants    | 列出子任务树        |
| POST         | /api/requirements/{rid}/history | 追加需求操作记录      |
| POST         | /api/tasks/{tid}/history        | 追加任务操作记录      |
| GET / POST   | /api/issues                     | 问题列表 / 新建问题    |
| PUT / DELETE | /api/issues/{iid}               | 编辑 / 逻辑删除问题    |
| POST         | /api/issues/{iid}/close         | 问题处理（必填解决说明） |
| POST         | /api/issues/{iid}/reopen        | 重新打开已处理问题     |
| POST         | /api/issues/apply-task          | 任务弹窗「关联问题」批量提交（关联 / 解绑 / 新建） |

</details>

<details>

<summary>**附件、表格、导出、迁移与备份**</summary>

| 方法           | 路径                            | 说明                                                        |
| ------------ | ----------------------------- | --------------------------------------------------------- |
| GET          | /api/attachments              | 附件列表                                                      |
| POST         | /api/attachments/sync         | 同步附件关联                                                    |
| POST         | /api/files                    | 上传文件（SHA256 去重）                                           |
| GET / DELETE | /api/files/{fid}              | 下载 / 删除文件                                                 |
| POST         | /api/files/gc                 | 孤儿文件清理                                                    |
| GET          | /api/table/{view}             | 统一表格视图数据                                                  |
| GET          | /api/export/excel             | 导出 Excel（`page=req\|task`，`ids` 按筛选结果；`page=home` 返回 403） |
| GET          | /api/dicts                    | 字典表                                                       |
| GET          | /api/migration/export-json    | 导出 JSON                                                   |
| POST         | /api/migration/preview        | 迁移预览                                                      |
| POST         | /api/migration/import-json    | 导入旧 JSON                                                  |
| GET          | /api/migration/excel-template | 下载 Excel 模板                                               |
| POST         | /api/migration/import-excel   | Excel 导入为需求                                               |
| GET / PUT    | /api/backup/config            | 备份配置                                                      |
| GET          | /api/backup/list              | 备份列表                                                      |
| POST         | /api/backup/trigger           | 立即备份                                                      |
| POST         | /api/backup/verify            | 校验备份                                                      |
| POST         | /api/backup/restore           | 恢复备份                                                      |
| GET          | /api/backup/download/{name}   | 下载备份包                                                     |
| DELETE       | /api/backup/{name}            | 删除备份包                                                     |

</details>

<details>

<summary>**AI 助手**</summary>

| 方法        | 路径                     | 说明            |
| --------- | ---------------------- | ------------- |
| GET / PUT | /api/ai/config         | 读取 / 保存 AI 配置 |
| POST      | /api/ai/config/test    | 测试连接          |
| GET       | /api/ai/status         | 状态            |
| GET       | /api/ai/usage          | 调用记录          |
| GET       | /api/ai/quota          | 配额            |
| POST      | /api/ai/polish         | 润色需求 / 任务内容   |
| POST      | /api/ai/decompose      | 需求拆解为任务       |
| POST      | /api/ai/acceptance     | 生成验收标准        |
| POST      | /api/ai/chat           | 对话            |
| POST      | /api/ai/query          | 自然语言查询        |
| POST      | /api/ai/search         | 语义搜索          |
| GET       | /api/ai/kb/status      | 知识库状态         |
| POST      | /api/ai/kb/rebuild     | 全量重建索引        |
| POST      | /api/ai/kb/incremental | 增量更新索引        |
| DELETE    | /api/ai/cache          | 清理缓存          |

</details>


## 架构与目录

```text
taskflow/
├── conf/
│   └── conf.toml       # 服务配置（TOML 格式，兼容旧扁平 conf.ini）
├── app/                # 后端 Python 模块
│   ├── main.py         # FastAPI 应用与所有 API（唯一入口：python app/main.py）
│   ├── config.py       # 配置加载（tomllib 解析 TOML，兼容旧 conf.ini）
│   ├── auth.py         # 注册 / 登录校验、JWT、密码哈希
│   ├── store.py        # SQLite 存储层（账户隔离、权限矩阵、迁移）
│   ├── excel.py        # 统一表格模型 + Excel 生成（表格视图与导出同源）
│   ├── migration.py    # 旧 JSON + Excel 迁移
│   ├── backup.py       # 自动备份 / 校验 / 恢复
│   ├── ai_gateway.py   # AI 模型网关（云端 / Ollama 可切换）
│   ├── ai.py           # AI 板块路由（写作 / 查询 / 知识库 / 用量 / 配置）
│   └── kb.py           # 知识库（切片 / 向量 / 余弦检索 / 增量索引）
├── web/                # 前端（外链结构，无构建步骤）
│   ├── index.html      # 页面骨架
│   └── static/         # 静态资源
│       ├── style.css   # 全部样式
│       └── app.js      # 全部交互逻辑
├── scripts/            # 构建与部署脚本
│   ├── build_binary.sh # 一键打包单文件二进制
│   ├── deploy_binary.sh / taskflow.service
│   ├── docker-entrypoint.sh
│   └── taskflow.spec   # PyInstaller 配置
├── README.md           # 项目主文档
├── Dockerfile / docker-compose.yml / .env.example / requirements.txt
└── .github/workflows/  # 多架构镜像 / 双架构二进制自动构建
```

技术栈：后端 Python 3.11 + FastAPI + SQLite；前端原生 JS + CSS，无打包器；容器 `python:3.11-slim`；二进制由 PyInstaller 将 `web/` 内嵌为单文件。

## 安全说明

- 密码 PBKDF2-HMAC-SHA256 加盐哈希，绝不明文存储；会话 JWT + HttpOnly Cookie，支持强制下线，连续登录失败临时锁定。
- 数据按 `ownerId` 隔离；「查看全部数据」与 `?all=1` 仅管理员放行，普通成员无法越权查看他人数据。
- 备份包由服务端生成与管理，恢复需管理员权限并留审计日志；数据库、附件、备份落在宿主机 `data/`，`.gitignore` / `.dockerignore` 排除，不随源码上传或进镜像。
- AI 的 API Key 仅存后端 `settings`，绝不下发前端；AI 查询与语义搜索严格复用数据归属隔离，并配全局 / 每人每日配额与结果缓存。

## 已知限制

- 首页不提供导出 Excel；导出集中在需求管理与任务管理，按筛选结果生成。
- 逻辑删除不做回收站 / 恢复，数据留在库中、界面不再展示；附件物理文件交由 GC 清理。
- 单文件二进制为构建机同架构产物（x86_64 构建即 x86_64 二进制）；需要 arm64 请用 Docker 多架构镜像。
- AI 功能默认关闭，需在「设置 → AI 设置」启用并配置云端 API 或本地 Ollama。
