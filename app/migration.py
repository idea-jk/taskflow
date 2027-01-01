# ---------- Excel 导入解析 ----------
# 本模块仅保留「Excel 导入为需求」的表头映射与行解析；
# 旧版 JSON 数据迁移已随新项目上线移除。

REQ_HEADER_MAP = {
    "标题": "title", "需求": "title", "title": "title",
    "内容": "content", "描述": "content", "content": "content",
    "优先级": "priority", "priority": "priority",
    "状态": "status", "status": "status",
    "计划开始": "planStart", "预计开始": "planStart", "planStart": "planStart",
    "计划结束": "planEnd", "预计结束": "planEnd", "planEnd": "planEnd",
}

REQ_STATUS_MAP = {"待办": "todo", "进行中": "doing", "已完成": "done", "已取消": "cancelled",
                  "todo": "todo", "doing": "doing", "done": "done", "cancelled": "cancelled"}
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
        item["status"] = REQ_STATUS_MAP.get(st, "todo")
        pr = item.get("priority", "")
        item["priority"] = pr if pr in REQ_PRIORITY_SET else "中"
        item["planStart"] = str(item.get("planStart", ""))[:10]
        item["planEnd"] = str(item.get("planEnd", ""))[:10]
        out.append(item)
    return out
