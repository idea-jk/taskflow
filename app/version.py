# -*- coding: utf-8 -*-
"""系统版本与更新检查辅助模块。

版本号来源优先级：环境变量 TASKFLOW_VERSION > 本文件 APP_VERSION 常量。
- 源码 / 单文件二进制：直接使用 APP_VERSION（发版时与 git tag 保持一致）
- Docker：镜像构建时由 GitHub Actions 注入 TASKFLOW_VERSION / TASKFLOW_BUILD_TIME / TASKFLOW_GIT_SHA
"""
import datetime
import os
import re
import sys

APP_VERSION = "0.0.7"

REPO = "idea-jk/taskflow"
RELEASES_URL = "https://github.com/%s/releases" % REPO
LATEST_API = "https://api.github.com/repos/%s/releases/latest" % REPO


def runtime_kind():
    """运行方式：docker（镜像注入） / binary（PyInstaller 单文件） / source（源码运行）。"""
    if (os.environ.get("TASKFLOW_RUNTIME") or "").strip().lower() == "docker":
        return "docker"
    if getattr(sys, "frozen", False):
        return "binary"
    return "source"


def current_version():
    """当前版本号（统一不带前导 v，页面展示时再拼 v，避免出现 vv0.0.6）。"""
    v = (os.environ.get("TASKFLOW_VERSION") or "").strip() or APP_VERSION
    return v[1:] if v[:1] in ("v", "V") else v


def build_time():
    """构建时间：环境变量优先；单文件二进制取可执行文件修改时间；源码运行返回空。"""
    v = (os.environ.get("TASKFLOW_BUILD_TIME") or "").strip()
    if v:
        return v
    if getattr(sys, "frozen", False):
        try:
            ts = os.path.getmtime(sys.executable)
            return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")
        except Exception:
            return ""
    return ""


def git_sha():
    return (os.environ.get("TASKFLOW_GIT_SHA") or "").strip()


def parse_version(v):
    """把 v0.0.3 / 0.0.3 解析为 (0, 0, 3)；开发版（含 dev）或无法解析返回 None。

    预发布/构建后缀（如 0.0.5-rc1、0.0.5+build7）按主版本比较，避免 rc 被误判为比正式版新。
    """
    s = str(v or "").strip().lower().lstrip("v")
    if not s or "dev" in s:
        return None
    s = re.split(r"[-+]", s, maxsplit=1)[0]
    nums = re.findall(r"\d+", s)
    return tuple(int(x) for x in nums[:4]) if nums else None


def is_newer(latest, current):
    """latest 是否比 current 新；任一无法解析（如开发版）返回 False。"""
    lv, cv = parse_version(latest), parse_version(current)
    if not lv or not cv:
        return False
    n = max(len(lv), len(cv))
    lv = lv + (0,) * (n - len(lv))
    cv = cv + (0,) * (n - len(cv))
    return lv > cv


class UpdateError(RuntimeError):
    """可展示给使用者的更新检查错误（文案为中文、不含技术细节）。"""


def fetch_latest(timeout=5.0):
    """请求 GitHub Releases 最新正式版。

    先走官方 API（可拿到更新说明）；API 限流或异常时降级为 releases/latest 页面重定向解析版本号，
    避免共享出口 IP 触发 GitHub 未认证限流后功能完全不可用。
    失败抛 UpdateError（由调用方决定如何提示/静默）。
    """
    # httpx 延迟导入：缺依赖时只让「检查更新」不可用并给出提示，
    # 不能让整个服务因为版本模块导入失败而启动不了。
    try:
        import httpx
    except ImportError:
        raise UpdateError("缺少 httpx 依赖，无法检查更新（请执行 pip install -r requirements.txt）")
    page = "https://github.com/%s/releases/latest" % REPO
    with httpx.Client(timeout=timeout, follow_redirects=False) as client:
        headers = {"Accept": "application/vnd.github+json", "User-Agent": "TaskFlow/%s" % current_version()}
        api_err = None
        try:
            r = client.get(LATEST_API, headers=headers)
            if r.status_code == 200:
                d = r.json()
                return {
                    "tag": (d.get("tag_name") or "").strip(),
                    "name": d.get("name") or d.get("tag_name") or "",
                    "url": d.get("html_url") or RELEASES_URL,
                    "publishedAt": d.get("published_at") or "",
                    "notes": (d.get("body") or "")[:1200],
                }
            if r.status_code == 404:
                raise UpdateError("暂无可用的 Releases 版本")
            api_err = "API %d" % r.status_code
        except UpdateError:
            raise
        except Exception as e:
            api_err = str(e)
        # 降级：releases/latest 会 302 到 /releases/tag/<tag>，无需 API 配额
        try:
            r2 = client.get(page, headers={"User-Agent": headers["User-Agent"]})
            loc = r2.headers.get("location") or ""
            m = re.search(r"/tag/([^/?#]+)", loc)
            if m:
                tag = m.group(1)
                url = loc if loc.startswith("http") else ("https://github.com" + loc)
                return {"tag": tag, "name": tag, "url": url, "publishedAt": "", "notes": ""}
            if r2.status_code == 404:
                raise UpdateError("暂无可用的 Releases 版本")
            raise RuntimeError("releases/latest 未返回 tag（API: %s, page: %s）" % (api_err, r2.status_code))
        except UpdateError:
            raise
        except Exception as e:
            raise UpdateError("无法连接更新服务器，请检查网络后重试") from e
