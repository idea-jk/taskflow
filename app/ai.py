"""AI 板块路由：所有 /api/ai/* 接口。

安全约束（复用现有体系）：
- 每个功能先 need_perm(user, 'ai', op) 鉴权。
- 涉及业务数据的功能（查询/语义搜索）按 _scope() 归属隔离，普通成员看不到他人数据。
- API Key 只存后端，配置接口对普通成员脱敏/拒绝。
- 每次调用写 ai_usage，复用 audit 记录配置变更。
- 同输入缓存命中不消耗配额，避免重复烧 token。
"""
import datetime
import json
import re
import time

from fastapi import APIRouter, Depends, HTTPException, Request

import ai_gateway as GW
import kb as KB
from store import DEFAULT_AI_CONFIG

router = APIRouter(prefix="/api/ai", tags=["ai"])

# ---------- 依赖注入 ----------
# 不用 import main：uvicorn 以 __main__ 运行时，import main 会创建第二个模块实例，
# 其 store 全局为 None。改由 main 在初始化后显式注入所需对象。
from types import SimpleNamespace
_ctx = SimpleNamespace()


def init(store, A, need_perm, perms_for, get_current_user, scope, require_owner, audit):
    global _ctx
    _ctx = SimpleNamespace(store=store, A=A, need_perm=need_perm, perms_for=perms_for,
                           get_current_user=get_current_user, scope=scope,
                           require_owner=require_owner, audit=audit)


def _m():
    return _ctx


def _cfg():
    c = _ctx.store.get_setting("aiConfig", {}) or {}
    # 用默认值补齐缺失键（老配置升级）
    merged = dict(DEFAULT_AI_CONFIG)
    merged.update(c)
    return merged


def _require_ai(user, op="view"):
    _m().need_perm(user, "ai", op)


def _require_admin(user):
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="需要管理员权限")


def _day_start_ms():
    now = datetime.datetime.now()
    d = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return int(d.timestamp() * 1000)


def _check_quota(cfg, user):
    """返回错误串表示超限，否则 None。"""
    if not cfg.get("enabled"):
        return "AI 功能未启用，请联系管理员在「设置 → AI 设置」中开启"
    since = _day_start_ms()
    m = _m()
    gq = int(cfg.get("dailyQuota", 0) or 0)
    if gq > 0 and m.store.ai_usage_count(since) >= gq:
        return "今日全局调用额度已用完（%d 次）" % gq
    uq = int(cfg.get("userQuota", 0) or 0)
    if uq > 0 and m.store.ai_usage_count(since, user.get("id", "")) >= uq:
        return "今日个人调用额度已用完（%d 次）" % uq
    return None


def _record_usage(user, feature, result):
    m = _m()
    m.store.add_ai_usage({
        "id": m.A.new_id(), "userId": user.get("id", ""), "username": user.get("username", ""),
        "feature": feature, "provider": result.provider, "model": result.model,
        "inTok": result.inTok, "outTok": result.outTok,
        "ok": result.ok, "err": result.err,
    })


def _call_llm(user, feature, system_prompt, user_prompt, use_cache=True, temperature=None, max_tokens=None):
    """通用调用：配额 -> 缓存 -> 网关 -> 记录 -> 返回。"""
    cfg = _cfg()
    err = _check_quota(cfg, user)
    if err:
        raise HTTPException(status_code=429, detail=err)
    # 缓存键加入当前模型标识：换模型/换 provider 后不会命中旧模型的输出
    model_tag = "%s|%s|%s|%s" % (
        cfg.get("provider", ""), cfg.get("cloudProvider", ""),
        cfg.get("chatModel", "") if cfg.get("provider", "cloud") != "ollama" else cfg.get("ollamaChatModel", ""),
        cfg.get("temperature", ""))
    h = GW.input_hash(feature, model_tag + "\n" + system_prompt + "\n" + user_prompt)
    if use_cache and cfg.get("cacheEnabled", True):
        cached = _m().store.get_ai_cache(h)
        if cached:
            try:
                return json.loads(cached)
            except Exception:
                pass
    r = GW.chat(cfg, [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ], temperature=temperature, max_tokens=max_tokens)
    _record_usage(user, feature, r)
    if not r.ok:
        raise HTTPException(status_code=502, detail="AI 调用失败：" + r.err)
    result = {"text": r.text, "model": r.model, "provider": r.provider,
              "inTok": r.inTok, "outTok": r.outTok, "cached": False}
    if use_cache and cfg.get("cacheEnabled", True):
        _m().store.set_ai_cache(h, feature, json.dumps(result, ensure_ascii=False))
    return result


# ================= 配置 / 状态 =================
def _cur(request: Request):
    """显式解析当前用户（避免在路由装饰器里延迟引用 main 造成循环导入）。"""
    return _m().get_current_user(request)


@router.get("/config")
async def get_ai_config(request: Request):
    user = _cur(request)
    _require_admin(user)
    cfg = _cfg()
    # API Key 脱敏：仅告知是否已设置
    safe = dict(cfg)
    safe["apiKeySet"] = bool(cfg.get("apiKey"))
    safe["apiKey"] = ""
    return safe


@router.put("/config")
async def put_ai_config(payload: dict, request: Request):
    user = _cur(request)
    _require_admin(user)
    m = _m()
    old_cfg = _cfg()  # 保存前快照，用于判断是否需要清缓存
    cur = dict(old_cfg)
    old_key = cur.get("apiKey", "")  # 修复：先留存旧密钥，避免被脱敏空串覆盖后无法恢复
    # 白名单字段，避免写入任意键
    allowed = ("enabled", "provider", "cloudProvider", "apiKey", "apiBase", "chatModel",
               "embedProvider", "embedModel", "ollamaBase", "ollamaChatModel", "ollamaEmbedModel",
               "temperature", "maxTokens", "timeout", "dailyQuota", "userQuota", "cacheEnabled")
    for k in allowed:
        if k in payload:
            cur[k] = payload[k]
    # apiKey 传空串表示"不修改"（前端脱敏回传）：用覆盖前保存的旧值还原
    if not payload.get("apiKey"):
        cur["apiKey"] = old_key
    # 数值字段规整
    for k in ("temperature", "maxTokens", "timeout", "dailyQuota", "userQuota"):
        try:
            cur[k] = float(cur[k]) if k == "temperature" else int(cur[k])
        except Exception:
            cur[k] = DEFAULT_AI_CONFIG[k]
    m.store.set_setting("aiConfig", cur)
    # 输出相关配置变化时清空缓存，避免旧模型/旧参数的缓存结果被继续复用
    out_keys = ("provider", "cloudProvider", "chatModel", "embedProvider", "embedModel",
                "ollamaChatModel", "ollamaEmbedModel", "ollamaBase", "apiBase", "temperature", "maxTokens")
    if any(cur.get(k) != old_cfg.get(k) for k in out_keys):
        m.store.clear_ai_cache()
    m.audit(request, user, "edit_ai_config", "调整 AI 设置（provider=%s）" % cur.get("provider"))
    safe = dict(cur)
    safe["apiKeySet"] = bool(cur.get("apiKey"))
    safe["apiKey"] = ""
    return safe


@router.post("/config/test")
async def test_ai_config(request: Request):
    user = _cur(request)
    _require_admin(user)
    return GW.check_config(_cfg())


@router.get("/status")
async def ai_status(request: Request):
    """前端判断 AI 入口是否可用（所有登录用户可读，不含敏感信息）。"""
    user = _cur(request)
    cfg = _cfg()
    return {
        "enabled": bool(cfg.get("enabled")),
        "provider": cfg.get("provider"),
        "canUse": bool(cfg.get("enabled")) and _m().perms_for(user).get("ai", {}).get("view", False),
    }


@router.get("/usage")
async def ai_usage(request: Request, limit: int = 100):
    user = _cur(request)
    _require_ai(user, "usage")
    m = _m()
    # B5：钳制 limit 边界，防止负数或超大值拖垮查询
    limit = max(1, min(int(limit), 500))
    # 管理员看全部，普通成员看自己（若被授予 usage 权限）
    rows = m.store.list_ai_usage(limit, None if user.get("role") == "admin" else user.get("id"))
    return {"items": rows, "today": m.store.ai_usage_count(_day_start_ms()),
            "todayUser": m.store.ai_usage_count(_day_start_ms(), user.get("id"))}


@router.get("/quota")
async def ai_quota(request: Request):
    user = _cur(request)
    _require_ai(user, "view")
    cfg = _cfg()
    m = _m()
    since = _day_start_ms()
    return {
        "dailyLimit": cfg.get("dailyQuota", 0), "userLimit": cfg.get("userQuota", 0),
        "todayUsed": m.store.ai_usage_count(since),
        "todayUserUsed": m.store.ai_usage_count(since, user.get("id")),
    }


# ================= 文本助手 =================
SYS_POLISH = "你是资深产品经理。请润色需求描述，使其清晰、专业、可执行。输出三部分：1) 优化后的标题（一行）2) 结构化需求描述（背景/目标/范围/约束）3) 5-8 条验收标准。用中文，简洁，不要寒暄。"
SYS_DECOMPOSE = "你是资深项目经理。请把需求拆成可执行的任务列表。严格输出 JSON 数组，每个元素含 title(任务名)、content(具体做什么)、estHours(预计工时,数字,0.5的倍数)。不要输出任何 JSON 以外的内容，不要代码块标记。用中文。"
SYS_ACCEPT = "你是 QA 负责人。请根据需求内容输出一组验收标准清单，每条以『- [ ]』开头，覆盖功能、边界、异常场景。用中文，简洁具体。"


@router.post("/polish")
async def ai_polish(payload: dict, request: Request):
    user = _cur(request)
    _require_ai(user, "view")
    title = str(payload.get("title", ""))[:500]
    content = str(payload.get("content", ""))[:4000]
    if not title and not content:
        raise HTTPException(status_code=400, detail="请提供需求标题或内容")
    return _call_llm(user, "polish", SYS_POLISH,
                     "需求标题：%s\n需求内容：%s" % (title, content))


@router.post("/decompose")
async def ai_decompose(payload: dict, request: Request):
    user = _cur(request)
    _require_ai(user, "view")
    title = str(payload.get("title", ""))[:500]
    content = str(payload.get("content", ""))[:4000]
    if not title and not content:
        raise HTTPException(status_code=400, detail="请提供需求标题或内容")
    res = _call_llm(user, "decompose", SYS_DECOMPOSE,
                    "需求标题：%s\n需求内容：%s" % (title, content), max_tokens=2000)
    res["tasks"] = _extract_json_array(res.get("text", ""))
    return res


@router.post("/acceptance")
async def ai_acceptance(payload: dict, request: Request):
    user = _cur(request)
    _require_ai(user, "view")
    title = str(payload.get("title", ""))[:500]
    content = str(payload.get("content", ""))[:4000]
    if not title and not content:
        raise HTTPException(status_code=400, detail="请提供需求标题或内容")
    return _call_llm(user, "acceptance", SYS_ACCEPT,
                     "需求标题：%s\n需求内容：%s" % (title, content))


SYS_CHAT = "你是 TaskFlow 项目管理助手，精通敏捷开发与禅道式项目流程。回答简洁、专业、可操作，用中文。若用户未提供足够上下文，先给出通用建议并提示可补充信息。"


@router.post("/chat")
async def ai_chat(payload: dict, request: Request):
    user = _cur(request)
    _require_ai(user, "view")
    message = str(payload.get("message", ""))[:4000]
    if not message:
        raise HTTPException(status_code=400, detail="请输入内容")
    context = str(payload.get("context", ""))[:2000]
    prompt = (("参考上下文：\n%s\n\n" % context) if context else "") + message
    # 对话不缓存（上下文多样），记录用量
    cfg = _cfg()
    err = _check_quota(cfg, user)
    if err:
        raise HTTPException(status_code=429, detail=err)
    r = GW.chat(cfg, [{"role": "system", "content": SYS_CHAT},
                      {"role": "user", "content": prompt}])
    _record_usage(user, "chat", r)
    if not r.ok:
        raise HTTPException(status_code=502, detail="AI 调用失败：" + r.err)
    return {"text": r.text, "model": r.model, "provider": r.provider}


# ================= 智能查询 =================
STATUS_MAP_REQ = {"todo": "待办", "doing": "进行中", "done": "已完成", "cancelled": "已取消",
                  "待办": "待办", "进行中": "进行中", "已完成": "已完成", "已取消": "已取消",
                  "cancel": "已取消"}
STATUS_MAP_TASK = {"待开始": "todo", "进行中": "doing", "已完成": "done",
                   "todo": "todo", "doing": "doing", "done": "done"}


def _extract_json_array(text):
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text).strip()
    s, e = text.find("["), text.rfind("]")
    if s < 0 or e <= s:
        s, e = text.find("{"), text.rfind("}")
        if s < 0 or e <= s:
            return []
        text = text[s:e + 1]
        try:
            obj = json.loads(text)
            return obj if isinstance(obj, list) else [obj]
        except Exception:
            return []
    try:
        arr = json.loads(text[s:e + 1])
        return arr if isinstance(arr, list) else []
    except Exception:
        return []


def _extract_json_obj(text):
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text).strip()
    s, e = text.find("{"), text.rfind("}")
    if s < 0 or e <= s:
        return {}
    try:
        obj = json.loads(text[s:e + 1])
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


SYS_QUERY = ("你是查询助手。把用户的自然语言问题转换成结构化筛选条件。严格输出 JSON 对象，"
             "字段：module('req'|'task')、filters 对象（可含 title、status、priority、dateFrom、dateTo，"
             "不需要的字段留空字符串）。status 用中文（需求：待办/进行中/已完成/已取消；任务：待开始/进行中/已完成）。"
             "不要输出 JSON 以外内容，不要代码块。只输出条件，不生成任何代码或 SQL。")


def _apply_filters(objs, filters, module):
    out = []
    title = str(filters.get("title") or "").strip().lower()
    status = str(filters.get("status") or "").strip()
    priority = str(filters.get("priority") or "").strip()
    df = str(filters.get("dateFrom") or "").strip()
    dt = str(filters.get("dateTo") or "").strip()
    smap = STATUS_MAP_REQ if module == "req" else STATUS_MAP_TASK
    want_status = smap.get(status, "")
    for o in objs:
        if title and title not in (str(o.get("title", "")) + " " + str(o.get("content", ""))).lower():
            continue
        if want_status and str(o.get("status", "")) != want_status:
            continue
        if priority and str(o.get("priority", "")) != priority:
            continue
        pend = str(o.get("planEnd") or "")
        if df and pend and pend < df:
            continue
        if dt and pend and pend > dt:
            continue
        out.append(o)
    return out


@router.post("/query")
async def ai_query(payload: dict, request: Request):
    user = _cur(request)
    _require_ai(user, "view")
    question = str(payload.get("question", ""))[:1000]
    if not question:
        raise HTTPException(status_code=400, detail="请输入问题")
    res = _call_llm(user, "query", SYS_QUERY, question, max_tokens=400)
    cond = _extract_json_obj(res.get("text", ""))
    module = cond.get("module") if cond.get("module") in ("req", "task") else "req"
    filters = cond.get("filters") if isinstance(cond.get("filters"), dict) else {}
    m = _m()
    owner, all_data = m.scope(request, user)
    objs = (m.store.list_requirements(None if all_data else owner, all_data)
            if module == "req" else m.store.list_tasks(None if all_data else owner, all_data))
    matched = _apply_filters(objs, filters, module)
    return {
        "module": module, "filters": filters,
        "items": [{"id": o.get("id"), "title": o.get("title"), "status": o.get("status")}
                  for o in matched[:100]],
        "count": len(matched), "answer": res.get("text"), "model": res.get("model"),
    }


@router.post("/search")
async def ai_search(payload: dict, request: Request):
    user = _cur(request)
    _require_ai(user, "view")
    query = str(payload.get("query", ""))[:1000]
    if not query:
        raise HTTPException(status_code=400, detail="请输入搜索内容")
    cfg = _cfg()
    err = _check_quota(cfg, user)
    if err:
        raise HTTPException(status_code=429, detail=err)
    m = _m()
    owner, all_data = m.scope(request, user)
    if all_data:
        allowed = None  # 管理员看全部
    else:
        # 修复越权：必须按当前用户 owner 过滤。传 None 会让 store 返回全部数据，
        # 导致普通成员可通过语义搜索命中并读取他人需求/任务切片。
        allowed = {
            "req": {r["id"] for r in m.store.list_requirements(owner, False)},
            "task": {t["id"] for t in m.store.list_tasks(owner, False)},
        }
    try:
        top_k = max(1, min(int(payload.get("topK", 8)), 50))
    except (TypeError, ValueError):
        top_k = 8
    res = KB.search(m.store, cfg, query, top_k=top_k, allowed_ids=allowed)
    # 语义检索本身也算一次调用
    m.store.add_ai_usage({"id": m.A.new_id(), "userId": user.get("id"), "username": user.get("username"),
                          "feature": "search", "provider": cfg.get("embedProvider"), "model": cfg.get("embedModel"),
                          "ok": 1 if "error" not in res else 0, "err": res.get("error", "")})
    if "error" in res:
        return res
    # 补标题
    for item in res.get("items", []):
        obj = (m.store.get_requirement(item["sourceId"]) if item["sourceType"] == "req"
               else m.store.get_task(item["sourceId"]))
        item["title"] = (obj or {}).get("title", "")
    return res


# ================= 知识库管理 =================
@router.get("/kb/status")
async def kb_status_route(request: Request):
    user = _cur(request)
    _require_ai(user, "view")
    return KB.kb_status(_m().store, _cfg())


@router.post("/kb/rebuild")
async def kb_rebuild(request: Request):
    user = _cur(request)
    _require_ai(user, "kb")
    m = _m()
    cfg = _cfg()
    if not cfg.get("enabled"):
        raise HTTPException(status_code=400, detail="请先启用并配置 AI")
    stats = KB.rebuild_index(m.store, cfg)
    m.audit(request, user, "rebuild_ai_kb", "重建 AI 知识库索引：%d 片" % stats.get("embedded", 0))
    return stats


@router.post("/kb/incremental")
async def kb_incremental(payload: dict, request: Request):
    """保存需求/任务后由前端触发的单对象增量索引（异步调用，失败不影响主流程）。"""
    user = _cur(request)
    _require_ai(user, "view")
    m = _m()
    cfg = _cfg()
    if not cfg.get("enabled") or not KB.kb_status(m.store, cfg)["embedded"]:
        return {"skipped": True}
    stype = payload.get("sourceType")
    sid = payload.get("sourceId")
    obj = (m.store.get_requirement(sid) if stype == "req"
           else m.store.get_task(sid) if stype == "task" else None)
    if not obj:
        return {"skipped": True}
    # 归属校验：普通成员只索引自己的数据
    m.require_owner(user, obj.get("ownerId", ""), "数据")
    KB.incremental_index(m.store, cfg, stype, sid, obj)
    return {"ok": True}


@router.delete("/cache")
async def clear_cache(request: Request):
    user = _cur(request)
    _require_ai(user, "kb")
    _m().store.clear_ai_cache()
    return {"ok": True}
