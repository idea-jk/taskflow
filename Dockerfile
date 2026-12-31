# TaskFlow 任务流 —— Docker 镜像
# 构建：docker compose build  或  docker build -t taskflow:latest .
FROM python:3.11-slim

# 构建期注入的版本信息（GitHub Actions 传入；本地 compose build 默认开发版）
ARG APP_VERSION="0.0.0-dev"
ARG APP_BUILD_TIME=""
ARG APP_GIT_SHA=""

ENV PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai \
    PIP_NO_CACHE_DIR=1 \
    TASKFLOW_RUNTIME=docker \
    TASKFLOW_VERSION=${APP_VERSION} \
    TASKFLOW_BUILD_TIME="${APP_BUILD_TIME}" \
    TASKFLOW_GIT_SHA=${APP_GIT_SHA}

LABEL org.opencontainers.image.title="TaskFlow" \
      org.opencontainers.image.version="${APP_VERSION}" \
      org.opencontainers.image.revision="${APP_GIT_SHA}" \
      org.opencontainers.image.created="${APP_BUILD_TIME}"

WORKDIR /app

# 先装依赖（利用层缓存）
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# 拷贝程序：后端 app/ + 前端 web/ + 配置 conf/ + 入口脚本；conf/conf.toml 作为首次启动模板
COPY app/ ./app/
COPY conf/ ./conf/
COPY web/ ./web/
COPY scripts/docker-entrypoint.sh ./docker-entrypoint.sh
RUN chmod +x docker-entrypoint.sh && mkdir -p /app/data

EXPOSE 8080

# 数据卷：数据库、附件、备份、证书、配置都放这里，由 compose 挂载持久化
VOLUME ["/app/data"]

ENTRYPOINT ["./docker-entrypoint.sh"]
