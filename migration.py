import base64
import datetime
import secrets

# ---------- 旧 JSON 兼容 ----------
# 结构：{version, exportedAt, requirements, tasks, files:{id:{id,name,size,type,data(base64)}}}
MAGIC_JSON_VERSION = 3


def collect_payload(store):
    """把当前业务数据打包成可迁移的 JSON 结构（供兼容导出/迁移预览使用）。"""
    reqs = store.list_requirements(all_data=True)
    tasks = store.list_tasks(all_data=True)
    fmap = {}
    for f in store.list_all_files():
        blob = store.read_file_blob(f["id"])
        if blob is None:
            continue
        fmap[f["id"]] = {
            "id": f["id"], "name": f.get("name", f["id"]),
            "size": f.get("size", 0), "type": f.get("type", ""),
            "data": base64.b64encode(blob).decode(),
        }
    return {
        "version": 3,
        "exportedAt": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "requirements": reqs,
        "tasks": tasks,
        "files": fmap,
    }


def normalize_payload(payload):
    """校验并归一化外部 JSON，缺失字段补默认值。"""
    if not isinstance(payload, dict):
        raise ValueError("JSON 根节点需为对象")
    reqs = payload.get("requirements", [])
    tasks = payload.get("tasks", [])
    if not isinstance(reqs, list) or not isinstance(tasks, list):
        raise ValueError("requirements / tasks 需为数组")
    for r in reqs:
        r.setdefault("priority", "中")
        r.setdefault("status", "待办")
        r.setdefault("history", [])
    for t in tasks:
        t.setdefault("status", "todo")
        t.setdefault("progress", 0)
        t.setdefault("attachments", [])
        t.setdefault("history", [])
    return payload


def apply_payload(store, payload, owner_id="", overwrite=False):
    """把迁移数据写入 store，返回计数。

    修复：合并模式下若同 id 已存在，改分配新 id，避免重复导入整条覆盖现有数据；
    需求/任务本体写入时保留 payload 的 attachments（历史 JSON 快照），
    save_requirement/save_task 仍会以关联表为权威，不会因缺字段清空现有附件关联。
    """
    payload = normalize_payload(payload)
    n_req = n_task = n_file = 0
    # 收集现有 id，用于合并模式避让
    if not overwrite:
        exist_req = {x["id"] for x in store.list_requirements(all_data=True)}
        exist_task = {x["id"] for x in store.list_tasks(all_data=True)}
    else:
        exist_req = exist_task = set()

    def _fresh(old, used):
        if old and old not in used:
            used.add(old)
            return old
        nid = secrets.token_hex(8)
        while nid in used:
            nid = secrets.token_hex(8)
        used.add(nid)
        return nid

    # B1：合并模式重映射关联 ID —— 需求/任务分配新 ID 后，
    # 任务的 requirementId 与 parentId 必须同步指向本次新建的对象，否则仍关联到原有数据。
    req_id_map = {}
    for r in payload.get("requirements", []):
        old_id = r.get("id")
        r["id"] = _fresh(old_id, exist_req)
        if old_id:
            req_id_map[old_id] = r["id"]
        r["ownerId"] = r.get("ownerId", "") or owner_id
        store.save_requirement(r)
        n_req += 1
    # 先预分配全部任务新 ID，保证父任务排在子任务之后时 parentId 也能正确重映射
    task_id_map = {}
    for t in payload.get("tasks", []):
        old_id = t.get("id")
        t["id"] = _fresh(old_id, exist_task)
        if old_id:
            task_id_map[old_id] = t["id"]
    for t in payload.get("tasks", []):
        if t.get("requirementId"):
            t["requirementId"] = req_id_map.get(t["requirementId"], t["requirementId"])
        if t.get("parentId"):
            t["parentId"] = task_id_map.get(t["parentId"], t["parentId"])
        t["ownerId"] = t.get("ownerId", "") or owner_id
        store.save_task(t)
        n_task += 1
    fmap = payload.get("files", {})
    items = fmap.values() if isinstance(fmap, dict) else fmap
    for f in items:
        try:
            blob = base64.b64decode(f.get("data", ""))
        except Exception:
            continue
        fid = f.get("id") or secrets.token_hex(6)
        store.save_file(fid, f.get("name", fid), f.get("size", len(blob)),
                        f.get("type", ""), blob, owner_id)
        n_file += 1
    return {"requirements": n_req, "tasks": n_task, "files": n_file}


def describe_payload(payload):
    payload = payload or {}
    files = payload.get("files", {})
    n_files = len(files) if isinstance(files, dict) else len(files or [])
    return {"requirements": len(payload.get("requirements", [])),
            "tasks": len(payload.get("tasks", [])),
            "files": n_files}


# ---------- Excel 导入解析 ----------
REQ_HEADER_MAP = {
    "标题": "title", "需求": "title", "title": "title",
    "内容": "content", "描述": "content", "content": "content",
    "优先级": "priority", "priority": "priority",
    "状态": "status", "status": "status",
    "计划开始": "planStart", "预计开始": "planStart", "planStart": "planStart",
    "计划结束": "planEnd", "预计结束": "planEnd", "planEnd": "planEnd",
}

REQ_STATUS_SET = ("待办", "进行中", "已完成", "已取消")
REQ_PRIORITY_SET = ("高", "中", "低")


def rows_to_requirements(rows, header):
    """rows: list[list]（含首行表头）；返回标准化需求 dict 列表。"""
    if not rows:
        return []
    head = [("" if h is None else str(h).strip()) for h in rows[0]]
    col_field = {}
    for i, h in enumerate(head):
        if h in REQ_HEADER_MAP:
            col_field[i] = REQ_HEADER_MAP[h]
    if "title" not in col_field.values():
        raise ValueError("未识别到“标题”列，请检查表头")
    out = []
    for row in rows[1:]:
        item = {}
        for i, field in col_field.items():
            v = row[i] if i < len(row) else None
            item[field] = "" if v is None else str(v).strip()
        if not item.get("title"):
            continue
        st = item.get("status", "")
        item["status"] = st if st in REQ_STATUS_SET else "待办"
        pr = item.get("priority", "")
        item["priority"] = pr if pr in REQ_PRIORITY_SET else "中"
        item["planStart"] = str(item.get("planStart", ""))[:10]
        item["planEnd"] = str(item.get("planEnd", ""))[:10]
        out.append(item)
    return out
