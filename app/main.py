import argparse
import datetime
import hashlib
import logging
import os
import platform
import math
import re
import secrets
import sys
import threading
import time
from logging.handlers import RotatingFileHandler

import uvicorn
from fastapi import (Depends, FastAPI, File, Form, HTTPException, Request,
                     UploadFile)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException
from typing import Any, Dict, List, Optional

import auth as A
import backup as BK
import excel as XL
import migration as MIG
import ai as AI
import version as V
from config import load_config
from store import Store, FINE_TO_COARSE, ADMIN_GUARD, ensure_admin_guard, merge_history

app = FastAPI(title="TaskFlow 任务流")
store = None
HTTPS_FLAG = True
ACTIVE_CONF_PATH = ""   # 当前生效的配置文件路径（供「关于系统」展示）
UPDATE_CHECK_INTERVAL_MS = 24 * 3600 * 1000   # 自动检查更新间隔：24 小时

# O2：上传大小限制（仅限制大小，不限制文件类型以保持兼容）
MAX_UPLOAD_BYTES = 20 * 1024 * 1024   # 单文件 20MB
MAX_BODY_BYTES = 100 * 1024 * 1024    # 单次请求体 100MB


@app.middleware("http")
async def limit_body_size(request: Request, call_next):
    """按 Content-Length 挡住超大请求体，避免内存/磁盘被撑爆（超限返回 413）。"""
    cl = request.headers.get("content-length")
    if cl and cl.isdigit() and int(cl) > MAX_BODY_BYTES:
        return JSONResponse(status_code=413,
                            content={"detail": "请求内容超过 100MB 上限，请拆分后重试"})
    return await call_next(request)


async def _read_upload(f, limit=MAX_UPLOAD_BYTES):
    """分块读取上传文件并限制单文件大小，超限返回 413。"""
    chunks, total = [], 0
    while True:
        chunk = await f.read(1 << 20)
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise HTTPException(status_code=413, detail="单个文件超过 20MB 上限，请压缩后重试")
        chunks.append(chunk)
    return b"".join(chunks)

# 程序根目录：源码运行时 main.py 位于 app/ 下，故取上两级作为项目根；
# PyInstaller 打包后为可执行文件所在目录（与二进制同目录的外置 web/、conf/、data/）。
if getattr(sys, "frozen", False):
    APP_ROOT = os.path.dirname(os.path.abspath(sys.executable))
else:
    APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE_DIR = APP_ROOT  # 兼容旧代码引用


def _candidate_roots():
    """静态资源搜索根目录：
    1) PyInstaller 解压目录 _MEIPASS —— 单文件内嵌的 web/ 在这里，优先级最高；
    2) 程序根目录 APP_ROOT —— 外置 web/（可单独更新前端 / 源码直接运行）；
    3) 当前工作目录 —— 兼容源码直接运行。
    这样单个二进制(内嵌 web)可独立运行，同时外置 web/ 存在时也能覆盖内嵌版本。
    """
    roots = []
    meipass = getattr(sys, "_MEIPASS", None)
    if getattr(sys, "frozen", False) and meipass:
        roots.append(meipass)
    roots.append(APP_ROOT)
    cwd = os.path.abspath(os.getcwd())
    if cwd not in roots:
        roots.append(cwd)
    return roots


def _find_web_dir():
    """自动定位前端 index.html 所在目录：web/ > static/ > 根目录，逐个候选根搜索
    标准布局为 web/index.html + web/static/{style.css,app.js}"""
    for root in _candidate_roots():
        for rel in ("web", "static", ""):
            d = os.path.join(root, rel) if rel else root
            if os.path.isfile(os.path.join(d, "index.html")):
                return d
    return os.path.join(APP_ROOT, "web")


WEB_DIR = _find_web_dir()


def _find_static(fname):
    """在候选根的 web/static/ web/ static/ 根目录依次查找静态文件，兼容标准布局与打包运行"""
    for root in _candidate_roots():
        for rel in ("web/static", "web", "static", ""):
            d = os.path.join(root, rel) if rel else root
            p = os.path.join(d, fname)
            if os.path.isfile(p):
                return p
    return None
BACKUP_DIR = "data/backups"
ONLINE = {"home": "首页", "req": "需求", "task": "任务", "issue": "问题", "inbox": "灵感", "setting": "设置", "ai": "AI 助手"}


# ============================================================
# 全局错误处理：任何错误都返回 JSON，不向前端抛原始 HTML（消除 404 Not Found 页面）
# ============================================================
@app.exception_handler(StarletteHTTPException)
async def http_exc_handler(request: Request, exc: StarletteHTTPException):
    detail = str(exc.detail)
    # 将路由未命中导致的英文文案统一为中文（前端不再出现 "Not Found"）
    if exc.status_code == 404:
        detail = "请求的资源不存在，请刷新页面重试"
    elif exc.status_code == 405:
        detail = "请求方式不被支持"
    elif detail in ("Not Found", ""):
        detail = "请求失败，请稍后重试"
    return JSONResponse(status_code=exc.status_code, content={"detail": detail})


@app.exception_handler(RequestValidationError)
async def validation_exc_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422,
                        content={"detail": "请求参数有误，请检查输入"})


@app.exception_handler(Exception)
async def unhandled_exc_handler(request: Request, exc: Exception):
    return JSONResponse(status_code=500,
                        content={"detail": "服务器开小差了，请稍后重试"})


def now_ms():
    return int(time.time() * 1000)


def rand():
    return "".join(secrets.token_hex(1)) + A.new_id()


# ---------- 标签（纯文字、无 # 号、最多 5 个、自动提取可编辑） ----------
TAG_STOP = {
    "我们", "你们", "他们", "这个", "那个", "可以", "需要", "应该", "已经", "进行",
    "是否", "如何", "什么", "一下", "一些", "以及", "或者", "因为", "所以", "如果",
    "但是", "然后", "关于", "没有", "不是", "就是", "这里", "那里", "现在", "今天",
    "明天", "昨天", "大家", "一起", "一个", "两个", "三个", "问题", "事项", "内容",
    "标题", "描述", "详细", "具体", "直接", "使用", "通过", "按照", "根据", "对于",
    "并且", "同时", "还有", "主要", "相关", "每个", "所有", "部分", "第一", "第二",
}
TAG_HINT = (
    "移动端", "安全策略", "布局修复", "版本发布", "清单", "讨论", "标签", "权限",
    "登录", "设备", "备份", "恢复", "导出", "导入", "模板", "日期", "首页", "看板",
    "热力图", "时间线", "需求", "任务", "灵感", "文档", "说明", "测试", "设计",
    "发布", "上线", "部署", "服务器", "证书", "日志", "字体", "颜色", "外观", "主题",
    "深色", "浅色", "开关", "按钮", "弹窗", "菜单", "导航", "搜索", "筛选", "统计",
    "报表", "审计", "成员", "账户", "密码", "注册", "通知", "反馈", "异常", "报错",
    "修复", "优化", "调整", "更新", "同步", "清理", "缓存", "数据", "附件", "文件",
    "图片", "表格", "Excel", "JSON", "API", "AI", "HTTPS", "systemd", "SELinux",
    "Docker", "GitHub", "Linux",
)


def norm_tags(tags):
    """归一化标签：纯文字（去 # 号）、去空去重、最多 5 个、单个最长 30 字。"""
    out, seen = [], set()
    for t in (tags if isinstance(tags, list) else []):
        s = str(t or "").strip().lstrip("#").strip()[:30]
        if s and s not in seen:
            seen.add(s)
            out.append(s)
        if len(out) >= 5:
            break
    return out


def extract_tags(text, limit=5):
    """从标题+内容 / 书写内容自动提取关键词标签（纯文字，最多 5 个）。
    优先命中业务词表，再补英文词与中文高频词；用户可在前端增删改。
    """
    s = str(text or "").replace("#", " ")
    low = s.lower()
    found = []
    for kw in TAG_HINT:
        if kw.lower() in low and kw not in found:
            found.append(kw)
            if len(found) >= limit:
                return norm_tags(found)
    for w in re.findall(r"[A-Za-z][A-Za-z0-9_-]{1,20}", s):
        if w.lower() not in {x.lower() for x in found}:
            found.append(w)
            if len(found) >= limit:
                return norm_tags(found)
    if len(found) < limit:
        chunks = re.findall(r"[\u4e00-\u9fa5]{2,}", s)
        grams = {}
        for ch in chunks:
            for n in (3, 2):
                for i in range(len(ch) - n + 1):
                    g = ch[i:i + n]
                    if g in TAG_STOP or any(g in f or f in g for f in found):
                        continue
                    grams[g] = grams.get(g, 0) + 1
        for g, _ in sorted(grams.items(), key=lambda kv: (-kv[1], -len(kv[0])))[:limit - len(found)]:
            found.append(g)
    return norm_tags(found[:limit])


def max_login_devices():
    """单账号最多同时登录设备数（1–10，默认 3，管理员可在安全策略调整）。"""
    sec = store.get_setting("security", {}) or {}
    try:
        return max(1, min(10, int(sec.get("maxDevices", 3))))
    except (TypeError, ValueError):
        return 3


def active_sessions(user):
    return [s for s in ((user or {}).get("sessions") or []) if isinstance(s, dict) and s.get("sid")]


# ---------- Pydantic ----------
class History(BaseModel):
    time: int
    action: str
    detail: str = ""


class Attachment(BaseModel):
    id: str
    name: str
    size: int = 0
    type: str = ""


class Requirement(BaseModel):
    id: str = ""
    ownerId: str = ""
    title: str
    content: str = ""
    planStart: str = ""
    planEnd: str = ""
    priority: str = "中"
    status: str = "todo"
    createdAt: int = 0
    updatedAt: int = 0
    attachments: List[Attachment] = []
    history: List[History] = []


class Task(BaseModel):
    id: str = ""
    ownerId: str = ""
    parentId: str = ""
    requirementId: str = ""
    title: str
    content: str = ""
    planStart: str = ""
    planEnd: str = ""
    estHours: float = 0
    progress: int = 0
    status: str = "todo"
    codeBefore: str = ""
    codeAfter: str = ""
    actualStart: str = ""
    actualEnd: str = ""
    actualHours: float = 0
    completeNote: str = ""
    completedAt: int = 0
    createdAt: int = 0
    updatedAt: int = 0
    attachments: List[Attachment] = []
    history: List[History] = []
    # None 表示未传标签（由服务端自动提取）；[] 表示用户清空标签
    tags: Optional[List[str]] = None


class Issue(BaseModel):
    """问题：独立板块，可挂在某个任务或子任务下；处理信息只由处理/重开接口写入。"""
    id: str = ""
    ownerId: str = ""
    title: str
    content: str = ""
    severity: str = "一般"
    status: str = "open"
    taskId: str = ""
    assignee: str = ""
    resolvedBy: str = ""
    resolvedAt: int = 0
    closeNote: str = ""
    reopenCount: int = 0
    createdAt: int = 0
    updatedAt: int = 0
    attachments: List[Attachment] = []
    history: List[History] = []


class IssueCloseReq(BaseModel):
    note: str = ""


class IssueTaskApply(BaseModel):
    """任务弹窗「关联问题」小节一次提交：勾选/取消已有问题 + 新建问题（随任务保存一并生效）。"""
    taskId: str
    linkIds: List[str] = []
    unlinkIds: List[str] = []
    newIssues: List[Dict[str, Any]] = []


class RegisterReq(BaseModel):
    username: str
    password: str
    nickname: str = ""


class CreateUserReq(BaseModel):
    """管理员手动开通账户（绕过 allowRegister 开关）。"""
    username: str
    password: str
    nickname: str = ""
    role: str = "member"


class LoginReq(BaseModel):
    username: str
    password: str


class PwdReq(BaseModel):
    old: str
    new: str


class ProfileReq(BaseModel):
    nickname: str = ""
    avatar: Optional[str] = None


def client_ip(request: Request):
    xff = request.headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[0].strip()
    return request.client.host if request.client else ""


def audit(request, user, action, detail=""):
    store.add_audit({
        "id": A.new_id(), "ts": now_ms(),
        "userId": (user or {}).get("id", ""),
        "username": (user or {}).get("username", ""),
        "action": action, "detail": detail, "ip": client_ip(request),
    })


def perms_for(user):
    matrix = store.get_permissions_matrix() or {}
    # 管理员保底：即使库里被误改，也强制恢复关键权限，避免自锁
    ensure_admin_guard(matrix)
    return matrix.get(user.get("role", "member"), {})


def dict_map():
    return store.get_dict_map()


def get_current_user(request: Request):
    token = request.cookies.get(A.COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=401, detail="未登录")
    payload = A.decode_token(token, A.get_secret(store))
    if not payload:
        raise HTTPException(status_code=401, detail="登录已失效，请重新登录")
    user = store.get_user(payload.get("sub", ""))
    if not user:
        raise HTTPException(status_code=401, detail="账户不存在")
    if user.get("status") != "active":
        raise HTTPException(status_code=403, detail="账户已被禁用")
    sessions = user.get("sessions") or []
    sids = {s.get("sid") for s in sessions if isinstance(s, dict)}
    token_sid = payload.get("sid")
    # 修复强制下线绕过：只要 token 携带 sid，就必须仍在有效会话列表中。
    # 过去用 `if sessions:` 导致强制下线把 sessions 置空后跳过校验，旧 token 仍可用。
    # 历史 token（无 sid）放行以兼容老版本客户端。
    if token_sid and token_sid not in sids:
        raise HTTPException(status_code=401, detail="该会话已被强制下线")
    return user


def require_admin(user=Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return user


def need_perm(user, module, op):
    p = perms_for(user).get(module, {})
    allowed = p.get(op)
    if allowed is None:  # 细粒度项缺失时回退到粗粒度（老库兼容 + 防御）
        allowed = p.get(FINE_TO_COARSE.get(op, ""), False)
    if not allowed:
        raise HTTPException(status_code=403, detail="无“%s”权限（%s）" % (op, ONLINE.get(module, module)))


def _set_cookie(resp, token):
    resp.set_cookie(
        A.COOKIE_NAME, token, max_age=A.TOKEN_TTL,
        httponly=True, secure=HTTPS_FLAG, samesite="lax", path="/")


def _scope(request, user):
    """返回 (owner_id, all_data)：仅管理员且拥有 home.viewAll 权限、并带 ?all=1 时看全部。"""
    can_view_all = user.get("role") == "admin" and perms_for(user).get("home", {}).get("viewAll", False)
    all_data = can_view_all and request.query_params.get("all") == "1"
    return user.get("id", ""), all_data


# ================= 数据归属隔离（防越权 / IDOR） =================
def _is_admin(user):
    return user.get("role") == "admin"


def _require_owner(user, owner_id, what="数据"):
    """普通成员只能操作自己的数据；管理员放行。"""
    if not _is_admin(user) and owner_id and owner_id != user.get("id", ""):
        raise HTTPException(status_code=403, detail="无权访问他人的%s" % what)


def _owner_of(owner_type, owner_id):
    """按归属类型取出对象的 ownerId（创建者账号 id）。"""
    if owner_type == "req":
        obj = store.get_requirement(owner_id)
    elif owner_type == "task":
        obj = store.get_task(owner_id)
    elif owner_type == "issue":
        obj = store.get_issue(owner_id)
    elif owner_type == "avatar":
        # 头像归属于该用户本身
        return owner_id or ""
    else:
        return None
    return (obj or {}).get("ownerId", "") if obj else None


def _guard_owner_access(user, owner_type, owner_id, need_edit=False):
    """校验当前用户能否读/改某归属对象的附件与操作记录。

    - req/task：对象不存在→404；普通成员仅可访问自己创建的对象；管理员放行。
    - avatar：读取放行（头像需展示给他人），修改仅本人或管理员。
    """
    if owner_type not in ("req", "task", "issue", "avatar"):
        raise HTTPException(status_code=400, detail="ownerType 非法")
    if owner_type == "avatar":
        if need_edit:
            _require_owner(user, owner_id, "头像")
        return
    if owner_type == "req":
        obj = store.get_requirement(owner_id)
    elif owner_type == "task":
        obj = store.get_task(owner_id)
    else:
        obj = store.get_issue(owner_id)
    if not obj:
        raise HTTPException(status_code=404, detail="对象不存在")
    _require_owner(user, obj.get("ownerId", ""), "数据")


def _guard_file_access(user, fid, need_edit=False):
    """校验当前用户能否读/删某物理文件。

    文件归属以 attachments 反查为准：挂在本人 req/task/avatar 上即可访问；
    尚未挂载的孤儿文件回退到 files.ownerId（上传者）；管理员放行。
    头像文件读取放行（头像需展示），删除仍按归属校验。
    """
    if _is_admin(user):
        return
    rec = store.get_file_record(fid)
    if not rec:
        raise HTTPException(status_code=404, detail="文件不存在")
    refs = store.file_owners(fid)  # [(ownerType, ownerId), ...]
    if not refs:
        # 未挂载文件：仅上传者可访问
        _require_owner(user, rec.get("ownerId", ""), "文件")
        return
    for otype, oid in refs:
        if otype == "avatar":
            if not need_edit:
                return  # 头像图片允许所有登录用户读取
            if oid == user.get("id", ""):
                return
            continue
        owner = _owner_of(otype, oid)
        if owner is not None and (not owner or owner == user.get("id", "")):
            return
    raise HTTPException(status_code=403, detail="无权访问他人文件")


# ================= 鉴权 =================
@app.post("/api/auth/register")
async def register(req: RegisterReq, request: Request):
    name = (req.username or "").strip()
    ok, msg = A.validate_username(name)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    ok, msg = A.validate_password(req.password)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    if store.get_user_by_name(name):
        raise HTTPException(status_code=400, detail="账户已存在")
    is_first = store.count_users() == 0
    # O8：注册开关默认开启，管理员可在「设置→安全策略」关闭；首个管理员注册始终放行
    sec = store.get_setting("security", {}) or {}
    if not is_first and sec.get("allowRegister", True) is False:
        raise HTTPException(status_code=403, detail="注册已关闭，请联系管理员开通账户")
    salt = A.new_salt()
    user = store.create_user({
        "id": A.new_id(), "username": name,
        "email": name if A.is_email(name) else "",
        "pwdHash": A.hash_password(req.password, salt), "salt": salt,
        "nickname": (req.nickname or name).strip(),
        "role": "admin" if is_first else "member",
        "status": "active", "createdAt": now_ms(),
    })
    sid = A.new_id()
    user = store.update_user(user["id"], {
        "sessions": [{"sid": sid, "ip": client_ip(request), "loginAt": now_ms(),
                      "ua": request.headers.get("user-agent", "")[:120]}],
        "lastLogin": now_ms()})
    token = A.make_token(user, A.get_secret(store), sid)
    audit(request, user, "register", "注册账户 %s%s" % (name, "（首个管理员）" if is_first else ""))
    resp = JSONResponse({"ok": True, "user": _safe_user(user)})
    _set_cookie(resp, token)
    return resp


@app.post("/api/auth/login")
async def login(req: LoginReq, request: Request):
    name = (req.username or "").strip()
    user = store.get_user_by_name(name)
    sec = store.get_setting("security", {}) or {}
    maxf = sec.get("maxFailedAttempts", 5)
    lockm = sec.get("lockMinutes", 15)
    if not user:
        raise HTTPException(status_code=400, detail="账户或密码错误")
    if user.get("status") != "active":
        raise HTTPException(status_code=403, detail="账户已被禁用，请联系管理员")
    if user.get("lockedUntil", 0) > now_ms():
        left = int((user["lockedUntil"] - now_ms()) / 60000) + 1
        raise HTTPException(status_code=429, detail="账户已锁定，请 %d 分钟后再试" % left)
    if not A.verify_password(req.password, user.get("salt", ""), user.get("pwdHash", "")):
        fa = user.get("failedAttempts", 0) + 1
        fields = {"failedAttempts": fa}
        if fa >= maxf:
            fields["lockedUntil"] = now_ms() + lockm * 60000
            fields["failedAttempts"] = 0
        store.update_user(user["id"], fields)
        audit(request, user, "login_failed", "密码错误 累计 %d 次" % fa)
        raise HTTPException(status_code=400, detail="账户或密码错误")
    sid = A.new_id()
    # 单账号登录设备数限制：超出后自动淘汰最旧会话（同一浏览器多标签页共用 sid，算 1 台）
    limit = max_login_devices()
    sessions = active_sessions(user)[-(limit - 1):] if limit > 1 else []
    sessions.append({"sid": sid, "ip": client_ip(request), "loginAt": now_ms(),
                     "ua": request.headers.get("user-agent", "")[:120]})
    user = store.update_user(user["id"], {
        "sessions": sessions, "lastLogin": now_ms(), "failedAttempts": 0,
        "lockedUntil": 0})
    token = A.make_token(user, A.get_secret(store), sid)
    audit(request, user, "login", "登录成功")
    resp = JSONResponse({"ok": True, "user": _safe_user(user)})
    _set_cookie(resp, token)
    return resp


@app.post("/api/auth/logout")
async def logout(request: Request, user=Depends(get_current_user)):
    token = request.cookies.get(A.COOKIE_NAME, "")
    payload = A.decode_token(token, A.get_secret(store)) or {}
    sid = payload.get("sid")
    sessions = [s for s in (user.get("sessions") or []) if s.get("sid") != sid]
    store.update_user(user["id"], {"sessions": sessions})
    audit(request, user, "logout", "退出登录")
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(A.COOKIE_NAME, path="/")
    return resp


@app.get("/api/auth/sessions")
async def my_sessions(request: Request, user=Depends(get_current_user)):
    """当前账户的在线设备列表（按登录时间升序），标记当前设备。"""
    token = request.cookies.get(A.COOKIE_NAME, "")
    cur_sid = (A.decode_token(token, A.get_secret(store)) or {}).get("sid")
    items = [dict(s, current=(s.get("sid") == cur_sid)) for s in active_sessions(user)]
    return {"maxDevices": max_login_devices(), "items": items}


@app.post("/api/auth/sessions/logout-others")
async def logout_other_sessions(request: Request, user=Depends(get_current_user)):
    """本人自助退出其他设备，仅保留当前会话。"""
    token = request.cookies.get(A.COOKIE_NAME, "")
    cur_sid = (A.decode_token(token, A.get_secret(store)) or {}).get("sid")
    keep = [s for s in active_sessions(user) if cur_sid and s.get("sid") == cur_sid]
    store.update_user(user["id"], {"sessions": keep})
    audit(request, user, "logout_others", "退出其他设备")
    return {"ok": True}


@app.delete("/api/auth/sessions/{sid}")
async def kick_my_session(sid: str, request: Request, user=Depends(get_current_user)):
    """普通成员踢出自己名下的某一台设备（不可踢当前设备）。"""
    token = request.cookies.get(A.COOKIE_NAME, "")
    cur_sid = (A.decode_token(token, A.get_secret(store)) or {}).get("sid")
    if sid == cur_sid:
        raise HTTPException(status_code=400, detail="不能踢出当前设备，请使用退出登录")
    sessions = [s for s in active_sessions(user) if s.get("sid") != sid]
    store.update_user(user["id"], {"sessions": sessions})
    audit(request, user, "kick_session", "退出一台其他设备")
    return {"ok": True}


@app.get("/api/auth/me")
async def me(request: Request):
    token = request.cookies.get(A.COOKIE_NAME)
    if not token:
        return JSONResponse({"logged": False}, status_code=200)
    payload = A.decode_token(token, A.get_secret(store))
    if not payload:
        return JSONResponse({"logged": False}, status_code=200)
    user = store.get_user(payload.get("sub", ""))
    if not user or user.get("status") != "active":
        return JSONResponse({"logged": False}, status_code=200)
    # 修复：与 get_current_user 一致地校验会话，强制下线后 me 也返回未登录
    sessions = user.get("sessions") or []
    sids = {s.get("sid") for s in sessions if isinstance(s, dict)}
    token_sid = payload.get("sid")
    if token_sid and token_sid not in sids:
        return JSONResponse({"logged": False}, status_code=200)
    return {"logged": True, "user": _safe_user(user), "perms": perms_for(user),
            "dictMap": dict_map(), "isFirst": False}


def _safe_user(user):
    # 头像以关联表为权威，回退到旧 users.avatar 字段
    avatar = store.get_avatar(user["id"]) or user.get("avatar", "")
    return {
        "id": user["id"], "username": user["username"],
        "nickname": user.get("nickname", ""), "email": user.get("email", ""),
        "avatar": avatar,
        "role": user.get("role", "member"), "status": user.get("status"),
        "lastLogin": user.get("lastLogin", 0), "createdAt": user.get("createdAt", 0),
    }


@app.put("/api/auth/password")
async def change_password(req: PwdReq, request: Request, user=Depends(get_current_user)):
    if not A.verify_password(req.old, user.get("salt", ""), user.get("pwdHash", "")):
        raise HTTPException(status_code=400, detail="原密码错误")
    ok, msg = A.validate_password(req.new)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    salt = A.new_salt()
    sid = A.new_id()
    # O7：改密后清空其他所有会话，仅保留并重新签发当前会话，被盗号后能立即止损
    store.update_user(user["id"], {
        "pwdHash": A.hash_password(req.new, salt), "salt": salt,
        "sessions": [{"sid": sid, "ip": client_ip(request), "loginAt": now_ms()}],
    })
    audit(request, user, "change_password", "修改密码")
    resp = JSONResponse({"ok": True})
    _set_cookie(resp, A.make_token(user, A.get_secret(store), sid))
    return resp


@app.put("/api/auth/profile")
async def change_profile(req: ProfileReq, request: Request, user=Depends(get_current_user)):
    fields = {"nickname": (req.nickname or "").strip() or user.get("nickname", "")}
    if req.avatar is not None:
        fields["avatar"] = (req.avatar or "").strip()
    store.update_user(user["id"], fields)
    audit(request, user, "edit_profile", "修改个人资料")
    return {"ok": True, "avatar": fields.get("avatar", user.get("avatar", ""))}


# ================= 账户管理（管理员） =================
@app.get("/api/users")
async def list_users(user=Depends(require_admin)):
    rows = store.list_users()
    for u in rows:
        u.pop("pwdHash", None)
        u.pop("salt", None)
        sess = active_sessions(u)
        u["sessions"] = sess
        u["onlineCount"] = len(sess)
    return rows


@app.post("/api/users")
async def admin_create_user(req: CreateUserReq, request: Request, admin=Depends(require_admin)):
    """管理员手动开通账户：绕过 allowRegister 开关，可设初始密码与角色。"""
    name = (req.username or "").strip()
    ok, msg = A.validate_username(name)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    ok, msg = A.validate_password(req.password)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    role = req.role or "member"
    if role not in ("admin", "member"):
        raise HTTPException(status_code=400, detail="角色只能是 admin 或 member")
    if store.get_user_by_name(name):
        raise HTTPException(status_code=400, detail="账户已存在")
    salt = A.new_salt()
    user = store.create_user({
        "id": A.new_id(), "username": name,
        "email": name if A.is_email(name) else "",
        "pwdHash": A.hash_password(req.password, salt), "salt": salt,
        "nickname": (req.nickname or name).strip(),
        "role": role, "status": "active", "createdAt": now_ms(),
    })
    audit(request, admin, "create_user",
          "开通账户 %s（%s）" % (name, "管理员" if role == "admin" else "成员"))
    return {"ok": True, "user": _safe_user(user)}


@app.get("/api/users/names")
async def list_user_names(user=Depends(get_current_user)):
    """供问题「处理人」等下拉选择：仅返回启用成员的昵称/用户名，不含会话等敏感信息。"""
    out = []
    for u in store.list_users():
        if u.get("status") != "active":
            continue
        name = (u.get("nickname") or u.get("username") or "").strip()
        if name and name not in out:
            out.append(name)
    return out


@app.put("/api/users/{uid}")
async def update_user_status(uid: str, request: Request,
                             role: str = Form(None), status: str = Form(None),
                             force_logout: int = Form(0), admin=Depends(require_admin)):
    tgt = store.get_user(uid)
    if not tgt:
        raise HTTPException(status_code=404, detail="账户不存在")
    fields = {}
    if role in ("admin", "member"):
        fields["role"] = role
    if status in ("active", "disabled"):
        fields["status"] = status
    if force_logout:
        fields["sessions"] = []
    if uid == admin["id"] and fields.get("role") == "member":
        raise HTTPException(status_code=400, detail="不能取消自己的管理员身份")
    if uid == admin["id"] and fields.get("status") == "disabled":
        raise HTTPException(status_code=400, detail="不能禁用自己")
    store.update_user(uid, fields)
    audit(request, admin, "manage_user", "调整账户 %s: %s" % (tgt.get("username"), fields))
    return {"ok": True}


@app.delete("/api/users/{uid}/sessions/{sid}")
async def admin_kick_session(uid: str, sid: str, request: Request, admin=Depends(require_admin)):
    """管理员强制踢出指定账户的某一台在线设备。"""
    tgt = store.get_user(uid)
    if not tgt:
        raise HTTPException(status_code=404, detail="账户不存在")
    sessions = [s for s in active_sessions(tgt) if s.get("sid") != sid]
    store.update_user(uid, {"sessions": sessions})
    audit(request, admin, "kick_session", "强制下线账户 %s 的一台设备" % tgt.get("username"))
    return {"ok": True}


# ================= 设置：权限 / 安全 / 审计 =================
@app.get("/api/settings/permissions")
async def get_permissions(user=Depends(get_current_user)):
    return store.get_permissions_matrix()


@app.put("/api/settings/permissions")
async def put_permissions(payload: dict, request: Request, admin=Depends(require_admin)):
    # 管理员保底：强制保留进首页/进设置/进功能权限页，防止把自己锁死
    guarded = ensure_admin_guard(payload)
    store.set_permissions_matrix(payload)
    # 同步写回 settings 作为兼容快照（迁移/备份用）
    store.set_setting("permissions", payload)
    audit(request, admin, "edit_permissions", "调整功能权限矩阵")
    return {"ok": True, "guarded": guarded}


# ================= 字典表 =================
@app.get("/api/dicts")
async def get_dicts(type: Optional[str] = None, user=Depends(get_current_user)):
    """返回字典项；不传 type 时返回全部分组。"""
    return store.get_dicts(type)


@app.get("/api/dicts/map")
async def get_dict_map(user=Depends(get_current_user)):
    """返回 {type: {code: name}}，供前端把 code 转成显示名。"""
    return store.get_dict_map()


@app.put("/api/dicts/{dtype}/{code}")
async def put_dict_item(dtype: str, code: str, payload: dict, request: Request,
                        admin=Depends(require_admin)):
    if dtype not in ("priority", "req_status", "task_status", "issue_status"):
        raise HTTPException(status_code=400, detail="字典类型非法")
    store.set_dict_item(dtype, code, str(payload.get("name", "")), int(payload.get("sortOrder", 0)))
    audit(request, admin, "edit_dict", "调整字典 %s/%s" % (dtype, code))
    return {"ok": True}


@app.get("/api/settings/security")
async def get_security(user=Depends(get_current_user)):
    return store.get_setting("security", {})


@app.put("/api/settings/security")
async def put_security(payload: dict, request: Request, admin=Depends(require_admin)):
    cfg = dict(payload or {})
    if "maxDevices" in cfg:
        try:
            n = int(cfg["maxDevices"])
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="登录设备数需为 1–10 的整数")
        if n < 1 or n > 10:
            raise HTTPException(status_code=400, detail="登录设备数需在 1–10 之间")
        cfg["maxDevices"] = n
        # 上限调小时立即按最近登录裁剪所有账户的超额会话
        for u in store.list_users():
            sess = active_sessions(u)
            if len(sess) > n:
                store.update_user(u["id"], {"sessions": sess[-n:]})
    store.set_setting("security", cfg)
    audit(request, admin, "edit_security", "调整安全策略")
    return {"ok": True}


@app.get("/api/settings/appearance")
async def get_appearance(user=Depends(get_current_user)):
    """外观设置：主题与登录背景。登录页未登录时走 /api/appearance/public。"""
    return store.get_setting("appearance", {})


@app.get("/api/appearance/public")
async def get_appearance_public():
    """登录/注册页在登录前读取外观设置（无需鉴权），并附带注册开关状态（O8）。"""
    cfg = dict(store.get_setting("appearance", {}) or {})
    sec = store.get_setting("security", {}) or {}
    cfg["allowRegister"] = store.count_users() == 0 or (sec.get("allowRegister", True) is not False)
    return cfg


@app.put("/api/settings/appearance")
async def put_appearance(payload: dict, request: Request, admin=Depends(require_admin)):
    allowed = {"theme", "bgMode", "bgColor", "bgImage", "bgPreset"}
    cur = store.get_setting("appearance", {}) or {}
    for k in allowed:
        if k in payload:
            cur[k] = payload[k]
    store.set_setting("appearance", cur)
    audit(request, admin, "edit_appearance", "调整外观设置")
    return cur


# ================= 系统版本与更新检查 =================
def _update_cfg():
    cfg = store.get_setting("update", {}) or {}
    return {"autoCheck": cfg.get("autoCheck", True) is not False}


def _update_state():
    st = store.get_setting("update_state", {}) or {}
    return {
        "lastCheck": st.get("lastCheck", 0) or 0,
        "latest": st.get("latest", "") or "",
        "hasUpdate": bool(st.get("hasUpdate")),
        "name": st.get("name", "") or "",
        "url": st.get("url") or V.RELEASES_URL,
        "publishedAt": st.get("publishedAt", "") or "",
        "notes": st.get("notes", "") or "",
        "error": st.get("error", "") or "",
    }


def _do_check_update():
    """请求 GitHub Releases 并缓存检查结果；失败时保留上次成功结果并记录 error。"""
    cur = V.current_version()
    state = {
        "lastCheck": now_ms(), "current": cur, "latest": "", "hasUpdate": False,
        "name": "", "url": V.RELEASES_URL, "publishedAt": "", "notes": "", "error": "",
    }
    try:
        rel = V.fetch_latest()
        state["latest"] = rel["tag"]
        state["hasUpdate"] = V.is_newer(rel["tag"], cur)
        state["name"] = rel["name"]
        state["url"] = rel["url"]
        state["publishedAt"] = rel["publishedAt"]
        state["notes"] = rel["notes"]
    except Exception as e:
        logging.info("[update] 检查更新失败：%s" % e)
        state["error"] = str(e) if isinstance(e, V.UpdateError) else "无法连接更新服务器，请检查网络后重试"
        prev = store.get_setting("update_state", {}) or {}
        if prev.get("latest"):
            state["latest"] = prev.get("latest", "")
            state["hasUpdate"] = bool(prev.get("hasUpdate"))
            state["name"] = prev.get("name", "")
            state["url"] = prev.get("url") or V.RELEASES_URL
            state["publishedAt"] = prev.get("publishedAt", "")
            state["notes"] = prev.get("notes", "")
    store.set_setting("update_state", state)
    return state


@app.get("/api/system/version")
def system_version(user=Depends(get_current_user)):
    """系统信息：版本、运行方式、运行环境、数据/配置路径与最近一次更新检查结果。"""
    need_perm(user, "setting", "view")
    try:
        data_dir = os.path.dirname(os.path.abspath(store.db_path))
    except Exception:
        data_dir = ""
    return {
        "version": V.current_version(),
        "runtime": V.runtime_kind(),
        "buildTime": V.build_time(),
        "gitSha": V.git_sha(),
        "os": platform.system() or "",
        "arch": platform.machine() or "",
        "python": platform.python_version(),
        "dataDir": data_dir,
        "confPath": ACTIVE_CONF_PATH or "",
        "repo": V.REPO,
        "releasesUrl": V.RELEASES_URL,
        "autoCheck": _update_cfg()["autoCheck"],
        "update": _update_state(),
    }


@app.post("/api/system/check-update")
def system_check_update(request: Request, user=Depends(get_current_user)):
    """手动检查更新；失败也返回 200 + error 字段，由前端友好提示。"""
    need_perm(user, "setting", "view")
    st = _do_check_update()
    logging.info("[update] 手动检查更新：current=%s latest=%s" % (
        st.get("current"), st.get("latest") or "-"))
    return st


@app.get("/api/settings/update")
async def get_update_settings(user=Depends(get_current_user)):
    need_perm(user, "setting", "view")
    return _update_cfg()


@app.put("/api/settings/update")
def put_update_settings(payload: dict, request: Request, admin=Depends(require_admin)):
    cfg = _update_cfg()
    cfg["autoCheck"] = bool((payload or {}).get("autoCheck", True))
    store.set_setting("update", cfg)
    audit(request, admin, "edit_update", "自动检查更新：" + ("开启" if cfg["autoCheck"] else "关闭"))
    return {"ok": True, "autoCheck": cfg["autoCheck"]}


@app.get("/api/audit")
async def get_audit(request: Request, admin=Depends(require_admin)):
    return store.list_audit(300)


@app.delete("/api/audit")
async def clear_audit(request: Request, admin=Depends(require_admin)):
    store.clear_audit()
    audit(request, admin, "clear_audit", "清空审计日志")
    return {"ok": True}


# ================= 需求 =================
# ================= 灵感（存 settings.inbox_items，随备份一起保存） =================
def _inbox_all():
    items = store.get_setting("inbox_items", [])
    return items if isinstance(items, list) else []


def _inbox_visible(user):
    items = _inbox_all()
    if _is_admin(user):
        return items
    uid = user.get("id", "")
    return [x for x in items if not x.get("ownerId") or x.get("ownerId") == uid]


@app.get("/api/inbox")
async def list_inbox(user=Depends(get_current_user)):
    need_perm(user, "inbox", "view")
    return sorted(_inbox_visible(user), key=lambda x: x.get("createdAt", 0), reverse=True)


@app.post("/api/inbox")
async def create_inbox(payload: dict, user=Depends(get_current_user)):
    need_perm(user, "inbox", "create")
    text = str(payload.get("text", "")).strip()[:2000]
    if not text:
        raise HTTPException(status_code=400, detail="请输入速记内容")
    # 未显式传 tags 时自动从书写内容提取；传 [] 表示用户手动清空标签
    tags = norm_tags(payload["tags"]) if "tags" in payload and payload["tags"] is not None else extract_tags(text)
    item = {"id": A.new_id(), "ownerId": user.get("id", ""),
            "text": text, "tags": tags, "createdAt": now_ms()}
    items = _inbox_all()
    items.append(item)
    store.set_setting("inbox_items", items)
    return item


@app.put("/api/inbox/{iid}")
async def update_inbox(iid: str, payload: dict, user=Depends(get_current_user)):
    need_perm(user, "inbox", "edit")
    items = _inbox_all()
    target = next((x for x in items if x.get("id") == iid), None)
    if not target:
        raise HTTPException(status_code=404, detail="速记不存在")
    _require_owner(user, target.get("ownerId", ""), "速记")
    text = str(payload.get("text", target.get("text", ""))).strip()[:2000]
    if not text:
        raise HTTPException(status_code=400, detail="速记内容不能为空")
    if "tags" in payload and payload["tags"] is not None:
        tags = norm_tags(payload["tags"])
    elif text != target.get("text", ""):
        tags = extract_tags(text)
    else:
        tags = norm_tags(target.get("tags", []))
    target["text"] = text
    target["tags"] = tags
    target["updatedAt"] = now_ms()
    store.set_setting("inbox_items", items)
    return target


@app.delete("/api/inbox/{iid}")
async def delete_inbox(iid: str, user=Depends(get_current_user)):
    need_perm(user, "inbox", "delete")
    items = _inbox_all()
    target = next((x for x in items if x.get("id") == iid), None)
    if not target:
        raise HTTPException(status_code=404, detail="速记不存在")
    _require_owner(user, target.get("ownerId", ""), "速记")
    store.set_setting("inbox_items", [x for x in items if x.get("id") != iid])
    return {"ok": True}


@app.get("/api/requirements")
async def list_requirements(request: Request, user=Depends(get_current_user)):
    need_perm(user, "req", "view")
    owner, all_data = _scope(request, user)
    return store.list_requirements(owner if not all_data else None, all_data)


@app.post("/api/requirements")
async def create_requirement(req: Requirement, request: Request, user=Depends(get_current_user)):
    need_perm(user, "req", "create")
    data = req.model_dump()
    if not data["id"]:
        data["id"] = A.new_id()
    data["ownerId"] = user["id"]
    if not data["createdAt"]:
        data["createdAt"] = now_ms()
    data["updatedAt"] = now_ms()
    _ensure_unique_title("req", data, request, user)
    store.save_requirement(data)
    audit(request, user, "create_req", "新建需求「%s」" % data.get("title", ""))
    return data


@app.put("/api/requirements/{rid}")
async def update_requirement(rid: str, req: Requirement, request: Request, user=Depends(get_current_user)):
    need_perm(user, "req", "edit")
    old = store.get_requirement(rid)
    if not old:
        raise HTTPException(status_code=404, detail="需求不存在")
    if old.get("ownerId") and old["ownerId"] != user["id"] and user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="无权修改他人数据")
    data = req.model_dump()
    data["id"] = rid
    data["ownerId"] = old.get("ownerId", "") or user["id"]
    data["createdAt"] = old.get("createdAt", now_ms())
    data["updatedAt"] = now_ms()
    data["history"] = merge_history(old.get("history"), data.get("history"))  # O1
    _ensure_unique_title("req", data, request, user, exclude_id=rid)
    store.save_requirement(data)
    return data


@app.delete("/api/requirements/{rid}")
async def delete_requirement(rid: str, request: Request, user=Depends(get_current_user)):
    need_perm(user, "req", "delete")
    old = store.get_requirement(rid)
    if not old:
        raise HTTPException(status_code=404, detail="需求不存在")
    if old.get("ownerId") and old["ownerId"] != user["id"] and user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="无权删除他人数据")
    # 逻辑删除：先取消关联任务（保留任务 + 记操作日志），再删除需求本体
    unlinked = store.unlink_requirement(rid, "此任务需求被删除，已取消关联")
    store.delete_requirement(rid)
    audit(request, user, "delete_req", "删除需求 %s（取消关联 %d 个任务）" % (rid, unlinked))
    return {"ok": True, "unlinked": unlinked}


@app.post("/api/requirements/{rid}/to-task")
async def req_to_task(rid: str, request: Request, user=Depends(get_current_user)):
    need_perm(user, "req", "toTask")
    r = store.get_requirement(rid)
    if not r:
        raise HTTPException(status_code=404, detail="需求不存在")
    _require_owner(user, r.get("ownerId", ""), "需求")
    _title = (r.get("title", "").strip() or "由需求生成的任务")
    # 已存在同名任务时：若已关联本需求则直接复用跳转，避免重复转任务产生重名
    owner, all_data = _scope(request, user)
    dup = store.find_by_title("task", _title, owner if not all_data else None, all_data=all_data)
    if dup:
        if dup.get("requirementId") == rid:
            return dup
        raise HTTPException(status_code=400, detail="任务标题已存在，请勿重复创建")
    tid = A.new_id()
    _content = r.get("content", "")
    task = {
        "id": tid, "ownerId": r.get("ownerId", "") or user["id"],
        "parentId": "", "requirementId": rid,
        "title": _title,
        "content": _content,
        "tags": extract_tags(_title + " " + _content),
        "planStart": r.get("planStart", ""), "planEnd": r.get("planEnd", ""),
        "estHours": 0, "progress": 0, "status": "todo",
        "codeBefore": "", "codeAfter": "", "actualStart": "", "actualEnd": "",
        "actualHours": 0, "completeNote": "", "completedAt": 0,
        "createdAt": now_ms(), "updatedAt": now_ms(), "attachments": [],
        "history": [{"time": now_ms(), "action": "由需求转为任务",
                     "detail": "需求「%s」一键转为任务并建立关联" % r.get("title", "")}],
    }
    store.save_task(task)
    hist = r.get("history", [])
    hist.append({"time": now_ms(), "action": "转为任务", "detail": "生成任务「%s」" % task["title"]})
    r["history"] = hist
    r["updatedAt"] = now_ms()
    if r.get("status") == "todo":
        r["status"] = "doing"
    store.save_requirement(r)
    audit(request, user, "req_to_task", "需求「%s」转为任务" % r.get("title", ""))
    return task  # 前端可直接跳转到任务并选中


@app.post("/api/requirements/{rid}/cancel")
async def cancel_requirement(rid: str, req: Requirement, request: Request,
                             user=Depends(get_current_user)):
    need_perm(user, "req", "cancel")
    old = store.get_requirement(rid)
    if not old:
        raise HTTPException(status_code=404, detail="需求不存在")
    if old.get("ownerId") and old["ownerId"] != user["id"] and user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="无权修改他人数据")
    data = req.model_dump()
    data["id"] = rid
    data["status"] = "cancelled"
    data["ownerId"] = old.get("ownerId", "") or user["id"]
    data["createdAt"] = old.get("createdAt", now_ms())
    data["updatedAt"] = now_ms()
    store.save_requirement(data)
    audit(request, user, "cancel_req", "取消需求「%s」" % data.get("title", ""))
    return data


# ================= 任务 =================
@app.get("/api/tasks")
async def list_tasks(request: Request, user=Depends(get_current_user)):
    need_perm(user, "task", "view")
    owner, all_data = _scope(request, user)
    tasks = store.list_tasks(owner if not all_data else None, all_data)
    # 任务列表徽标：只统计「直接关联到该任务节点」的问题数（不含子任务汇总），一次聚合避免 N+1
    counts = store.issue_counts_by_task()
    for t in tasks:
        c = counts.get(t.get("id") or "") or {}
        t["issueCount"] = c.get("total", 0)
        t["issueOpenCount"] = c.get("open", 0)
    return tasks


def _check_task_parent(data, user, tid=None, old_parent_id=None):
    """子任务挂靠校验：防环、父任务存在性与归属一致；新建或改挂时校验时间范围并同步需求归属。"""
    parent_id = (data.get("parentId") or "").strip()
    if not parent_id:
        return
    if tid and (parent_id == tid or parent_id in store.list_descendants(tid)):
        raise HTTPException(status_code=400, detail="所属主任务不能是自身或其子任务")
    parent = store.get_task(parent_id)
    if not parent:
        raise HTTPException(status_code=400, detail="所属主任务不存在")
    p_owner = parent.get("ownerId", "")
    if p_owner and p_owner != user["id"] and user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="无权挂靠他人主任务")
    if tid is None or parent_id != (old_parent_id or ""):
        data["requirementId"] = parent.get("requirementId") or ""
        ps, pe = data.get("planStart") or "", data.get("planEnd") or ""
        prs, pre = parent.get("planStart") or "", parent.get("planEnd") or ""
        if prs and pre and ps and pe and (ps < prs or pe > pre):
            raise HTTPException(
                status_code=400,
                detail="时间不匹配，无法挂靠：所属主任务「%s」时间为 %s ~ %s，请先将子任务时间调整到此范围内，再保存挂靠"
                       % (parent.get("title", ""), prs, pre))


@app.post("/api/tasks")
async def create_task(t: Task, request: Request, user=Depends(get_current_user)):
    need_perm(user, "task", "create")
    data = t.model_dump()
    if not data["id"]:
        data["id"] = A.new_id()
    data["ownerId"] = user["id"]
    if not data["createdAt"]:
        data["createdAt"] = now_ms()
    data["updatedAt"] = now_ms()
    # 未传标签时从标题+内容自动提取；传 [] 表示用户清空标签（不显示）
    data["tags"] = (extract_tags(data.get("title", "") + " " + data.get("content", ""))
                    if data.get("tags") is None else norm_tags(data["tags"]))
    _ensure_unique_title("task", data, request, user)
    _check_task_hours(data)
    _check_task_parent(data, user)
    _sync_task_status(data)
    store.save_task(data)
    _maybe_autocomplete_req(data.get("requirementId", ""))
    return data


@app.put("/api/tasks/{tid}")
async def update_task(tid: str, t: Task, request: Request, user=Depends(get_current_user)):
    need_perm(user, "task", "edit")
    old = store.get_task(tid)
    if not old:
        raise HTTPException(status_code=404, detail="任务不存在")
    if old.get("ownerId") and old["ownerId"] != user["id"] and user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="无权修改他人数据")
    data = t.model_dump()
    data["id"] = tid
    data["ownerId"] = old.get("ownerId", "") or user["id"]
    data["createdAt"] = old.get("createdAt", now_ms())
    data["updatedAt"] = now_ms()
    data["history"] = merge_history(old.get("history"), data.get("history"))  # O1
    data["tags"] = (norm_tags(old.get("tags", [])) if data.get("tags") is None
                    else norm_tags(data["tags"]))
    # 子任务挂靠校验：防环、父任务存在性与归属一致；仅改挂时校验时间范围，存量编辑不阻断
    _ensure_unique_title("task", data, request, user, exclude_id=tid)
    _check_task_hours(data)
    _check_task_parent(data, user, tid=tid, old_parent_id=old.get("parentId"))
    _sync_task_status(data, old)
    store.save_task(data)
    _maybe_autocomplete_req(data.get("requirementId", ""))
    return data


@app.post("/api/tasks/{tid}/start")
async def start_task(tid: str, t: Task, request: Request, user=Depends(get_current_user)):
    need_perm(user, "task", "start")
    old = store.get_task(tid)
    if not old:
        raise HTTPException(status_code=404, detail="任务不存在")
    if old.get("ownerId") and old["ownerId"] != user["id"] and user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="无权修改他人数据")
    if old.get("status") != "todo":
        raise HTTPException(status_code=400, detail="只有「待开始」的任务可以开始")
    data = t.model_dump()
    data["id"] = tid
    data["status"] = "doing"
    data["ownerId"] = old.get("ownerId", "") or user["id"]
    data["createdAt"] = old.get("createdAt", now_ms())
    data["updatedAt"] = now_ms()
    data["history"] = merge_history(old.get("history"), data.get("history"))  # O1
    data["tags"] = norm_tags(old.get("tags", [])) if data.get("tags") is None else norm_tags(data["tags"])
    store.save_task(data)
    return data


@app.post("/api/tasks/{tid}/complete")
async def complete_task(tid: str, t: Task, request: Request, user=Depends(get_current_user)):
    need_perm(user, "task", "complete")
    old = store.get_task(tid)
    if not old:
        raise HTTPException(status_code=404, detail="任务不存在")
    if old.get("ownerId") and old["ownerId"] != user["id"] and user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="无权修改他人数据")
    data = t.model_dump()
    data["id"] = tid
    data["status"] = "done"
    data["completedAt"] = now_ms()  # 服务端权威完成时间，避免调用方漏传
    data["ownerId"] = old.get("ownerId", "") or user["id"]
    data["createdAt"] = old.get("createdAt", now_ms())
    data["updatedAt"] = now_ms()
    data["history"] = merge_history(old.get("history"), data.get("history"))  # O1
    data["tags"] = norm_tags(old.get("tags", [])) if data.get("tags") is None else norm_tags(data["tags"])
    _check_task_hours(data, actual=True)
    _sync_task_status(data)
    store.save_task(data)
    _maybe_autocomplete_req(data.get("requirementId", ""))
    audit(request, user, "complete_task", "完成任务「%s」" % data.get("title", ""))
    return data


def _valid_iso_date(s):
    try:
        return datetime.date.fromisoformat(str(s or "")[:10])
    except Exception:
        return None


def _ensure_unique_title(kind, data, request, user, exclude_id=None):
    """需求/任务标题判重：只比未删除的同类型数据，范围与「查看全部数据」一致。"""
    owner, all_data = _scope(request, user)
    dup = store.find_by_title(kind, data.get("title", ""), owner if not all_data else None,
                              all_data=all_data, exclude_id=exclude_id)
    if dup:
        label = "需求" if kind == "req" else "任务"
        raise HTTPException(status_code=400, detail="%s标题已存在，请勿重复创建" % label)


def _check_task_hours(data, actual=False):
    """工时与日期校验：预计 ≥0.5h、实际 ≥0.1h，均不超过对应起止天数 × 24h。"""
    s_key, e_key = ("actualStart", "actualEnd") if actual else ("planStart", "planEnd")
    h_key = "actualHours" if actual else "estHours"
    label = "实际" if actual else "计划"
    d1, d2 = _valid_iso_date(data.get(s_key)), _valid_iso_date(data.get(e_key))
    if not d1 or not d2:
        raise HTTPException(status_code=400, detail="请填写%s开始日期和结束日期" % label)
    if d2 < d1:
        raise HTTPException(status_code=400, detail="%s结束不能早于%s开始" % (label, label))
    days = (d2 - d1).days + 1
    hlabel = "实际工时" if actual else "预计工时"
    try:
        hours = float(data.get(h_key) or 0)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="%s必须是有效数字" % hlabel)
    if not math.isfinite(hours):
        raise HTTPException(status_code=400, detail="%s必须是有效数字" % hlabel)
    min_h = 0.1 if actual else 0.5
    if hours < min_h:
        raise HTTPException(status_code=400, detail="%s不能小于 %s 小时" % (hlabel, min_h))
    if hours > days * 24:
        raise HTTPException(
            status_code=400,
            detail="%s不能超过 %d 天的上限 %d 小时（%s起止天数 × 24h）"
                   % (hlabel, days, days * 24, label))


def _sync_task_status(data, old=None):
    if data.get("status") == "done":
        data["progress"] = 100
        if not data.get("completedAt"):
            data["completedAt"] = now_ms()
    elif old and old.get("status") == "done":
        # 从「已完成」改回未完成时清空完成时间，避免再次完成被误判为「重新完成」
        data["completedAt"] = 0


def _maybe_autocomplete_req(req_id):
    """关联任务全部完成时自动把需求置为已完成（默认开启）。已完成 / 已取消需求保持不变。"""
    if not req_id:
        return
    sec = store.get_setting("security", {}) or {}
    if not sec.get("autoCompleteReq", True):
        return
    r = store.get_requirement(req_id)
    if not r or r.get("status") in ("done", "cancelled"):
        return
    subs = [t for t in store.list_tasks(all_data=True) if t.get("requirementId") == req_id]
    if subs and all(t.get("status") == "done" for t in subs):
        r["status"] = "done"
        r["updatedAt"] = now_ms()
        r.setdefault("history", []).append(
            {"time": now_ms(), "action": "自动完成", "detail": "关联任务全部完成，需求自动置为已完成"})
        store.save_requirement(r)


@app.delete("/api/tasks/{tid}")
async def delete_task(tid: str, request: Request, cascade: int = 1,
                      user=Depends(get_current_user)):
    need_perm(user, "task", "delete")
    old = store.get_task(tid)
    if not old:
        raise HTTPException(status_code=404, detail="任务不存在")
    if old.get("ownerId") and old["ownerId"] != user["id"] and user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="无权修改他人数据")
    # 非级联删除时，若存在未删除的子任务则阻断，避免留下父链断裂的孤儿子任务
    if not cascade:
        children = store.list_children(tid)
        if children:
            raise HTTPException(status_code=400,
                                detail="该任务下存在 %d 个子任务，请确认使用级联删除或先处理子任务" % len(children))
    # 逻辑删除：可级联子任务（服务端递归），附件关联保留
    deleted_ids = store.delete_task(tid, cascade=bool(cascade))
    # 删除策略：关联的问题不删、不级联删除，只退回「未关联」并记一条历史
    unlinked = store.unlink_task_issues(
        deleted_ids, "原关联任务「%s」已删除，已退回未关联" % (old.get("title", "")))
    audit(request, user, "delete_task",
          "删除任务 %s（含 %d 项，解绑问题 %d 条）" % (tid, len(deleted_ids), unlinked))
    return {"ok": True, "deleted": deleted_ids, "unlinkedIssues": unlinked}


@app.get("/api/tasks/{tid}/descendants")
async def task_descendants(tid: str, user=Depends(get_current_user)):
    """返回任务的所有后代 id（前端删除确认弹窗展示用）。"""
    need_perm(user, "task", "view")
    return store.list_descendants(tid)


# ================= 问题（独立板块 + 可关联任务/子任务 + 处理） =================
ISSUE_SEVERITIES = ("致命", "严重", "一般", "轻微")


def _issue_task_or_400(task_id, user):
    """校验问题要关联的任务/子任务存在且当前用户可挂靠；空值表示不关联，返回 None。"""
    tid = (task_id or "").strip()
    if not tid:
        return None
    t = store.get_task(tid)
    if not t:
        raise HTTPException(status_code=400, detail="关联的任务不存在")
    _require_owner(user, t.get("ownerId", ""), "任务")
    return t


@app.get("/api/issues")
async def list_issues(request: Request, user=Depends(get_current_user)):
    need_perm(user, "issue", "view")
    owner, all_data = _scope(request, user)
    return store.list_issues(owner if not all_data else None, all_data)


@app.post("/api/issues")
async def create_issue(it: Issue, request: Request, user=Depends(get_current_user)):
    need_perm(user, "issue", "create")
    data = it.model_dump()
    if not data["id"]:
        data["id"] = A.new_id()
    data["title"] = (data.get("title") or "").strip()
    if not data["title"]:
        raise HTTPException(status_code=400, detail="请填写问题标题")
    if data.get("severity") not in ISSUE_SEVERITIES:
        data["severity"] = "一般"
    _issue_task_or_400(data.get("taskId"), user)
    data["ownerId"] = user["id"]
    # 新建一律「待处理」：处理 / 重开只能走专用接口，保证必填说明与处理人留痕
    data["status"] = "open"
    data["resolvedBy"] = ""
    data["resolvedAt"] = 0
    data["closeNote"] = ""
    data["reopenCount"] = 0
    data["attachments"] = []
    now = now_ms()
    if not data["createdAt"]:
        data["createdAt"] = now
    data["updatedAt"] = now
    if not data.get("history"):
        data["history"] = [{"time": now, "action": "新建问题",
                            "detail": "新建问题「%s」，级别 %s" % (data["title"], data["severity"])}]
    store.save_issue(data)
    audit(request, user, "create_issue", "新建问题「%s」" % data["title"])
    return data


@app.put("/api/issues/{iid}")
async def update_issue(iid: str, it: Issue, request: Request, user=Depends(get_current_user)):
    need_perm(user, "issue", "edit")
    old = store.get_issue(iid)
    if not old:
        raise HTTPException(status_code=404, detail="问题不存在")
    _require_owner(user, old.get("ownerId", ""), "问题")
    data = it.model_dump()
    data["id"] = iid
    data["title"] = (data.get("title") or "").strip()
    if not data["title"]:
        raise HTTPException(status_code=400, detail="请填写问题标题")
    if data.get("severity") not in ISSUE_SEVERITIES:
        data["severity"] = old.get("severity") or "一般"
    _issue_task_or_400(data.get("taskId"), user)
    # 服务端权威字段：编辑接口不允许改解决状态 / 处理信息 / 附件（处理走 /close /reopen）
    data["ownerId"] = old.get("ownerId", "") or user["id"]
    data["status"] = old.get("status", "open")
    data["resolvedBy"] = old.get("resolvedBy", "")
    data["resolvedAt"] = old.get("resolvedAt", 0)
    data["closeNote"] = old.get("closeNote", "")
    data["reopenCount"] = old.get("reopenCount", 0)
    data["attachments"] = old.get("attachments", [])
    data["createdAt"] = old.get("createdAt", now_ms())
    data["updatedAt"] = now_ms()
    data["history"] = merge_history(old.get("history"), data.get("history"))
    store.save_issue(data)
    return data


@app.delete("/api/issues/{iid}")
async def delete_issue(iid: str, request: Request, user=Depends(get_current_user)):
    need_perm(user, "issue", "delete")
    old = store.get_issue(iid)
    if not old:
        raise HTTPException(status_code=404, detail="问题不存在")
    _require_owner(user, old.get("ownerId", ""), "问题")
    store.delete_issue(iid)
    audit(request, user, "delete_issue", "删除问题「%s」" % old.get("title", ""))
    return {"ok": True}


@app.post("/api/issues/{iid}/close")
async def close_issue(iid: str, payload: IssueCloseReq, request: Request,
                      user=Depends(get_current_user)):
    """标记已处理：解决说明必填，记录处理人与时间；已处理不可重复处理。"""
    need_perm(user, "issue", "close")
    old = store.get_issue(iid)
    if not old:
        raise HTTPException(status_code=404, detail="问题不存在")
    _require_owner(user, old.get("ownerId", ""), "问题")
    if old.get("status") == "closed":
        raise HTTPException(status_code=400, detail="该问题已处理")
    note = (payload.note or "").strip()
    if len(note) < 2:
        raise HTTPException(status_code=400, detail="请填写解决说明（至少 2 个字）")
    data = dict(old)
    now = now_ms()
    data.update(status="closed", closeNote=note,
                resolvedBy=user.get("nickname") or user.get("username") or "",
                resolvedAt=now, updatedAt=now)
    hist = list(old.get("history") or [])
    hist.append({"time": now, "action": "处理", "detail": "解决说明：%s" % note})
    data["history"] = hist
    store.save_issue(data)
    audit(request, user, "close_issue", "处理问题「%s」" % old.get("title", ""))
    return data


@app.post("/api/issues/{iid}/reopen")
async def reopen_issue(iid: str, request: Request, user=Depends(get_current_user)):
    """重新打开：已处理 → 待处理，清空处理信息（历史保留），重开次数 +1。"""
    need_perm(user, "issue", "close")
    old = store.get_issue(iid)
    if not old:
        raise HTTPException(status_code=404, detail="问题不存在")
    _require_owner(user, old.get("ownerId", ""), "问题")
    if old.get("status") != "closed":
        raise HTTPException(status_code=400, detail="只有已处理的问题可以重新打开")
    data = dict(old)
    now = now_ms()
    data.update(status="open", closeNote="", resolvedBy="", resolvedAt=0,
                reopenCount=int(old.get("reopenCount") or 0) + 1, updatedAt=now)
    hist = list(old.get("history") or [])
    hist.append({"time": now, "action": "重新打开", "detail": "问题重新打开，状态回到待处理"})
    data["history"] = hist
    store.save_issue(data)
    audit(request, user, "reopen_issue", "重新打开问题「%s」" % old.get("title", ""))
    return data


@app.post("/api/issues/apply-task")
async def apply_task_issues(payload: IssueTaskApply, request: Request,
                            user=Depends(get_current_user)):
    """任务弹窗「关联问题」小节：一次提交勾选关联 / 取消解绑 / 就地新建，随任务保存一并生效。"""
    task = store.get_task(payload.taskId or "")
    if not task:
        raise HTTPException(status_code=400, detail="任务不存在")
    _require_owner(user, task.get("ownerId", ""), "任务")
    link_ids = [x for x in (payload.linkIds or []) if x]
    unlink_ids = [x for x in (payload.unlinkIds or []) if x]
    new_issues = [x for x in (payload.newIssues or []) if isinstance(x, dict)]
    if not (link_ids or unlink_ids or new_issues):
        return {"ok": True, "created": [], "linked": 0, "unlinked": 0}
    if link_ids or unlink_ids:
        need_perm(user, "issue", "edit")
    if new_issues:
        need_perm(user, "issue", "create")
    now = now_ms()
    linked = unlinked = 0
    created = []
    tname = task.get("title", "")
    for iid in link_ids:
        it = store.get_issue(iid)
        if not it:
            raise HTTPException(status_code=400, detail="关联的问题不存在")
        _require_owner(user, it.get("ownerId", ""), "问题")
        if it.get("taskId") == task["id"]:
            continue
        it["taskId"] = task["id"]
        it["updatedAt"] = now
        it.setdefault("history", []).append(
            {"time": now, "action": "关联任务", "detail": "关联到任务「%s」" % tname})
        store.save_issue(it)
        linked += 1
    for iid in unlink_ids:
        it = store.get_issue(iid)
        if not it or it.get("taskId") != task["id"]:
            continue
        _require_owner(user, it.get("ownerId", ""), "问题")
        it["taskId"] = ""
        it["updatedAt"] = now
        it.setdefault("history", []).append(
            {"time": now, "action": "取消关联", "detail": "取消与任务「%s」的关联" % tname})
        store.save_issue(it)
        unlinked += 1
    for n in new_issues:
        title = str(n.get("title") or "").strip()
        if not title:
            continue
        sev = n.get("severity") if n.get("severity") in ISSUE_SEVERITIES else "一般"
        obj = {
            "id": A.new_id(), "ownerId": user["id"], "title": title,
            "content": "", "severity": sev, "status": "open",
            "taskId": task["id"], "assignee": "", "resolvedBy": "", "resolvedAt": 0,
            "closeNote": "", "reopenCount": 0, "createdAt": now, "updatedAt": now,
            "attachments": [],
            "history": [{"time": now, "action": "新建问题",
                         "detail": "在任务「%s」中新建问题，级别 %s" % (tname, sev)}],
        }
        store.save_issue(obj)
        created.append(obj)
    if created:
        audit(request, user, "create_issue",
              "在任务「%s」中新建 %d 条问题" % (tname, len(created)))
    return {"ok": True, "created": created, "linked": linked, "unlinked": unlinked}


# ================= 增量操作记录（只追加，不覆盖对象，避免附件被旧 state 覆盖）=================
class HistoryReq(BaseModel):
    action: str = ""
    detail: str = ""
    time: int = 0


@app.post("/api/requirements/{rid}/history")
async def append_req_history(rid: str, req: HistoryReq, request: Request,
                             user=Depends(get_current_user)):
    need_perm(user, "req", "edit")
    old = store.get_requirement(rid)
    if not old:
        raise HTTPException(status_code=404, detail="需求不存在")
    if old.get("ownerId") and old["ownerId"] != user["id"] and user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="无权修改他人数据")
    hist = store.append_history("req", rid, req.action, req.detail, req.time or now_ms())
    return {"ok": True, "history": hist}


@app.post("/api/tasks/{tid}/history")
async def append_task_history(tid: str, req: HistoryReq, request: Request,
                              user=Depends(get_current_user)):
    need_perm(user, "task", "edit")
    old = store.get_task(tid)
    if not old:
        raise HTTPException(status_code=404, detail="任务不存在")
    if old.get("ownerId") and old["ownerId"] != user["id"] and user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="无权修改他人数据")
    hist = store.append_history("task", tid, req.action, req.detail, req.time or now_ms())
    return {"ok": True, "history": hist}


# ================= 附件关联表（ownerType + ownerId 多态关联）=================
@app.get("/api/attachments")
async def get_attachments(ownerType: str, ownerId: str, user=Depends(get_current_user)):
    if ownerType not in ("req", "task", "issue", "avatar"):
        raise HTTPException(status_code=400, detail="ownerType 非法")
    _guard_owner_access(user, ownerType, ownerId, need_edit=False)
    return store.list_attachments(ownerType, ownerId)


@app.post("/api/attachments/sync")
async def sync_attachments(payload: dict, request: Request, user=Depends(get_current_user)):
    """增量同步某对象的附件列表；前端编辑表单保存后调用，只动关联表。"""
    owner_type = payload.get("ownerType", "")
    owner_id = payload.get("ownerId", "")
    atts = payload.get("attachments") or []
    if owner_type not in ("req", "task", "issue", "avatar"):
        raise HTTPException(status_code=400, detail="ownerType 非法")
    if not owner_id:
        raise HTTPException(status_code=400, detail="ownerId 不能为空")
    _guard_owner_access(user, owner_type, owner_id, need_edit=True)
    store.sync_attachments(owner_type, owner_id, atts)
    return {"ok": True, "attachments": store.list_attachments(owner_type, owner_id)}


# ================= 文件 =================
@app.post("/api/files")
async def upload_files(request: Request, user=Depends(get_current_user),
                       files: List[UploadFile] = File(...)):
    result = []
    for f in files:
        content = await _read_upload(f)
        h = hashlib.sha256(content).hexdigest()
        typ = f.content_type or "application/octet-stream"
        # 内容寻址去重：命中已有 hash 则复用 fid，不重复写物理文件；显示名仍用本次上传名
        existing = store.find_file_by_hash(h)
        if existing:
            fid = existing["id"]
            store.touch_file(fid, f.filename or "file", len(content), typ, user["id"])
        else:
            fid = A.new_id()
            store.save_file(fid, f.filename or "file", len(content), typ, content, user["id"], h)
        result.append({"id": fid, "name": f.filename or "file",
                       "size": len(content), "type": typ})
    return result


@app.get("/api/files/{fid}")
async def download_file(fid: str, user=Depends(get_current_user)):
    _guard_file_access(user, fid, need_edit=False)
    rec = store.get_file_record(fid)
    if not rec:
        raise HTTPException(status_code=404, detail="文件不存在")
    path = os.path.join(store.upload_dir, fid)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="文件丢失")
    return FileResponse(path, media_type=rec.get("type") or "application/octet-stream",
                        filename=rec.get("name") or fid)


@app.delete("/api/files/{fid}")
async def delete_file(fid: str, user=Depends(get_current_user)):
    _guard_file_access(user, fid, need_edit=True)
    store.delete_file(fid)
    return {"ok": True}


@app.post("/api/files/gc")
async def gc_files(request: Request, force: int = 0, admin=Depends(require_admin)):
    """手动清理无引用且超过宽限期（2小时）的物理文件；force=1 跳过宽限期。"""
    removed = store.gc_files(force=bool(force))
    audit(request, admin, "gc_files", "清理未引用文件 %d 个%s" % (removed, "（强制）" if force else ""))
    return {"ok": True, "removed": removed}


# ================= 统一表格 / Excel 导出（所见即所得）=================
@app.get("/api/table/{view}")
async def get_table(view: str, request: Request, user=Depends(get_current_user)):
    module = view if view in ONLINE else "home"
    need_perm(user, module, "view")
    owner, all_data = _scope(request, user)
    reqs = store.list_requirements(owner if not all_data else None, all_data)
    tasks = store.list_tasks(owner if not all_data else None, all_data)
    return XL.build_table(view if view in XL.SCHEMAS else "home", reqs, tasks)


@app.get("/api/export/excel")
async def export_excel(request: Request, page: str = "home", ids: str = "", user=Depends(get_current_user)):
    need_perm(user, page if page in ONLINE else "home", "export")
    owner, all_data = _scope(request, user)
    reqs = store.list_requirements(owner if not all_data else None, all_data)
    tasks = store.list_tasks(owner if not all_data else None, all_data)
    # 前端按筛选结果导出时传入 ids，仅保留筛选命中的记录；无 ids 则导出全部
    id_set = None
    if ids:
        id_set = set(x for x in ids.split(",") if x)
    if id_set is not None:
        view = page if page in XL.SCHEMAS else "home"
        if view == "task":
            tasks = [t for t in tasks if t.get("id") in id_set]
        else:  # home / req 表格基于需求
            reqs = [r for r in reqs if r.get("id") in id_set]
    table = XL.build_table(page if page in XL.SCHEMAS else "home", reqs, tasks)
    data = XL.to_bytes(XL.build_excel(table))
    audit(request, user, "export_excel", "导出 %s Excel（%s）" % (table["title"], "按筛选结果" if id_set is not None else "全部"))
    fn = "TaskFlow_%s_%s.xlsx" % (table["title"].replace(" · ", "_"), datetime.date.today().isoformat())
    from urllib.parse import quote
    return Response(content=data,
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": "attachment; filename*=UTF-8''" + quote(fn)})


# ================= Excel 导入为需求（保留）=================
@app.post("/api/migration/import-excel")
async def import_excel(request: Request, file: UploadFile = File(...),
                       admin=Depends(require_admin)):
    import io
    import openpyxl
    raw = await _read_upload(file)
    try:
        wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except Exception:
        raise HTTPException(status_code=400, detail="无法读取 Excel 文件")
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    try:
        reqs = MIG.rows_to_requirements(rows, None)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    n = 0
    for item in reqs:
        req = {"id": A.new_id(), "ownerId": admin["id"], "title": item["title"],
               "content": item.get("content", ""),
               "planStart": item.get("planStart", ""),
               "planEnd": item.get("planEnd", ""),
               "priority": item.get("priority", "中"), "status": item.get("status", "todo"),
               "createdAt": now_ms(), "updatedAt": now_ms(),
               "history": [{"time": now_ms(), "action": "Excel导入",
                            "detail": "从 Excel 迁移导入为需求"}]}
        store.save_requirement(req)
        n += 1
    audit(request, admin, "import_excel", "Excel 导入 %d 条需求" % n)
    return {"count": n, "ok": True}


@app.get("/api/migration/excel-template")
async def excel_template(request: Request, admin=Depends(require_admin)):
    """下载“导入为需求”的 Excel 模板（表头与导入识别一致，含示例行）。"""
    data = XL.build_import_template()
    audit(request, admin, "download_template", "下载 Excel 导入模板")
    filename = "需求导入模板.xlsx"
    from urllib.parse import quote
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename*=UTF-8''" + quote(filename)},
    )


# ================= 数据安全：服务端自动备份 / 校验 / 恢复 =================
@app.get("/api/backup/config")
async def backup_config(user=Depends(require_admin)):
    return BK.get_config(store)


@app.put("/api/backup/config")
async def set_backup_config(payload: dict, request: Request, admin=Depends(require_admin)):
    cfg = BK.set_config(store, payload)
    audit(request, admin, "edit_backup_config", "调整备份策略")
    return {"ok": True, "config": cfg}


@app.get("/api/backup/list")
async def backup_list(user=Depends(require_admin)):
    return {"items": BK.list_snapshots(BACKUP_DIR, store), "config": BK.get_config(store)}


@app.post("/api/backup/trigger")
async def backup_trigger(request: Request, admin=Depends(require_admin)):
    rec = BK.create_snapshot(store, BACKUP_DIR, label="manual")
    BK.cleanup_old(BACKUP_DIR, BK.get_config(store).get("keepDays", 7))
    audit(request, admin, "manual_backup", "手动备份 %s" % rec["name"])
    return {"ok": True, "record": rec}


@app.post("/api/backup/verify")
async def backup_verify(payload: dict, admin=Depends(require_admin)):
    name = payload.get("name", "")
    path = os.path.join(BACKUP_DIR, os.path.basename(name))
    return BK.verify_snapshot(path, store.upload_dir, dry=True)


@app.post("/api/backup/restore")
async def backup_restore(payload: dict, request: Request, admin=Depends(require_admin)):
    name = payload.get("name", "")
    mode = payload.get("mode", "replace")
    if not name:
        raise HTTPException(status_code=400, detail="请指定备份文件")
    # 修复：replace 模式会恢复 users（含旧会话），先把当前管理员会话记下来，
    # 恢复后写回，避免恢复完立刻被强制下线、无法继续使用系统。
    keep_uid = admin.get("id", "")
    keep_sessions = (store.get_user(keep_uid) or {}).get("sessions") or []
    try:
        cnt = BK.restore_snapshot(store, BACKUP_DIR, name, mode)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    cur = store.get_user(keep_uid)
    if cur:
        store.update_user(keep_uid, {"sessions": keep_sessions, "status": "active"})
    audit(request, admin, "restore_backup", "从 %s 恢复（%s）" % (name, mode))
    return {"ok": True, "count": cnt}


@app.get("/api/backup/download/{name}")
async def backup_download(name: str, admin=Depends(require_admin)):
    path = os.path.join(BACKUP_DIR, os.path.basename(name))
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="备份文件不存在")
    return FileResponse(path, media_type="application/octet-stream", filename=name)


@app.delete("/api/backup/{name}")
async def backup_delete(name: str, request: Request, admin=Depends(require_admin)):
    BK.delete_snapshot(BACKUP_DIR, name)
    audit(request, admin, "delete_backup", "删除备份 %s" % name)
    return {"ok": True}


# ---------- 文件 GC 守护线程（启动扫一次，之后每 6 小时） ----------
_gc_thread_started = False


def start_gc_daemon():
    global _gc_thread_started
    if _gc_thread_started:
        return
    _gc_thread_started = True

    def loop():
        while True:
            try:
                removed = store.gc_files()
                if removed:
                    logging.info("[gc] 清理未引用文件 %d 个" % removed)
                # 清理过期 AI 调用记录与缓存，防止 ai_usage / ai_cache 表无限膨胀
                ai_removed = store.cleanup_ai_data(usage_days=30, cache_days=7)
                if ai_removed and (ai_removed.get("usage") or ai_removed.get("cache")):
                    logging.info("[gc] 清理过期 AI 数据：usage=%d cache=%d" % (
                        ai_removed.get("usage", 0), ai_removed.get("cache", 0)))
            except Exception as e:
                logging.error("[gc] 清理异常：%s" % e)
            time.sleep(6 * 3600)

    t = threading.Thread(target=loop, daemon=True)
    t.start()


# ---------- 自动备份守护线程 ----------
_backup_thread_started = False


def start_backup_daemon():
    global _backup_thread_started
    if _backup_thread_started:
        return
    _backup_thread_started = True

    def loop():
        while True:
            try:
                BK.auto_backup_tick(store, BACKUP_DIR)
            except Exception as e:
                logging.error("[backup] 自动备份异常：%s" % e)
            time.sleep(60)

    t = threading.Thread(target=loop, daemon=True)
    t.start()


# ---------- 自动检查更新守护线程 ----------
_update_thread_started = False


def start_update_daemon():
    """启动后自动检查一次，此后每 24 小时检查；失败静默，仅记录日志。"""
    global _update_thread_started
    if _update_thread_started:
        return
    _update_thread_started = True

    def loop():
        time.sleep(20)   # 稍等，避免与启动初始化、备份抢占资源
        while True:
            try:
                if _update_cfg()["autoCheck"]:
                    last = _update_state().get("lastCheck", 0) or 0
                    if now_ms() - last >= UPDATE_CHECK_INTERVAL_MS:
                        st = _do_check_update()
                        if st.get("hasUpdate"):
                            logging.info("[update] 发现新版本 %s（当前 %s）" % (
                                st.get("latest"), st.get("current")))
            except Exception as e:
                logging.warning("[update] 自动检查更新异常：%s" % e)
            time.sleep(3600)

    threading.Thread(target=loop, daemon=True).start()


# AI 板块路由（/api/ai/*）
app.include_router(AI.router)


# 首页与静态资源：自动兼容 web/ static/ 根目录三种布局
@app.get("/static/{fname:path}")
async def static_file(fname: str):
    # 防目录穿越
    if ".." in fname or fname.startswith("/"):
        return JSONResponse({"detail": "资源不存在"}, status_code=404)
    p = _find_static(fname)
    if p:
        media = {".css": "text/css", ".js": "application/javascript",
                 ".ico": "image/x-icon", ".png": "image/png",
                 ".svg": "image/svg+xml"}.get(
                     os.path.splitext(p)[1], "application/octet-stream")
        # 关键：静态资源禁用强缓存，确保用户替换文件后刷新即生效
        return FileResponse(p, media_type=media,
                            headers={"Cache-Control": "no-cache, no-store, must-revalidate",
                                     "Pragma": "no-cache", "Expires": "0"})
    return JSONResponse({"detail": "资源不存在: %s" % fname}, status_code=404)


def _asset_ver(fname):
    """按文件内容计算短哈希作为版本号；文件缺失时回退到 mtime，确保替换文件后 URL 变化"""
    p = _find_static(fname)
    if not p:
        return "0"
    try:
        with open(p, "rb") as f:
            return hashlib.md5(f.read()).hexdigest()[:10]
    except OSError:
        return str(int(os.path.getmtime(p)))


@app.get("/")
async def index():
    p = os.path.join(WEB_DIR, "index.html")
    if os.path.exists(p):
        # 动态注入版本号：用户替换 static/app.js、static/style.css 后哈希变化，浏览器必然重新下载
        # 兼容 /static/xxx 与 ./static/xxx 两种引用写法
        with open(p, "r", encoding="utf-8") as f:
            html = f.read()
        html = re.sub(r"(?:\./|/)static/(style\.css|app\.js)",
                      lambda m: "/static/%s?v=%s" % (m.group(1), _asset_ver(m.group(1))),
                      html)
        # HTML 永不缓存，保证总能拿到最新的资源版本号
        return Response(content=html, media_type="text/html",
                        headers={"Cache-Control": "no-store, must-revalidate",
                                 "Pragma": "no-cache", "Expires": "0"})
    return JSONResponse({"detail": "未找到 index.html，请确认前端文件已放入 web 目录"}, status_code=404)


@app.get("/favicon.ico")
async def favicon():
    # 避免浏览器请求图标产生 404 日志
    p = _find_static("favicon.ico")
    if p:
        return FileResponse(p, media_type="image/x-icon")
    return Response(status_code=204)


# ---------- 配置 / 证书 ----------
# 默认配置文件模板（TOML）。老用户仍可继续使用扁平 key=value 的 conf.ini（config.load_config 自动兼容）。
DEFAULT_CONF_CONTENT = """# TaskFlow 配置文件（TOML 格式）
# 启动命令：./taskflow -c conf/conf.toml

[server]
# 服务端口
port = 8080
# 是否启用 HTTPS（无证书时会自动降级为 HTTP）
https = true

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
"""
# 兼容旧扁平格式 conf.ini 的默认模板（当 -c 指向 .ini 后缀时生成）
LEGACY_CONF_CONTENT = """# conf.ini（旧扁平格式，建议迁移到 conf/conf.toml）
port = 8080
https = true
cert_dir = data/certs
cert_name =
upload_dir = data/uploads
db_path = data/data.db
backup_dir = data/backups
log_dir = data/log
log_max_bytes = 5MB
log_max_files = 6
"""


def setup_logging(log_dir, max_bytes, max_files):
    """初始化日志：写入 data/log/taskflow.log，按大小轮转，同时保留控制台输出。
    接管 root logger 与 uvicorn 日志，让访问日志、启动信息与异常统一落盘。
    """
    os.makedirs(log_dir, exist_ok=True)
    log_path = os.path.join(log_dir, "taskflow.log")
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s",
                            datefmt="%Y-%m-%d %H:%M:%S")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    # 幂等：避免重复初始化时叠加 handler（如测试多次调用 main）
    for h in list(root.handlers):
        root.removeHandler(h)
        h.close()
    # RotatingFileHandler 的 backupCount 表示「轮转备份数」，含当前文件总数 = backupCount + 1
    fh = RotatingFileHandler(log_path, maxBytes=max_bytes,
                             backupCount=max(0, max_files - 1), encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(fh)
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    root.addHandler(sh)
    # uvicorn 自带 logger 默认只往 stdout 写且 propagate=False，统一归口到 root
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        lg = logging.getLogger(name)
        lg.handlers = []
        lg.propagate = True
    return log_path


def ensure_conf_file(path):
    if os.path.isfile(path):
        print("[conf] 使用已有配置文件: %s" % path)
        return
    if os.path.isdir(path):
        print("[conf] 错误：%s 是目录而不是文件" % path, file=sys.stderr)
        sys.exit(1)
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    content = LEGACY_CONF_CONTENT if path.lower().endswith(".ini") else DEFAULT_CONF_CONTENT
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    print("[conf] 已创建默认配置: %s" % path)


def load_cert(cert_dir, cert_name):
    if not os.path.isdir(cert_dir):
        return None, None
    candidates = []
    if cert_name:
        candidates.append(cert_name)
    dir_base = os.path.basename(os.path.normpath(cert_dir))
    if dir_base and dir_base not in (".", "..") and dir_base not in candidates:
        candidates.append(dir_base)
    for name in candidates:
        cf = os.path.join(cert_dir, name + ".crt")
        kf = os.path.join(cert_dir, name + ".key")
        if os.path.isfile(cf) and os.path.isfile(kf):
            logging.info("[cert] 使用证书: %s" % cf)
            return cf, kf
    try:
        entries = sorted(os.listdir(cert_dir))
    except OSError:
        entries = []
    for f in entries:
        if f.endswith(".crt"):
            nm = f[:-4]
            kf = os.path.join(cert_dir, nm + ".key")
            if os.path.isfile(kf):
                return os.path.join(cert_dir, f), kf
    return None, None


def main():
    global store, HTTPS_FLAG, BACKUP_DIR, ACTIVE_CONF_PATH
    parser = argparse.ArgumentParser(description="TaskFlow 任务流")
    parser.add_argument("-c", "-conf", "--conf", default="conf/conf.toml")
    parser.add_argument("-port", "--port", type=int, default=0)
    parser.add_argument("-db", "--db", default="")
    parser.add_argument("-uploads", "--uploads", default="")
    parser.add_argument("-backups", "--backups", default="")
    parser.add_argument("-certs", "--certs", default="")
    parser.add_argument("-https", "--https", default=None, choices=["true", "false"])
    args = parser.parse_args()

    def _abs(p):
        """把相对路径统一锚定到程序根目录：源码运行为项目根，打包运行为二进制所在目录。
        避免不同启动方式（如 PyCharm 默认工作目录为 app/）导致 data/ 漂移到 app/ 下。"""
        if p and not os.path.isabs(p):
            return os.path.join(APP_ROOT, p)
        return p

    conf_path = _abs(args.conf)
    ACTIVE_CONF_PATH = conf_path
    ensure_conf_file(conf_path)
    cfg = load_config(conf_path)
    if args.port > 0:
        cfg.port = args.port
    if args.db:
        cfg.db_path = _abs(args.db)
    if args.uploads:
        cfg.upload_dir = _abs(args.uploads)
    if args.backups:
        cfg.backup_dir = _abs(args.backups)
    if args.certs:
        cfg.cert_dir = _abs(args.certs)
    # 配置里的相对路径统一锚定到 APP_ROOT
    cfg.db_path = _abs(cfg.db_path)
    cfg.upload_dir = _abs(cfg.upload_dir)
    cfg.backup_dir = _abs(cfg.backup_dir)
    cfg.cert_dir = _abs(cfg.cert_dir)
    cfg.log_dir = _abs(cfg.log_dir)
    if args.https is not None:
        cfg.https = args.https == "true"
    log_path = setup_logging(cfg.log_dir, cfg.log_max_bytes, cfg.log_max_files)
    logging.info("[log] 日志目录: %s（单文件 %d 字节，最多 %d 个文件）",
                 log_path, cfg.log_max_bytes, cfg.log_max_files)
    HTTPS_FLAG = cfg.https
    BACKUP_DIR = cfg.backup_dir
    BK.ensure_dir(BACKUP_DIR)
    store = Store(cfg.db_path, cfg.upload_dir)
    store.ensure_default_settings()
    # 注入 AI 模块依赖（避免 import main 造成 __main__/main 双实例问题）
    AI.init(store, A, need_perm, perms_for, get_current_user, _scope, _require_owner, audit)
    start_backup_daemon()
    start_gc_daemon()
    start_update_daemon()

    ssl_certfile = ssl_keyfile = None
    if cfg.https:
        ssl_certfile, ssl_keyfile = load_cert(cfg.cert_dir, cfg.cert_name)
        if not ssl_certfile:
            logging.warning("[startup] HTTPS 已启用但未找到证书，临时降级为 HTTP。"
                            "如需 HTTPS 请在 data/certs 放置 {名称}.crt/.key")
            HTTPS_FLAG = False

    scheme = "https" if (cfg.https and ssl_certfile) else "http"
    logging.info("[startup] 服务启动: %s://0.0.0.0:%d" % (scheme, cfg.port))
    # log_config=None：禁用 uvicorn 默认日志配置，访问/错误日志全部走已初始化的 root logger（落盘轮转）
    uvicorn.run(app, host="0.0.0.0", port=cfg.port,
                ssl_certfile=ssl_certfile, ssl_keyfile=ssl_keyfile,
                log_level="info", log_config=None)


if __name__ == "__main__":
    main()
