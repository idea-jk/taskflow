# TaskFlow 任务流 —— Docker 镜像
# 构建：docker compose build  或  docker build -t taskflow:latest .
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai \
    PIP_NO_CACHE_DIR=1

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
