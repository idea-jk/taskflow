import datetime
import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

# ============================================================
# 统一表格模型（页面表格视图 与 Excel 导出 共用同一份数据与列定义）
# 保证「表格显示与页面展示样式与内容一致」
# ============================================================

BRAND = "2563EB"
HEAD_FILL = PatternFill("solid", fgColor=BRAND)
HEAD_FONT = Font(bold=True, color="FFFFFF", size=11)
THIN = Side(style="thin", color="E5E7EB")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)

FILL_GREEN = PatternFill("solid", fgColor="DCFCE7")
FILL_BLUE = PatternFill("solid", fgColor="DBEAFE")
FILL_GRAY = PatternFill("solid", fgColor="F3F4F6")
FILL_RED = PatternFill("solid", fgColor="FEE2E2")
FILL_AMBER = PatternFill("solid", fgColor="FEF3C7")

TASK_STATUS_CN = {"todo": "待开始", "doing": "进行中", "done": "已完成"}
REQ_STATUS_CN = {"todo": "待办", "doing": "进行中", "done": "已完成", "cancelled": "已取消"}

# 列定义：key 对应 row 的字段，type 决定样式（前端与 Excel 共用）
SCHEMAS = {
    "home": {
        "title": "首页 · 按需求统计",
        "columns": [
            {"key": "title", "label": "需求", "width": 28, "align": "left"},
            {"key": "priority", "label": "优先级", "width": 8, "type": "priority"},
            {"key": "status", "label": "状态", "width": 10, "type": "reqStatus"},
            {"key": "planEnd", "label": "计划结束", "width": 12},
            {"key": "taskCount", "label": "任务数", "width": 8, "type": "number"},
            {"key": "doneCount", "label": "已完成", "width": 8, "type": "number"},
            {"key": "pct", "label": "完成率", "width": 10, "type": "percent"},
            {"key": "estHours", "label": "预计工时", "width": 10, "type": "hours"},
            {"key": "actualHours", "label": "实际工时", "width": 10, "type": "hours"},
        ],
    },
    "req": {
        "title": "需求管理",
        "columns": [
            {"key": "no", "label": "序号", "width": 6, "type": "number"},
            {"key": "title", "label": "标题", "width": 32, "align": "left"},
            {"key": "priority", "label": "优先级", "width": 8, "type": "priority"},
            {"key": "status", "label": "状态", "width": 10, "type": "reqStatus"},
            {"key": "planStart", "label": "计划开始", "width": 12},
            {"key": "planEnd", "label": "计划结束", "width": 12},
            {"key": "taskCount", "label": "任务数", "width": 8, "type": "number"},
            {"key": "doneCount", "label": "已完成", "width": 8, "type": "number"},
            {"key": "pct", "label": "完成率", "width": 10, "type": "percent"},
            {"key": "createdAt", "label": "创建时间", "width": 18},
        ],
    },
    "task": {
        "title": "任务管理",
        "columns": [
            {"key": "no", "label": "编号", "width": 8},
            {"key": "title", "label": "标题", "width": 28, "align": "left"},
            {"key": "reqTitle", "label": "所属需求", "width": 24, "align": "left"},
            {"key": "reqStatus", "label": "需求状态", "width": 10, "type": "reqStatus"},
            {"key": "status", "label": "状态", "width": 10, "type": "taskStatus"},
            {"key": "overdue", "label": "是否逾期", "width": 10, "type": "yesno"},
            {"key": "planStart", "label": "计划开始", "width": 12},
            {"key": "planEnd", "label": "计划结束", "width": 12},
            {"key": "estHours", "label": "预计工时", "width": 10, "type": "hours"},
            {"key": "progress", "label": "进度", "width": 10, "type": "percent"},
            {"key": "actualHours", "label": "实际工时", "width": 10, "type": "hours"},
            {"key": "completedAt", "label": "完成时间", "width": 18},
        ],
    },
}


def today_str():
    return datetime.date.today().isoformat()


def is_overdue(t):
    return (t.get("status") != "done" and str(t.get("planEnd") or "")[:10] < today_str()
            and str(t.get("planEnd") or "") != "")


def _dt(ts):
    if not ts:
        return "—"
    try:
        return datetime.datetime.fromtimestamp(ts / 1000).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return str(ts)


def _safe_cell_value(val):
    """防御 Excel 公式注入（CSV/Formula Injection）：
    以 = + - @ 或制表/回车开头的用户可控文本前置单引号，强制按文本存储，
    避免打开导出的 xlsx 时执行 =HYPERLINK(...) 等公式。
    """
    if isinstance(val, str) and val[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + val
    return val


def _latest_sort_key(x):
    """按最后保存时间排序（新建时等于创建时间），列表与表格统一口径。"""
    return x.get("updatedAt") or x.get("createdAt") or 0


def build_table(view, reqs, tasks):
    """返回统一表格数据：{title, columns, rows}。页面视图与 Excel 共用。"""
    schema = SCHEMAS.get(view, SCHEMAS["home"])
    req_map = {r.get("id"): r for r in reqs}
    rows = []
    if view == "home":
        for r in sorted(reqs, key=lambda x: -_latest_sort_key(x)):
            sub = [t for t in tasks if t.get("requirementId") == r.get("id")]
            done = len([t for t in sub if t.get("status") == "done"])
            pct = round(done / len(sub) * 100) if sub else 0
            rows.append({
                "title": r.get("title", ""), "priority": r.get("priority", "中"),
                "status": REQ_STATUS_CN.get(r.get("status"), r.get("status") or "待办"), "planEnd": r.get("planEnd", "") or "—",
                "taskCount": len(sub), "doneCount": done, "pct": "%d%%" % pct,
                "estHours": "%.1fh" % sum(float(t.get("estHours") or 0) for t in sub),
                "actualHours": "%.1fh" % sum(float(t.get("actualHours") or 0) for t in sub),
                "_reqId": r.get("id"),
            })
    elif view == "req":
        for i, r in enumerate(sorted(reqs, key=lambda x: -_latest_sort_key(x)), 1):
            sub = [t for t in tasks if t.get("requirementId") == r.get("id")]
            done = len([t for t in sub if t.get("status") == "done"])
            pct = round(done / len(sub) * 100) if sub else 0
            rows.append({
                "no": i, "title": r.get("title", ""), "priority": r.get("priority", "中"),
                "status": REQ_STATUS_CN.get(r.get("status"), r.get("status") or "待办"), "planStart": r.get("planStart", "") or "—",
                "planEnd": r.get("planEnd", "") or "—", "taskCount": len(sub),
                "doneCount": done, "pct": "%d%%" % pct, "createdAt": _dt(r.get("createdAt")),
                "_reqId": r.get("id"),
            })
    else:  # task
        # O4：递归展开所有层级子任务（三级及以上不再丢失），按 parentId 建索引并防环
        by_parent = {}
        for t in tasks:
            pid = t.get("parentId")
            if pid:
                by_parent.setdefault(pid, []).append(t)
        for lst in by_parent.values():
            lst.sort(key=lambda x: -_latest_sort_key(x))
        all_ids = {t.get("id") for t in tasks}
        roots = sorted([t for t in tasks if not t.get("parentId") or t.get("parentId") not in all_ids],
                       key=lambda x: -_latest_sort_key(x))
        emitted = set()

        def add_row(t, no):
            emitted.add(t.get("id"))
            req = req_map.get(t.get("requirementId"))
            rows.append({
                "no": no, "title": t.get("title", ""),
                "reqTitle": req.get("title", "") if req else "—",
                "reqStatus": (REQ_STATUS_CN.get(req.get("status"), req.get("status") or "待办") if req else "—"),
                "status": TASK_STATUS_CN.get(t.get("status"), t.get("status", "")),
                "overdue": "是" if is_overdue(t) else "否",
                "planStart": t.get("planStart", "") or "—",
                "planEnd": t.get("planEnd", "") or "—",
                "estHours": "%sh" % (t.get("estHours") or 0),
                "progress": "%d%%" % (t.get("progress") or 0),
                "actualHours": "%sh" % (t.get("actualHours") or 0),
                "completedAt": _dt(t.get("completedAt")),
                "_overdue": is_overdue(t), "_status": t.get("status"),
                "_taskId": t.get("id"),
            })

        def walk(t, no, seen):
            add_row(t, no)
            for ci, c in enumerate(by_parent.get(t.get("id"), []), 1):
                if c.get("id") in seen:  # 防环
                    continue
                walk(c, "%s.%d" % (no, ci), seen | {c.get("id")})

        for mi, m in enumerate(roots, 1):
            walk(m, str(mi), {m.get("id")})
        # 兜底：处于环中、parentId 互相指向的任务也要出现在表格中，避免遗漏
        for t in sorted([x for x in tasks if x.get("id") not in emitted],
                        key=lambda x: -_latest_sort_key(x)):
            if t.get("id") in emitted:  # 可能已在上一轮递归中被输出
                continue
            walk(t, str(len(rows) + 1), {t.get("id")})
    return {"title": schema["title"], "view": view,
            "columns": schema["columns"], "rows": rows}


def _fill_for_cell(col, val, row):
    t = col.get("type")
    if t == "yesno" and val == "是":
        return FILL_RED
    if t == "priority":
        return FILL_RED if val == "高" else (FILL_AMBER if val == "中" else FILL_GRAY)
    if t == "reqStatus" or t == "taskStatus":
        if val in ("已完成", "done"):
            return FILL_GREEN
        if val in ("进行中", "doing"):
            return FILL_BLUE
        if val in ("已取消", "cancelled"):
            return FILL_AMBER
        return FILL_GRAY
    return None


def build_excel(table):
    wb = Workbook()
    ws = wb.active
    ws.title = table["title"][:31]
    cols = table["columns"]
    ncols = len(cols)

    # 标题行
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncols)
    c = ws.cell(row=1, column=1, value=_safe_cell_value(table["title"]))
    c.font = Font(bold=True, size=14, color=BRAND)
    c.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 26

    # 表头
    for j, col in enumerate(cols, 1):
        cell = ws.cell(row=2, column=j, value=_safe_cell_value(col["label"]))
        cell.fill = HEAD_FILL
        cell.font = HEAD_FONT
        cell.alignment = CENTER
        cell.border = BORDER
    ws.column_dimensions[get_column_letter(1)].width = 8

    # 数据行
    for i, row in enumerate(table["rows"], 3):
        for j, col in enumerate(cols, 1):
            val = row.get(col["key"], "")
            cell = ws.cell(row=i, column=j, value=_safe_cell_value(val))
            cell.border = BORDER
            cell.alignment = LEFT if col.get("align") == "left" else CENTER
            fill = _fill_for_cell(col, val, row)
            if fill:
                cell.fill = fill
    for j, col in enumerate(cols, 1):
        ws.column_dimensions[get_column_letter(j)].width = col.get("width", 12)
    return wb


def to_bytes(wb):
    bio = io.BytesIO()
    wb.save(bio)
    bio.seek(0)
    return bio.read()


def build_import_template():
    """生成“导入为需求”的 Excel 模板，表头与 migration.REQ_HEADER_MAP 一致，含示例行。"""
    wb = Workbook()
    ws = wb.active
    ws.title = "需求导入模板"
    # 表头：与导入识别列名一致（第一行）
    headers = ["标题", "优先级", "状态", "计划开始", "计划结束", "内容"]
    for j, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=j, value=h)
        cell.fill = HEAD_FILL
        cell.font = HEAD_FONT
        cell.alignment = CENTER
        cell.border = BORDER
    # 示例行（用户可删除后填写自己的数据）
    samples = [
        "示例：用户登录功能", "高", "待办", "2026-03-01", "2026-03-15",
        "支持邮箱与密码登录，密码至少 8 位且含特殊字符",
    ]
    for j, v in enumerate(samples, 1):
        cell = ws.cell(row=2, column=j, value=v)
        cell.border = BORDER
        cell.alignment = LEFT if j == 6 else CENTER
    widths = [30, 10, 10, 14, 14, 46]
    for j, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(j)].width = w
    ws.row_dimensions[1].height = 24
    return to_bytes(wb)
