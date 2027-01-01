import hashlib
import json
import os
import sqlite3
import threading
import time


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS requirements (
    id TEXT PRIMARY KEY,
    ownerId TEXT DEFAULT '',
    title TEXT NOT NULL,
    content TEXT DEFAULT '',
    planStart TEXT DEFAULT '',
    planEnd TEXT DEFAULT '',
    priority TEXT DEFAULT '中',
    status TEXT DEFAULT 'todo',
    createdAt INTEGER NOT NULL,
    updatedAt INTEGER NOT NULL,
    attachments TEXT DEFAULT '[]',
    history TEXT DEFAULT '[]',
    deleted INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    ownerId TEXT DEFAULT '',
    parentId TEXT DEFAULT '',
    requirementId TEXT DEFAULT '',
    title TEXT NOT NULL,
    content TEXT DEFAULT '',
    planStart TEXT DEFAULT '',
    planEnd TEXT DEFAULT '',
    estHours REAL DEFAULT 0,
    progress INTEGER DEFAULT 0,
    status TEXT DEFAULT 'todo',
    codeBefore TEXT DEFAULT '',
    codeAfter TEXT DEFAULT '',
    actualStart TEXT DEFAULT '',
    actualEnd TEXT DEFAULT '',
    actualHours REAL DEFAULT 0,
    completeNote TEXT DEFAULT '',
    completedAt INTEGER DEFAULT 0,
    createdAt INTEGER NOT NULL,
    updatedAt INTEGER NOT NULL,
    attachments TEXT DEFAULT '[]',
    history TEXT DEFAULT '[]',
    tags TEXT DEFAULT '[]',
    deleted INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS files (
    id TEXT PRIMARY KEY,
    ownerId TEXT DEFAULT '',
    name TEXT NOT NULL,
    size INTEGER DEFAULT 0,
    type TEXT DEFAULT '',
    hash TEXT DEFAULT '',
    createdAt INTEGER DEFAULT 0
);
-- 附件关联表：ownerType(req/task/avatar) + ownerId 指向归属对象，fileId 指向物理文件
CREATE TABLE IF NOT EXISTS attachments (
    id TEXT PRIMARY KEY,
    ownerType TEXT NOT NULL,
    ownerId TEXT NOT NULL,
    fileId TEXT NOT NULL,
    name TEXT DEFAULT '',
    size INTEGER DEFAULT 0,
    mime TEXT DEFAULT '',
    sortOrder INTEGER DEFAULT 0,
    createdBy TEXT DEFAULT '',
    createdAt INTEGER NOT NULL,
    UNIQUE(ownerType, ownerId, fileId)
);
CREATE INDEX IF NOT EXISTS idx_att_owner ON attachments(ownerType, ownerId);
CREATE INDEX IF NOT EXISTS idx_att_file ON attachments(fileId);
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    email TEXT DEFAULT '',
    pwdHash TEXT NOT NULL,
    salt TEXT NOT NULL,
    nickname TEXT DEFAULT '',
    avatar TEXT DEFAULT '',
    role TEXT DEFAULT 'member',
    status TEXT DEFAULT 'active',
    createdAt INTEGER NOT NULL,
    lastLogin INTEGER DEFAULT 0,
    failedAttempts INTEGER DEFAULT 0,
    lockedUntil INTEGER DEFAULT 0,
    sessions TEXT DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS audit (
    id TEXT PRIMARY KEY,
    ts INTEGER NOT NULL,
    userId TEXT DEFAULT '',
    username TEXT DEFAULT '',
    action TEXT NOT NULL,
    detail TEXT DEFAULT '',
    ip TEXT DEFAULT ''
);
-- 字典表：type ∈ priority / req_status / task_status / issue_status；code 为业务值，name 为显示名
CREATE TABLE IF NOT EXISTS dict (
    id TEXT PRIMARY KEY,
    type TEXT NOT NULL,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    sortOrder INTEGER DEFAULT 0,
    UNIQUE(type, code)
);
-- 权限表：独立的功能按钮权限矩阵（role + module + action）
CREATE TABLE IF NOT EXISTS permissions (
    role TEXT NOT NULL,
    module TEXT NOT NULL,
    action TEXT NOT NULL,
    allowed INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (role, module, action)
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
-- AI 模块：调用记录
CREATE TABLE IF NOT EXISTS ai_usage (
    id TEXT PRIMARY KEY,
    ts INTEGER NOT NULL,
    userId TEXT DEFAULT '',
    username TEXT DEFAULT '',
    feature TEXT DEFAULT '',
    provider TEXT DEFAULT '',
    model TEXT DEFAULT '',
    inTok INTEGER DEFAULT 0,
    outTok INTEGER DEFAULT 0,
    ok INTEGER DEFAULT 1,
    err TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_ai_usage_ts ON ai_usage(ts);
CREATE INDEX IF NOT EXISTS idx_ai_usage_user ON ai_usage(userId, ts);
-- AI 模块：结果缓存（相同输入复用，省 token）
CREATE TABLE IF NOT EXISTS ai_cache (
    hash TEXT PRIMARY KEY,
    feature TEXT DEFAULT '',
    result TEXT NOT NULL,
    createdAt INTEGER NOT NULL
);
-- AI 模块：知识库切片与向量（embedding 以 BLOB 存 float32）
CREATE TABLE IF NOT EXISTS kb_docs (
    id TEXT PRIMARY KEY,
    sourceType TEXT NOT NULL,
    sourceId TEXT NOT NULL,
    chunkIndex INTEGER DEFAULT 0,
    content TEXT NOT NULL,
    embedding BLOB,
    dim INTEGER DEFAULT 0,
    embedModel TEXT DEFAULT '',
    createdAt INTEGER NOT NULL,
    UNIQUE(sourceType, sourceId, chunkIndex)
);
CREATE INDEX IF NOT EXISTS idx_kb_source ON kb_docs(sourceType, sourceId);
-- AI 模块：知识库元信息（embedModel/dim/lastIndexed/dirty）
CREATE TABLE IF NOT EXISTS kb_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
-- 问题：独立板块，可挂在某个任务或子任务下（taskId 指向 tasks.id，空串=未关联）
-- status: open 待处理 / doing 处理中 / closed 已处理；处理必填说明，记录处理人与时间，可重新打开
CREATE TABLE IF NOT EXISTS issues (
    id TEXT PRIMARY KEY,
    ownerId TEXT DEFAULT '',
    title TEXT NOT NULL,
    content TEXT DEFAULT '',
    severity TEXT DEFAULT '一般',
    status TEXT DEFAULT 'open',
    taskId TEXT DEFAULT '',
    assignee TEXT DEFAULT '',
    resolvedBy TEXT DEFAULT '',
    resolvedAt INTEGER DEFAULT 0,
    closeNote TEXT DEFAULT '',
    reopenCount INTEGER DEFAULT 0,
    createdAt INTEGER NOT NULL,
    updatedAt INTEGER NOT NULL,
    attachments TEXT DEFAULT '[]',
    history TEXT DEFAULT '[]',
    deleted INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_issues_task ON issues(taskId);
CREATE INDEX IF NOT EXISTS idx_issues_status ON issues(status);
"""

# 字典默认数据：code 与当前业务存储值保持一致（零迁移风险），name 用于界面显示
DEFAULT_DICT = [
    # 优先级
    ("priority", "高", "高", 1),
    ("priority", "中", "中", 2),
    ("priority", "低", "低", 3),
    # 需求状态（4 态）：code 为英文，name 为中文显示
    ("req_status", "todo", "待办", 1),
    ("req_status", "doing", "进行中", 2),
    ("req_status", "done", "已完成", 3),
    ("req_status", "cancelled", "已取消", 4),
    # 任务状态（3 态）：code 为英文，name 为中文显示
    ("task_status", "todo", "待开始", 1),
    ("task_status", "doing", "进行中", 2),
    ("task_status", "done", "已完成", 3),
    # 问题状态（3 态）：code 为英文，name 为中文显示
    ("issue_status", "open", "待处理", 1),
    ("issue_status", "doing", "处理中", 2),
    ("issue_status", "closed", "已处理", 3),
]

# 需求状态老库中文字段值 → 英文 code（启动迁移与备份/Excel 导入共用）
REQ_STATUS_CN_TO_CODE = {
    "待办": "todo", "进行中": "doing", "已完成": "done", "已取消": "cancelled",
}


def normalize_req_status(val, default="todo"):
    """把需求状态归一为英文 code；已是英文 code 或未知值原样返回。"""
    s = str(val or "").strip()
    if not s:
        return default
    return REQ_STATUS_CN_TO_CODE.get(s, s)

# 细粒度权限矩阵：module -> action -> allowed
# home: 看板/统计/数据范围(viewAll)/导出
# req:  查看/新建/编辑/删除/取消/转任务/导出
# task: 查看/新建/编辑/删除/开始/完成/导出
# issue: 查看/新建/编辑/处理/删除（处理单独一项，可只给负责人）
# setting: 查看/账户/权限/备份/迁移/审计/外观/安全
DEFAULT_PERMISSIONS = {
    "admin": {
        "home": {"view": True, "viewAll": True},
        "req": {"view": True, "create": True, "edit": True, "delete": True,
                "cancel": True, "toTask": True, "export": True},
        "task": {"view": True, "create": True, "edit": True, "delete": True,
                 "start": True, "complete": True, "export": True},
        "issue": {"view": True, "create": True, "edit": True, "close": True, "delete": True},
        "inbox": {"view": True, "create": True, "edit": True, "delete": True},
        "setting": {"view": True, "account": True, "perm": True, "backup": True,
                    "migration": True, "audit": True, "appearance": True, "security": True},
        "ai": {"view": True, "config": True, "usage": True, "kb": True},
    },
    "member": {
        "home": {"view": True, "viewAll": False},
        "req": {"view": True, "create": True, "edit": True, "delete": True,
                "cancel": True, "toTask": True, "export": True},
        "task": {"view": True, "create": True, "edit": True, "delete": True,
                 "start": True, "complete": True, "export": True},
        # 成员默认可处理，删除仅管理员（更贴合“谁处理谁负责”的使用习惯）
        "issue": {"view": True, "create": True, "edit": True, "close": True, "delete": False},
        "inbox": {"view": True, "create": True, "edit": True, "delete": True},
        "setting": {"view": True, "account": True, "perm": False, "backup": False,
                    "migration": False, "audit": False, "appearance": True, "security": False},
        "ai": {"view": True, "config": False, "usage": False, "kb": False},
    },
}

# 细粒度 action 缺失时回退到的粗粒度 action（老库兼容 / 防御）
FINE_TO_COARSE = {
    "create": "edit", "delete": "edit", "cancel": "edit", "toTask": "edit",
    "start": "edit", "complete": "edit", "close": "edit",
    "account": "view", "perm": "view", "backup": "view", "migration": "view",
    "audit": "view", "appearance": "view", "security": "view",
    "config": "view", "usage": "view", "kb": "view",
}

# 已被细粒度方案废弃的权限项
STALE_PERMISSIONS = [("home", "edit"), ("setting", "export"), ("home", "stats"), ("home", "export")]

# 管理员保底权限：无论怎么配置，管理员都必须能进首页、进设置、进功能权限页，
# 否则一旦误操作取消这些权限就会把自己彻底锁死，无法恢复。
ADMIN_GUARD = {
    "home": ("view",),
    "setting": ("view", "perm"),
}


def merge_history(old_hist, new_hist):
    """O1：合并历史，保留服务端权威记录，仅追加客户端新增条目（按 time+action+detail 去重）。

    表单整对象 PUT 时携带的是打开表单那一刻的历史副本；若期间另一端通过增量接口
    /api/.../history 追加了记录，直接覆盖会丢失（lost update）。以服务端为准合并可避免。
    """
    old = old_hist or []
    keys = {(h.get("time"), h.get("action"), h.get("detail"))
            for h in old if isinstance(h, dict)}
    out = list(old)
    for h in (new_hist or []):
        if not isinstance(h, dict):
            continue
        k = (h.get("time"), h.get("action"), h.get("detail"))
        if k not in keys:
            out.append(h)
            keys.add(k)
    return out


# AI 模块默认配置：provider 可切换 cloud / ollama；API Key 只存后端 settings
DEFAULT_AI_CONFIG = {
    "enabled": False,
    "provider": "cloud",           # cloud | ollama
    "cloudProvider": "deepseek",   # deepseek | qwen | hunyuan | openai（OpenAI 兼容）
    "apiKey": "",
    "apiBase": "",                 # 自定义 OpenAI 兼容端点，留空用内置默认
    "chatModel": "deepseek-chat",
    "embedProvider": "cloud",      # cloud | ollama（可与 chat 不同）
    "embedModel": "text-embedding-v3",
    "ollamaBase": "http://127.0.0.1:11434",
    "ollamaChatModel": "qwen2.5:7b",
    "ollamaEmbedModel": "nomic-embed-text",
    "temperature": 0.5,
    "maxTokens": 1500,
    "timeout": 40,
    "dailyQuota": 100,             # 全局每日调用上限（0=不限）
    "userQuota": 30,               # 单用户每日调用上限（0=不限）
    "cacheEnabled": True,
}


def ensure_admin_guard(matrix):
    """对 admin 角色强制补齐保底权限，返回是否发生了改动。原地修改 matrix。"""
    changed = False
    if not isinstance(matrix, dict):
        return changed
    adm = matrix.setdefault("admin", {})
    for mod, acts in ADMIN_GUARD.items():
        slot = adm.setdefault(mod, {})
        for act in acts:
            if slot.get(act) is not True:
                slot[act] = True
                changed = True
    return changed


def _norm_att(a):
    """把单条附件归一化为 dict；兼容字符串 fid 与脏数据。返回 None 表示无效。"""
    if isinstance(a, dict):
        fid = str(a.get("id") or "")
        return {"id": fid, "name": a.get("name", ""), "size": a.get("size", 0),
                "type": a.get("type", ""), "createdBy": a.get("createdBy", "")} if fid else None
    if isinstance(a, str) and a:
        return {"id": a, "name": "", "size": 0, "type": "", "createdBy": ""}
    return None


def _norm_atts(atts):
    if not isinstance(atts, list):
        return []
    out = []
    for a in atts:
        n = _norm_att(a)
        if n:
            out.append(n)
    return out


def _norm_tags(tags):
    """归一化标签：纯文字（去掉 # 号）、去重、最多 5 个、单个最长 30 字。"""
    if not isinstance(tags, list):
        return []
    out, seen = [], set()
    for t in tags:
        s = str(t or "").strip().lstrip("#").strip()[:30]
        if s and s not in seen:
            seen.add(s)
            out.append(s)
        if len(out) >= 5:
            break
    return out


class Store:
    def __init__(self, db_path, upload_dir):
        self.upload_dir = upload_dir
        os.makedirs(upload_dir, exist_ok=True)
        db_dir = os.path.dirname(db_path)
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA_SQL)
        self._migrate_columns()
        self.conn.commit()
        self._lock = threading.Lock()
        # 幂等迁移：老数据补齐新结构
        self._migrate_attachments()
        self._migrate_dict()
        self._migrate_status_codes()
        self._migrate_permissions()
        self._migrate_file_meta()

    def _migrate_columns(self):
        for table in ("requirements", "tasks", "files"):
            cols = [r["name"] for r in
                    self.conn.execute("PRAGMA table_info(%s)" % table).fetchall()]
            if "ownerId" not in cols:
                self.conn.execute(
                    "ALTER TABLE %s ADD COLUMN ownerId TEXT DEFAULT ''" % table)
        # 老库补逻辑删除字段
        for table in ("requirements", "tasks"):
            cols = [r["name"] for r in
                    self.conn.execute("PRAGMA table_info(%s)" % table).fetchall()]
            if "deleted" not in cols:
                self.conn.execute(
                    "ALTER TABLE %s ADD COLUMN deleted INTEGER DEFAULT 0" % table)
        # 老库补 files.hash / files.createdAt
        fcols = [r["name"] for r in
                 self.conn.execute("PRAGMA table_info(files)").fetchall()]
        if "hash" not in fcols:
            self.conn.execute("ALTER TABLE files ADD COLUMN hash TEXT DEFAULT ''")
        if "createdAt" not in fcols:
            self.conn.execute("ALTER TABLE files ADD COLUMN createdAt INTEGER DEFAULT 0")
        # 建立 hash 索引（列已确保存在）
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_files_hash ON files(hash)")
        # 老库补 avatar 字段
        ucols = [r["name"] for r in
                 self.conn.execute("PRAGMA table_info(users)").fetchall()]
        if "avatar" not in ucols:
            self.conn.execute("ALTER TABLE users ADD COLUMN avatar TEXT DEFAULT ''")
        # 老库补内嵌 JSON 附件字段（兼容快照）
        for t in ("requirements", "tasks"):
            cols = [r["name"] for r in
                    self.conn.execute("PRAGMA table_info(%s)" % t).fetchall()]
            if "attachments" not in cols:
                self.conn.execute("ALTER TABLE %s ADD COLUMN attachments TEXT DEFAULT '[]'" % t)
        # 老库补任务标签字段（纯文字标签，最多 5 个）
        tcols = [r["name"] for r in
                 self.conn.execute("PRAGMA table_info(tasks)").fetchall()]
        if "tags" not in tcols:
            self.conn.execute("ALTER TABLE tasks ADD COLUMN tags TEXT DEFAULT '[]'")

    def _migrate_file_meta(self):
        """老库文件补 createdAt（设为当前时间，避免被首次 GC 立即清理）。"""
        with self._lock:
            now = int(time.time() * 1000)
            self.conn.execute("UPDATE files SET createdAt=? WHERE createdAt=0 OR createdAt IS NULL", (now,))
            self.conn.commit()

    # ---------- 字典表 ----------
    def _migrate_dict(self):
        with self._lock:
            cnt = self.conn.execute("SELECT COUNT(*) c FROM dict").fetchone()["c"]
            if cnt == 0:
                for dtype, code, name, sort in DEFAULT_DICT:
                    did = hashlib.md5(("dict|%s|%s" % (dtype, code)).encode()).hexdigest()
                    self.conn.execute(
                        "INSERT OR IGNORE INTO dict (id,type,code,name,sortOrder) VALUES (?,?,?,?,?)",
                        (did, dtype, code, name, sort))
                self.conn.commit()

    def _migrate_status_codes(self, force=False):
        """老库需求状态中文字段值 → 英文 code，同步字典 code，并补齐问题状态字典（幂等）。"""
        if not force and self.get_setting("statusCodeMigrated"):
            return
        with self._lock:
            # 1) 需求表状态归一（只改中文旧值，英文 code 不受影响）
            for cn, code in REQ_STATUS_CN_TO_CODE.items():
                self.conn.execute(
                    "UPDATE requirements SET status=? WHERE status=?", (code, cn))
            # 2) 字典表 req_status：中文 code → 英文 code，保留用户自定义 name / sortOrder
            rows = self.conn.execute(
                "SELECT id, code, name, sortOrder FROM dict WHERE type='req_status'"
            ).fetchall()
            for r in rows:
                code = REQ_STATUS_CN_TO_CODE.get(r["code"])
                if not code:
                    continue
                exists = self.conn.execute(
                    "SELECT 1 FROM dict WHERE type='req_status' AND code=?", (code,)).fetchone()
                if not exists:
                    did = hashlib.md5(("dict|req_status|%s" % code).encode()).hexdigest()
                    self.conn.execute(
                        "INSERT INTO dict (id,type,code,name,sortOrder) VALUES (?,?,?,?,?)",
                        (did, "req_status", code, r["name"], r["sortOrder"]))
                elif force:
                    # 备份恢复：以备份中的显示名和排序为准
                    self.conn.execute(
                        "UPDATE dict SET name=?, sortOrder=? WHERE type='req_status' AND code=?",
                        (r["name"], r["sortOrder"], code))
                self.conn.execute(
                    "DELETE FROM dict WHERE type='req_status' AND code=?", (r["code"],))
            # 3) 补齐问题状态字典（老库已有 dict 行但仍需新增 issue_status）
            for dtype, code, name, sort in DEFAULT_DICT:
                if dtype != "issue_status":
                    continue
                did = hashlib.md5(("dict|%s|%s" % (dtype, code)).encode()).hexdigest()
                self.conn.execute(
                    "INSERT OR IGNORE INTO dict (id,type,code,name,sortOrder) VALUES (?,?,?,?,?)",
                    (did, dtype, code, name, sort))
            self.conn.commit()
        self.set_setting("statusCodeMigrated", True)

    def get_dicts(self, dtype=None):
        with self._lock:
            if dtype:
                rows = self.conn.execute(
                    "SELECT id,type,code,name,sortOrder FROM dict WHERE type=? "
                    "ORDER BY sortOrder ASC, code ASC", (dtype,)).fetchall()
            else:
                rows = self.conn.execute(
                    "SELECT id,type,code,name,sortOrder FROM dict "
                    "ORDER BY type ASC, sortOrder ASC, code ASC").fetchall()
        return [dict(r) for r in rows]

    def get_dict_map(self):
        """返回 {type: {code: name}}，供展示层把 code 转成显示名。"""
        out = {}
        for d in self.get_dicts():
            out.setdefault(d["type"], {})[d["code"]] = d["name"]
        return out

    def set_dict_item(self, dtype, code, name, sort=0):
        with self._lock:
            did = hashlib.md5(("dict|%s|%s" % (dtype, code)).encode()).hexdigest()
            self.conn.execute(
                "INSERT INTO dict (id,type,code,name,sortOrder) VALUES (?,?,?,?,?) "
                "ON CONFLICT(type,code) DO UPDATE SET name=excluded.name, sortOrder=excluded.sortOrder",
                (did, dtype, code, name, sort))
            self.conn.commit()

    def restore_dict(self, rows):
        with self._lock:
            self.conn.execute("DELETE FROM dict")
            for r in rows:
                self.conn.execute(
                    "INSERT OR REPLACE INTO dict (id,type,code,name,sortOrder) VALUES (?,?,?,?,?)",
                    (r.get("id"), r.get("type"), r.get("code"), r.get("name", ""), r.get("sortOrder", 0)))
            self.conn.commit()

    # ---------- 权限表 ----------
    def _migrate_permissions(self):
        with self._lock:
            # 清理已废弃的权限项（首页·编辑、设置·导出）
            for mod, act in STALE_PERMISSIONS:
                self.conn.execute("DELETE FROM permissions WHERE module=? AND action=?", (mod, act))
            self.conn.commit()
            cnt = self.conn.execute("SELECT COUNT(*) c FROM permissions").fetchone()["c"]
            if cnt == 0:
                # 空库：优先从老 settings 迁移，否则用默认（锁内直接查表，避免可重入死锁）
                legacy = None
                row = self.conn.execute(
                    "SELECT value FROM settings WHERE key='permissions'").fetchone()
                if row:
                    try:
                        legacy = json.loads(row["value"])
                    except Exception:
                        legacy = None
                matrix = legacy if isinstance(legacy, dict) and legacy else DEFAULT_PERMISSIONS
                self._write_permissions_locked(matrix)
                # 不直接 return：legacy 里可能缺少后来新增的模块（如 issue），继续走下方补齐逻辑
            # 老库升级：按角色+默认矩阵补齐缺失的细粒度 action，保留用户已有配置
            existing = {}
            for r in self.conn.execute("SELECT role,module,action,allowed FROM permissions").fetchall():
                existing[(r["role"], r["module"], r["action"])] = bool(r["allowed"])
            added = 0
            for role, mods in DEFAULT_PERMISSIONS.items():
                for module, ops in mods.items():
                    for action, allowed in ops.items():
                        if (role, module, action) not in existing:
                            # 新增细粒度项一律取默认矩阵值，避免从 view 派生导致普通成员越权
                            self.conn.execute(
                                "INSERT INTO permissions (role,module,action,allowed) VALUES (?,?,?,?)",
                                (role, module, action, 1 if allowed else 0))
                            added += 1
            if added:
                self.conn.commit()

    def get_permissions_matrix(self):
        with self._lock:
            rows = self.conn.execute(
                "SELECT role,module,action,allowed FROM permissions").fetchall()
        matrix = {}
        for r in rows:
            matrix.setdefault(r["role"], {}).setdefault(r["module"], {})[r["action"]] = bool(r["allowed"])
        return matrix

    def set_permissions_matrix(self, matrix):
        with self._lock:
            self._write_permissions_locked(matrix)

    def _write_permissions_locked(self, matrix):
        """调用方需持有 self._lock。过滤废弃项后全量写入权限矩阵。"""
        stale = set(STALE_PERMISSIONS)
        self.conn.execute("DELETE FROM permissions")
        for role, mods in (matrix or {}).items():
            for module, ops in (mods or {}).items():
                for action, allowed in (ops or {}).items():
                    if (module, action) in stale:
                        continue
                    self.conn.execute(
                        "INSERT INTO permissions (role,module,action,allowed) VALUES (?,?,?,?) "
                        "ON CONFLICT(role,module,action) DO UPDATE SET allowed=excluded.allowed",
                        (role, module, action, 1 if allowed else 0))
        self.conn.commit()

    # ---------- 附件关联表 ----------
    def _att_id(self, owner_type, owner_id, file_id):
        return hashlib.md5(("%s|%s|%s" % (owner_type, owner_id, file_id)).encode()).hexdigest()

    def _migrate_attachments(self):
        """幂等迁移：老库内嵌在 JSON / avatar 字段里的附件导入 attachments 表。
        O6：用 settings 标记记录已完成，避免每次启动全表扫描与 INSERT OR IGNORE。
        """
        with self._lock:
            # 直接查 settings 表，避免再调用 get_setting 造成不可重入锁死锁
            if self.conn.execute(
                    "SELECT 1 FROM settings WHERE key='_mig_attachments_v1'").fetchone():
                return
            now = int(time.time() * 1000)
            for table, otype in (("requirements", "req"), ("tasks", "task")):
                rows = self.conn.execute("SELECT id, attachments FROM %s" % table).fetchall()
                for r in rows:
                    try:
                        atts = json.loads(r["attachments"] or "[]")
                    except Exception:
                        atts = []
                    for idx, a in enumerate(_norm_atts(atts)):
                        fid = a["id"]
                        aid = self._att_id(otype, r["id"], fid)
                        self.conn.execute(
                            "INSERT OR IGNORE INTO attachments "
                            "(id,ownerType,ownerId,fileId,name,size,mime,sortOrder,createdBy,createdAt) "
                            "VALUES (?,?,?,?,?,?,?,?,?,?)",
                            (aid, otype, r["id"], fid, a.get("name", ""), a.get("size", 0),
                             a.get("type", ""), idx, "", now))
            urows = self.conn.execute("SELECT id, avatar FROM users").fetchall()
            for u in urows:
                fid = str(u["avatar"] or "")
                if not fid:
                    continue
                aid = self._att_id("avatar", u["id"], fid)
                self.conn.execute(
                    "INSERT OR IGNORE INTO attachments "
                    "(id,ownerType,ownerId,fileId,name,size,mime,sortOrder,createdBy,createdAt) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (aid, "avatar", u["id"], fid, "avatar", 0, "image/*", 0, "", now))
            self.conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES ('_mig_attachments_v1','1')")
            self.conn.commit()

    def list_attachments(self, owner_type, owner_id):
        with self._lock:
            rows = self.conn.execute(
                "SELECT fileId AS id, name, size, mime AS type, sortOrder FROM attachments "
                "WHERE ownerType=? AND ownerId=? ORDER BY sortOrder ASC, createdAt ASC",
                (owner_type, owner_id)).fetchall()
        return [dict(r) for r in rows]

    def sync_attachments(self, owner_type, owner_id, atts):
        """把某对象的附件同步为 atts 列表（增量 diff），不动对象本体。"""
        atts = _norm_atts(atts)
        wanted = {a["id"] for a in atts}
        with self._lock:
            existing = {r["fileId"]: r["id"] for r in self.conn.execute(
                "SELECT id, fileId FROM attachments WHERE ownerType=? AND ownerId=?",
                (owner_type, owner_id)).fetchall()}
            for fid, aid in existing.items():
                if fid not in wanted:
                    self.conn.execute("DELETE FROM attachments WHERE id=?", (aid,))
            now = int(time.time() * 1000)
            for idx, a in enumerate(atts):
                fid = a["id"]
                if not fid or fid in existing:
                    continue
                aid = self._att_id(owner_type, owner_id, fid)
                self.conn.execute(
                    "INSERT OR IGNORE INTO attachments "
                    "(id,ownerType,ownerId,fileId,name,size,mime,sortOrder,createdBy,createdAt) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (aid, owner_type, owner_id, fid, a.get("name", ""), a.get("size", 0),
                     a.get("type", ""), idx, a.get("createdBy", ""), now))
            self.conn.commit()

    def append_history(self, owner_type, owner_id, action, detail, ts=None):
        """只追加操作记录，绝不触碰附件/其他字段。"""
        table = {"req": "requirements", "task": "tasks", "issue": "issues"}.get(owner_type)
        if not table:
            return None
        now = ts or int(time.time() * 1000)
        with self._lock:
            row = self.conn.execute("SELECT history FROM %s WHERE id=?" % table, (owner_id,)).fetchone()
            if not row:
                return None
            hist = json.loads(row["history"] or "[]")
            hist.append({"time": now, "action": action, "detail": detail})
            self.conn.execute("UPDATE %s SET history=?, updatedAt=? WHERE id=?" % table,
                              (json.dumps(hist, ensure_ascii=False), now, owner_id))
            self.conn.commit()
            return hist

    def set_avatar(self, user_id, file_id, name="", size=0, mime=""):
        with self._lock:
            self.conn.execute("DELETE FROM attachments WHERE ownerType='avatar' AND ownerId=?", (user_id,))
            aid = self._att_id("avatar", user_id, file_id)
            self.conn.execute(
                "INSERT OR REPLACE INTO attachments "
                "(id,ownerType,ownerId,fileId,name,size,mime,sortOrder,createdBy,createdAt) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (aid, "avatar", user_id, file_id, name, size, mime, 0, "", int(time.time() * 1000)))
            self.conn.commit()
        return file_id

    def get_avatar(self, user_id):
        with self._lock:
            row = self.conn.execute(
                "SELECT fileId FROM attachments WHERE ownerType='avatar' AND ownerId=? "
                "ORDER BY createdAt DESC LIMIT 1", (user_id,)).fetchone()
        return row["fileId"] if row else ""

    def close(self):
        self.conn.close()

    # ---------- 需求 ----------
    def find_by_title(self, kind, title, owner_id=None, all_data=False, exclude_id=None):
        """按标题查找未删除的需求/任务（用于标题判重），与列表相同的 owner 范围口径。"""
        title = (title or "").strip()
        if not title:
            return None
        table = "requirements" if kind == "req" else "tasks"
        sql = "SELECT * FROM %s WHERE deleted=0 AND title=?" % table
        args = [title]
        if not all_data and owner_id is not None:
            sql += " AND (ownerId=? OR ownerId='')"
            args.append(owner_id)
        if exclude_id:
            sql += " AND id!=?"
            args.append(exclude_id)
        with self._lock:
            row = self.conn.execute(sql, args).fetchone()
        if not row:
            return None
        return self._row_to_req(row) if kind == "req" else self._row_to_task(row)

    def list_requirements(self, owner_id=None, all_data=False):
        with self._lock:
            if all_data:
                rows = self.conn.execute(
                    "SELECT * FROM requirements WHERE deleted=0 ORDER BY updatedAt DESC, createdAt DESC, id DESC").fetchall()
            elif owner_id is not None:
                rows = self.conn.execute(
                    "SELECT * FROM requirements WHERE deleted=0 AND (ownerId=? OR ownerId='') "
                    "ORDER BY updatedAt DESC, createdAt DESC, id DESC", (owner_id,)).fetchall()
            else:
                rows = self.conn.execute(
                    "SELECT * FROM requirements WHERE deleted=0 ORDER BY updatedAt DESC, createdAt DESC, id DESC").fetchall()
        return [self._row_to_req(r) for r in rows]

    def get_requirement(self, rid):
        with self._lock:
            row = self.conn.execute(
                "SELECT * FROM requirements WHERE id=? AND deleted=0", (rid,)).fetchone()
        return self._row_to_req(row) if row else None

    def save_requirement(self, data):
        hist = data.get("history") or []
        atts = _norm_atts(data.get("attachments") or [])
        deleted = 1 if data.get("deleted") else 0
        with self._lock:
            self.conn.execute(
                "INSERT INTO requirements "
                "(id,ownerId,title,content,planStart,planEnd,priority,status,createdAt,updatedAt,attachments,history,deleted) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(id) DO UPDATE SET "
                "ownerId=excluded.ownerId, title=excluded.title, content=excluded.content, "
                "planStart=excluded.planStart, planEnd=excluded.planEnd, "
                "priority=excluded.priority, status=excluded.status, "
                "updatedAt=excluded.updatedAt, attachments=excluded.attachments, "
                "history=excluded.history, deleted=excluded.deleted",
                (data["id"], data.get("ownerId", ""), data.get("title", ""),
                 data.get("content", ""), data.get("planStart", ""),
                 data.get("planEnd", ""), data.get("priority", "中"),
                 normalize_req_status(data.get("status")), data.get("createdAt", 0),
                 data.get("updatedAt", 0), json.dumps(atts, ensure_ascii=False),
                 json.dumps(hist, ensure_ascii=False), deleted))
            self.conn.commit()
        # 附件权威存到关联表（旧 JSON 字段保留作为兼容快照）
        self.sync_attachments("req", data["id"], atts)

    def delete_requirement(self, rid):
        """逻辑删除：只置 deleted=1，附件关联保留，物理文件交给 GC。"""
        with self._lock:
            self.conn.execute("UPDATE requirements SET deleted=1, updatedAt=? WHERE id=?",
                              (int(time.time() * 1000), rid))
            self.conn.commit()

    def unlink_requirement(self, rid, detail="此任务需求被删除，已取消关联"):
        """删除需求时：批量取消关联任务的 requirementId，并追加操作记录（增量，不覆盖附件）。"""
        with self._lock:
            rows = self.conn.execute(
                "SELECT id, history FROM tasks WHERE requirementId=? AND deleted=0", (rid,)).fetchall()
            now = int(time.time() * 1000)
            for r in rows:
                hist = json.loads(r["history"] or "[]")
                hist.append({"time": now, "action": "需求删除", "detail": detail})
                self.conn.execute(
                    "UPDATE tasks SET requirementId='', updatedAt=?, history=? WHERE id=?",
                    (now, json.dumps(hist, ensure_ascii=False), r["id"]))
            self.conn.commit()
        return len(rows)

    def _row_to_req(self, row):
        d = dict(row)
        d["history"] = json.loads(d.get("history") or "[]")
        # 关联表为权威；表为空时回退到旧 JSON 字段（兼容未迁移数据）
        linked = self.list_attachments("req", d["id"])
        d["attachments"] = linked if linked else _norm_atts(json.loads(d.get("attachments") or "[]"))
        return d

    # ---------- 任务 ----------
    def list_tasks(self, owner_id=None, all_data=False):
        with self._lock:
            if all_data:
                rows = self.conn.execute(
                    "SELECT * FROM tasks WHERE deleted=0 ORDER BY updatedAt DESC, createdAt DESC, id DESC").fetchall()
            elif owner_id is not None:
                rows = self.conn.execute(
                    "SELECT * FROM tasks WHERE deleted=0 AND (ownerId=? OR ownerId='') "
                    "ORDER BY updatedAt DESC, createdAt DESC, id DESC", (owner_id,)).fetchall()
            else:
                rows = self.conn.execute(
                    "SELECT * FROM tasks WHERE deleted=0 ORDER BY updatedAt DESC, createdAt DESC, id DESC").fetchall()
        return [self._row_to_task(r) for r in rows]

    def get_task(self, tid):
        with self._lock:
            row = self.conn.execute("SELECT * FROM tasks WHERE id=? AND deleted=0", (tid,)).fetchone()
        return self._row_to_task(row) if row else None

    def list_children(self, tid):
        """列出某任务下未删除的直接子任务（用于删除前判断是否存在子任务）。"""
        with self._lock:
            rows = self.conn.execute(
                "SELECT id, title FROM tasks WHERE parentId=? AND deleted=0", (tid,)).fetchall()
        return [dict(r) for r in rows]

    def list_descendants(self, tid):
        """递归列出某任务的所有后代 id（子任务、孙任务…）。

        修复：不按 deleted 过滤 —— 即使某个中间父任务已被单独删除，其后代仍要被
        找到并一并级联，避免孙任务成为 deleted=0 但父链已断的孤儿。
        """
        out = []
        frontier = [tid]
        with self._lock:
            while frontier:
                marks = ",".join("?" for _ in frontier)
                rows = self.conn.execute(
                    "SELECT id FROM tasks WHERE parentId IN (%s)" % marks,
                    frontier).fetchall()
                frontier = [r["id"] for r in rows if r["id"] not in out]
                out.extend(frontier)
        return out

    def save_task(self, data):
        att = _norm_atts(data.get("attachments") or [])
        hist = data.get("history") or []
        tags = _norm_tags(data.get("tags") or [])
        deleted = 1 if data.get("deleted") else 0
        with self._lock:
            self.conn.execute(
                "INSERT INTO tasks "
                "(id,ownerId,parentId,requirementId,title,content,planStart,planEnd,"
                "estHours,progress,status,codeBefore,codeAfter,actualStart,actualEnd,"
                "actualHours,completeNote,completedAt,createdAt,updatedAt,attachments,history,tags,deleted) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(id) DO UPDATE SET "
                "ownerId=excluded.ownerId, parentId=excluded.parentId, "
                "requirementId=excluded.requirementId, title=excluded.title, "
                "content=excluded.content, planStart=excluded.planStart, "
                "planEnd=excluded.planEnd, estHours=excluded.estHours, "
                "progress=excluded.progress, status=excluded.status, "
                "codeBefore=excluded.codeBefore, codeAfter=excluded.codeAfter, "
                "actualStart=excluded.actualStart, actualEnd=excluded.actualEnd, "
                "actualHours=excluded.actualHours, completeNote=excluded.completeNote, "
                "completedAt=excluded.completedAt, updatedAt=excluded.updatedAt, "
                "attachments=excluded.attachments, history=excluded.history, "
                "tags=excluded.tags, deleted=excluded.deleted",
                (data["id"], data.get("ownerId", ""), data.get("parentId", ""),
                 data.get("requirementId", ""), data.get("title", ""),
                 data.get("content", ""), data.get("planStart", ""),
                 data.get("planEnd", ""), data.get("estHours", 0),
                 data.get("progress", 0), data.get("status", "todo"),
                 data.get("codeBefore", ""), data.get("codeAfter", ""),
                 data.get("actualStart", ""), data.get("actualEnd", ""),
                 data.get("actualHours", 0), data.get("completeNote", ""),
                 data.get("completedAt", 0), data.get("createdAt", 0),
                 data.get("updatedAt", 0), json.dumps(att, ensure_ascii=False),
                 json.dumps(hist, ensure_ascii=False), json.dumps(tags, ensure_ascii=False),
                 deleted))
            self.conn.commit()
        # 附件权威存到关联表（旧 JSON 字段保留作为兼容快照）
        self.sync_attachments("task", data["id"], att)

    def delete_task(self, tid, cascade=True):
        """逻辑删除：本任务 + 所有后代置 deleted=1；附件关联保留。返回被删 id 列表。"""
        ids = [tid]
        if cascade:
            ids.extend(self.list_descendants(tid))
        with self._lock:
            now = int(time.time() * 1000)
            marks = ",".join("?" for _ in ids)
            self.conn.execute(
                "UPDATE tasks SET deleted=1, updatedAt=? WHERE id IN (%s)" % marks,
                [now] + ids)
            self.conn.commit()
        return ids

    def _row_to_task(self, row):
        d = dict(row)
        # 关联表为权威；表为空时回退到旧 JSON 字段（兼容未迁移数据）
        linked = self.list_attachments("task", d["id"])
        d["attachments"] = linked if linked else _norm_atts(json.loads(d.get("attachments") or "[]"))
        d["history"] = json.loads(d.get("history") or "[]")
        try:
            d["tags"] = _norm_tags(json.loads(d.get("tags") or "[]"))
        except (ValueError, TypeError):
            d["tags"] = []
        return d

    # ---------- 问题（独立板块，可挂在任务 / 子任务下） ----------
    def list_issues(self, owner_id=None, all_data=False):
        with self._lock:
            if all_data or owner_id is None:
                rows = self.conn.execute(
                    "SELECT * FROM issues WHERE deleted=0 ORDER BY updatedAt DESC, createdAt DESC, id DESC").fetchall()
            else:
                rows = self.conn.execute(
                    "SELECT * FROM issues WHERE deleted=0 AND (ownerId=? OR ownerId='') "
                    "ORDER BY updatedAt DESC, createdAt DESC, id DESC", (owner_id,)).fetchall()
        return [self._row_to_issue(r) for r in rows]

    def get_issue(self, iid):
        with self._lock:
            row = self.conn.execute(
                "SELECT * FROM issues WHERE id=? AND deleted=0", (iid,)).fetchone()
        return self._row_to_issue(row) if row else None

    def save_issue(self, data):
        att = _norm_atts(data.get("attachments") or [])
        hist = data.get("history") or []
        deleted = 1 if data.get("deleted") else 0
        with self._lock:
            self.conn.execute(
                "INSERT INTO issues "
                "(id,ownerId,title,content,severity,status,taskId,assignee,resolvedBy,resolvedAt,"
                "closeNote,reopenCount,createdAt,updatedAt,attachments,history,deleted) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(id) DO UPDATE SET "
                "ownerId=excluded.ownerId, title=excluded.title, content=excluded.content, "
                "severity=excluded.severity, status=excluded.status, taskId=excluded.taskId, "
                "assignee=excluded.assignee, resolvedBy=excluded.resolvedBy, "
                "resolvedAt=excluded.resolvedAt, closeNote=excluded.closeNote, "
                "reopenCount=excluded.reopenCount, updatedAt=excluded.updatedAt, "
                "attachments=excluded.attachments, history=excluded.history, deleted=excluded.deleted",
                (data["id"], data.get("ownerId", ""), data.get("title", ""),
                 data.get("content", ""), data.get("severity", "一般"),
                 data.get("status", "open"), data.get("taskId", ""),
                 data.get("assignee", ""), data.get("resolvedBy", ""),
                 data.get("resolvedAt", 0), data.get("closeNote", ""),
                 data.get("reopenCount", 0), data.get("createdAt", 0),
                 data.get("updatedAt", 0), json.dumps(att, ensure_ascii=False),
                 json.dumps(hist, ensure_ascii=False), deleted))
            self.conn.commit()
        # 附件权威存到关联表（旧 JSON 字段保留作为兼容快照）
        self.sync_attachments("issue", data["id"], att)

    def delete_issue(self, iid):
        """逻辑删除：置 deleted=1，附件关联保留，物理文件交给 GC。"""
        with self._lock:
            self.conn.execute("UPDATE issues SET deleted=1, updatedAt=? WHERE id=?",
                              (int(time.time() * 1000), iid))
            self.conn.commit()

    def unlink_task_issues(self, task_ids, detail="原关联任务已删除，问题回到未关联"):
        """任务（含级联删除的子任务）被删除时：把关联问题退回「未关联」并记一条历史，问题本身不删。

        返回受影响的问题数量。
        """
        ids = [x for x in (task_ids or []) if x]
        if not ids:
            return 0
        n = 0
        now = int(time.time() * 1000)
        with self._lock:
            marks = ",".join("?" for _ in ids)
            rows = self.conn.execute(
                "SELECT id, history FROM issues WHERE taskId IN (%s) AND deleted=0" % marks,
                ids).fetchall()
            for r in rows:
                hist = json.loads(r["history"] or "[]")
                hist.append({"time": now, "action": "取消关联", "detail": detail})
                self.conn.execute(
                    "UPDATE issues SET taskId='', updatedAt=?, history=? WHERE id=?",
                    (now, json.dumps(hist, ensure_ascii=False), r["id"]))
                n += 1
            self.conn.commit()
        return n

    def issue_counts_by_task(self):
        """按任务聚合问题数量：{taskId: {"total": n, "open": m}}（只计未删除的问题）。

        任务列表徽标用它一次 GROUP BY 取全量计数，避免前端逐条任务请求（N+1）。
        """
        with self._lock:
            rows = self.conn.execute(
                "SELECT taskId, COUNT(*) AS total, "
                "SUM(CASE WHEN status<>'closed' THEN 1 ELSE 0 END) AS open "
                "FROM issues WHERE deleted=0 AND taskId<>'' GROUP BY taskId").fetchall()
        return {r["taskId"]: {"total": r["total"], "open": r["open"] or 0} for r in rows}

    def _row_to_issue(self, row):
        d = dict(row)
        linked = self.list_attachments("issue", d["id"])
        d["attachments"] = linked if linked else _norm_atts(json.loads(d.get("attachments") or "[]"))
        d["history"] = json.loads(d.get("history") or "[]")
        return d

    # ---------- 文件（内容寻址去重 + GC） ----------
    def find_file_by_hash(self, file_hash):
        if not file_hash:
            return None
        with self._lock:
            row = self.conn.execute(
                "SELECT * FROM files WHERE hash=? ORDER BY createdAt ASC LIMIT 1",
                (file_hash,)).fetchone()
        return dict(row) if row else None

    def save_file(self, fid, name, size, typ, blob, owner_id="", file_hash=""):
        path = os.path.join(self.upload_dir, fid)
        if not os.path.exists(path):
            with open(path, "wb") as f:
                f.write(blob)
        with self._lock:
            self.conn.execute(
                "INSERT INTO files (id,ownerId,name,size,type,hash,createdAt) VALUES (?,?,?,?,?,?,?) "
                "ON CONFLICT(id) DO UPDATE SET ownerId=excluded.ownerId, "
                "name=excluded.name, size=excluded.size, type=excluded.type, "
                "hash=excluded.hash, createdAt=CASE WHEN files.createdAt=0 THEN excluded.createdAt ELSE files.createdAt END",
                (fid, owner_id, name, size, typ, file_hash, int(time.time() * 1000)))
            self.conn.commit()

    def touch_file(self, fid, name, size, typ, owner_id=""):
        """去重命中时刷新文件元信息（保留 createdAt、物理文件与首上传者 ownerId）。

        修复：不再覆盖 ownerId。内容寻址去重下同一物理文件可被多人复用，
        若每次上传都改写 ownerId 会把归属帖到最后一个上传者身上，造成归属混乱。
        """
        with self._lock:
            self.conn.execute(
                "UPDATE files SET name=?, size=?, type=? WHERE id=?",
                (name, size, typ, fid))
            self.conn.commit()

    def get_file_record(self, fid):
        with self._lock:
            row = self.conn.execute("SELECT * FROM files WHERE id=?", (fid,)).fetchone()
        return dict(row) if row else None

    def file_owners(self, fid):
        """反查物理文件被哪些归属对象引用：返回 [(ownerType, ownerId), ...]。

        用于文件下载/删除的归属校验：文件归属不只看 files.ownerId（上传者），
        更看它被挂到哪些需求/任务/头像上。
        """
        with self._lock:
            rows = self.conn.execute(
                "SELECT DISTINCT ownerType, ownerId FROM attachments WHERE fileId=?",
                (fid,)).fetchall()
        return [(r["ownerType"], r["ownerId"]) for r in rows]

    def read_file_blob(self, fid):
        path = os.path.join(self.upload_dir, fid)
        if not os.path.exists(path):
            return None
        with open(path, "rb") as f:
            return f.read()

    def list_all_files(self):
        with self._lock:
            rows = self.conn.execute("SELECT * FROM files").fetchall()
        return [dict(r) for r in rows]

    def gc_files(self, grace_ms=2 * 3600 * 1000, force=False):
        """清理无引用且超过宽限期的物理文件。返回清理数量。"""
        now = int(time.time() * 1000)
        with self._lock:
            rows = self.conn.execute("SELECT id, createdAt FROM files").fetchall()
            referenced = {r["fileId"] for r in self.conn.execute(
                "SELECT DISTINCT fileId FROM attachments").fetchall()}
            victims = []
            for r in rows:
                if r["id"] in referenced:
                    continue
                created = r["createdAt"] or 0
                if not force and (now - created) < grace_ms:
                    continue
                victims.append(r["id"])
            for fid in victims:
                path = os.path.join(self.upload_dir, fid)
                if os.path.exists(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass
                self.conn.execute("DELETE FROM files WHERE id=?", (fid,))
            self.conn.commit()
        return len(victims)

    def delete_file(self, fid):
        path = os.path.join(self.upload_dir, fid)
        if os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass
        with self._lock:
            self.conn.execute("DELETE FROM files WHERE id=?", (fid,))
            self.conn.commit()

    def clear_all(self):
        with self._lock:
            # B2：物理删除附件文件。过去只清 files 表，磁盘文件残留且 gc_files 只按 files 表扫描，
            # 覆盖导入/恢复会不断累积孤儿文件。
            if os.path.isdir(self.upload_dir):
                for name in os.listdir(self.upload_dir):
                    path = os.path.join(self.upload_dir, name)
                    if os.path.isfile(path):
                        try:
                            os.remove(path)
                        except OSError:
                            pass
            self.conn.execute("DELETE FROM requirements")
            self.conn.execute("DELETE FROM tasks")
            self.conn.execute("DELETE FROM issues")
            self.conn.execute("DELETE FROM files")
            self.conn.execute("DELETE FROM attachments")
            self.conn.commit()

    # ---------- 用户 ----------
    def count_users(self):
        with self._lock:
            return self.conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"]

    def _decode_user(self, row):
        d = dict(row)
        d["sessions"] = json.loads(d.get("sessions") or "[]")
        return d

    def get_user_by_name(self, username):
        with self._lock:
            row = self.conn.execute(
                "SELECT * FROM users WHERE username=?", (username,)).fetchone()
        return self._decode_user(row) if row else None

    def get_user(self, uid):
        with self._lock:
            row = self.conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        return self._decode_user(row) if row else None

    def list_users(self):
        with self._lock:
            rows = self.conn.execute(
                "SELECT * FROM users ORDER BY createdAt ASC").fetchall()
        return [self._row_to_user(r) for r in rows]

    def _row_to_user(self, row):
        d = dict(row)
        d["sessions"] = json.loads(d.get("sessions") or "[]")
        d.pop("pwdHash", None)
        d.pop("salt", None)
        return d

    def create_user(self, data):
        with self._lock:
            self.conn.execute(
                "INSERT INTO users "
                "(id,username,email,pwdHash,salt,nickname,role,status,createdAt,"
                "lastLogin,failedAttempts,lockedUntil,sessions) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (data["id"], data["username"], data.get("email", ""),
                 data["pwdHash"], data["salt"], data.get("nickname", ""),
                 data.get("role", "member"), data.get("status", "active"),
                 data.get("createdAt", int(time.time() * 1000)), 0, 0, 0,
                 json.dumps(data.get("sessions", []))))
            self.conn.commit()
        return self.get_user(data["id"])

    def update_user(self, uid, fields):
        cols, vals = [], []
        for k in ("email", "nickname", "avatar", "role", "status", "pwdHash", "salt",
                  "lastLogin", "failedAttempts", "lockedUntil", "sessions"):
            if k in fields:
                cols.append("%s=?" % k)
                v = fields[k]
                if k == "sessions":
                    v = json.dumps(v)
                vals.append(v)
        if not cols:
            return self.get_user(uid)
        vals.append(uid)
        with self._lock:
            self.conn.execute(
                "UPDATE users SET %s WHERE id=?" % ",".join(cols), vals)
            self.conn.commit()
        # 头像双写到关联表（清空 avatar 时同步删除关联）
        if "avatar" in fields:
            av = str(fields["avatar"] or "")
            if av:
                self.set_avatar(uid, av)
            else:
                with self._lock:
                    self.conn.execute(
                        "DELETE FROM attachments WHERE ownerType='avatar' AND ownerId=?", (uid,))
                    self.conn.commit()
        return self.get_user(uid)

    # ---------- 审计 ----------
    def add_audit(self, rec):
        with self._lock:
            self.conn.execute(
                "INSERT INTO audit (id,ts,userId,username,action,detail,ip) "
                "VALUES (?,?,?,?,?,?,?)",
                (rec.get("id"), rec.get("ts", int(time.time() * 1000)),
                 rec.get("userId", ""), rec.get("username", ""),
                 rec.get("action", ""), rec.get("detail", ""), rec.get("ip", "")))
            self.conn.commit()

    def list_audit(self, limit=200):
        with self._lock:
            rows = self.conn.execute(
                "SELECT * FROM audit ORDER BY ts DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def clear_audit(self):
        with self._lock:
            self.conn.execute("DELETE FROM audit")
            self.conn.commit()

    # ---------- 设置 ----------
    def get_setting(self, key, default=None):
        with self._lock:
            row = self.conn.execute(
                "SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        if not row:
            return default
        try:
            return json.loads(row["value"])
        except Exception:
            return row["value"]

    def set_setting(self, key, value):
        v = json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value
        with self._lock:
            self.conn.execute(
                "INSERT INTO settings (key,value) VALUES (?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, v))
            self.conn.commit()

    def list_all_settings(self):
        """备份用：返回全部设置项原始行 [{key, value}, ...]。"""
        with self._lock:
            rows = self.conn.execute("SELECT key, value FROM settings").fetchall()
        return [dict(r) for r in rows]

    def restore_settings(self, rows):
        """恢复设置项（replace 模式调用方会先清空）。value 原样写回，避免二次编码。"""
        with self._lock:
            for r in rows or []:
                self.conn.execute(
                    "INSERT INTO settings (key,value) VALUES (?,?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (r.get("key", ""), r.get("value", "")))
            self.conn.commit()
        return len(rows or [])

    def list_users_raw(self):
        """备份用：返回全部用户原始行（含 pwdHash/salt/sessions，密码可完整迁移）。"""
        with self._lock:
            rows = self.conn.execute("SELECT * FROM users").fetchall()
        return [dict(r) for r in rows]

    def restore_users(self, rows):
        """恢复用户账号。replace 模式由调用方决定是否先清空。"""
        with self._lock:
            for u in rows or []:
                self.conn.execute(
                    "INSERT INTO users "
                    "(id,username,email,pwdHash,salt,nickname,role,status,createdAt,"
                    "lastLogin,failedAttempts,lockedUntil,sessions) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?) "
                    "ON CONFLICT(id) DO UPDATE SET "
                    "username=excluded.username, email=excluded.email, "
                    "pwdHash=excluded.pwdHash, salt=excluded.salt, "
                    "nickname=excluded.nickname, role=excluded.role, status=excluded.status, "
                    "createdAt=excluded.createdAt, lastLogin=excluded.lastLogin, "
                    "failedAttempts=excluded.failedAttempts, lockedUntil=excluded.lockedUntil, "
                    "sessions=excluded.sessions",
                    (u.get("id"), u.get("username"), u.get("email", ""),
                     u.get("pwdHash", ""), u.get("salt", ""), u.get("nickname", ""),
                     u.get("role", "member"), u.get("status", "active"),
                     u.get("createdAt", int(time.time() * 1000)), u.get("lastLogin", 0),
                     u.get("failedAttempts", 0), u.get("lockedUntil", 0),
                     u.get("sessions", "[]")))
            self.conn.commit()
        return len(rows or [])

    def clear_settings(self):
        with self._lock:
            self.conn.execute("DELETE FROM settings")
            self.conn.commit()

    def clear_users(self):
        with self._lock:
            self.conn.execute("DELETE FROM users")
            self.conn.commit()

    def ensure_default_settings(self):
        if self.get_setting("permissions") is None:
            self.set_setting("permissions", DEFAULT_PERMISSIONS)
        if self.get_setting("security") is None:
            self.set_setting("security", {
                "maxFailedAttempts": 5,
                "lockMinutes": 15,
                "autoCompleteReq": True,
                "maxDevices": 3,
            })
        else:
            sec = self.get_setting("security", {})
            if isinstance(sec, dict):
                changed = False
                if "autoCompleteReq" not in sec:
                    sec["autoCompleteReq"] = True
                    changed = True
                if "maxDevices" not in sec:
                    sec["maxDevices"] = 3
                    changed = True
                if changed:
                    self.set_setting("security", sec)
        if self.get_setting("appearance") is None:
            self.set_setting("appearance", {
                "theme": "light",
                "bgMode": "gradient",
                "bgColor": "#2563eb",
                "bgImage": "",
                "bgPreset": "codebreeze",
            })
        else:
            # 兼容老库：旧标识 workbuddy 迁移为代码清风 codebreeze
            ap = self.get_setting("appearance", {})
            if isinstance(ap, dict) and ap.get("bgPreset") == "workbuddy":
                ap["bgPreset"] = "codebreeze"
                self.set_setting("appearance", ap)
        if self.get_setting("aiConfig") is None:
            self.set_setting("aiConfig", DEFAULT_AI_CONFIG)

    # ================= AI 模块 =================
    # ---------- 调用记录 ----------
    def add_ai_usage(self, rec):
        with self._lock:
            self.conn.execute(
                "INSERT INTO ai_usage (id,ts,userId,username,feature,provider,model,inTok,outTok,ok,err) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (rec.get("id"), rec.get("ts", int(time.time() * 1000)),
                 rec.get("userId", ""), rec.get("username", ""),
                 rec.get("feature", ""), rec.get("provider", ""), rec.get("model", ""),
                 rec.get("inTok", 0), rec.get("outTok", 0),
                 1 if rec.get("ok", True) else 0, rec.get("err", "")))
            self.conn.commit()

    def list_ai_usage(self, limit=200, user_id=None):
        with self._lock:
            if user_id:
                rows = self.conn.execute(
                    "SELECT * FROM ai_usage WHERE userId=? ORDER BY ts DESC LIMIT ?",
                    (user_id, limit)).fetchall()
            else:
                rows = self.conn.execute(
                    "SELECT * FROM ai_usage ORDER BY ts DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def ai_usage_count(self, since_ts=0, user_id=None):
        """统计指定时间之后的调用次数；user_id 为空则统计全局。"""
        with self._lock:
            if user_id:
                row = self.conn.execute(
                    "SELECT COUNT(*) c FROM ai_usage WHERE ts>=? AND userId=?",
                    (since_ts, user_id)).fetchone()
            else:
                row = self.conn.execute(
                    "SELECT COUNT(*) c FROM ai_usage WHERE ts>=?", (since_ts,)).fetchone()
        return row["c"] if row else 0

    # ---------- 结果缓存 ----------
    def get_ai_cache(self, h, max_age_days=7):
        """读取缓存；超过 max_age_days 视为失效（返回 None），避免陈旧结果长期驻留。"""
        with self._lock:
            row = self.conn.execute(
                "SELECT result,createdAt FROM ai_cache WHERE hash=?", (h,)).fetchone()
        if not row:
            return None
        if max_age_days and max_age_days > 0:
            cutoff = int(time.time() * 1000) - int(max_age_days) * 86400 * 1000
            if (row["createdAt"] or 0) < cutoff:
                return None
        return row["result"]

    def set_ai_cache(self, h, feature, result):
        with self._lock:
            self.conn.execute(
                "INSERT INTO ai_cache (hash,feature,result,createdAt) VALUES (?,?,?,?) "
                "ON CONFLICT(hash) DO UPDATE SET result=excluded.result, createdAt=excluded.createdAt",
                (h, feature, result, int(time.time() * 1000)))
            self.conn.commit()

    def clear_ai_cache(self):
        with self._lock:
            self.conn.execute("DELETE FROM ai_cache")
            self.conn.commit()

    def cleanup_ai_data(self, usage_days=30, cache_days=7):
        """清理过期的 AI 调用记录与缓存，防止表无限膨胀。返回删除行数。"""
        now = int(time.time() * 1000)
        u_cut = now - max(1, int(usage_days)) * 86400 * 1000
        c_cut = now - max(1, int(cache_days)) * 86400 * 1000
        with self._lock:
            u = self.conn.execute("DELETE FROM ai_usage WHERE ts < ?", (u_cut,)).rowcount
            c = self.conn.execute("DELETE FROM ai_cache WHERE createdAt < ?", (c_cut,)).rowcount
            self.conn.commit()
        return {"usage": u, "cache": c}

    # ---------- 知识库 ----------
    def upsert_kb_doc(self, doc):
        with self._lock:
            self.conn.execute(
                "INSERT INTO kb_docs (id,sourceType,sourceId,chunkIndex,content,embedding,dim,embedModel,createdAt) "
                "VALUES (?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(sourceType,sourceId,chunkIndex) DO UPDATE SET "
                "id=excluded.id, content=excluded.content, embedding=excluded.embedding, "
                "dim=excluded.dim, embedModel=excluded.embedModel, createdAt=excluded.createdAt",
                (doc.get("id"), doc.get("sourceType"), doc.get("sourceId"),
                 doc.get("chunkIndex", 0), doc.get("content", ""), doc.get("embedding"),
                 doc.get("dim", 0), doc.get("embedModel", ""), doc.get("createdAt", int(time.time() * 1000))))
            self.conn.commit()

    def list_kb_docs(self, source_type=None):
        with self._lock:
            if source_type:
                rows = self.conn.execute(
                    "SELECT * FROM kb_docs WHERE sourceType=? ORDER BY sourceId,chunkIndex",
                    (source_type,)).fetchall()
            else:
                rows = self.conn.execute(
                    "SELECT * FROM kb_docs ORDER BY sourceType,sourceId,chunkIndex").fetchall()
        return [dict(r) for r in rows]

    def delete_kb_doc(self, did):
        with self._lock:
            self.conn.execute("DELETE FROM kb_docs WHERE id=?", (did,))
            self.conn.commit()

    def delete_kb_source(self, source_type, source_id):
        with self._lock:
            self.conn.execute(
                "DELETE FROM kb_docs WHERE sourceType=? AND sourceId=?",
                (source_type, source_id))
            self.conn.commit()

    def clear_kb(self):
        with self._lock:
            self.conn.execute("DELETE FROM kb_docs")
            self.conn.commit()

    def kb_count(self):
        with self._lock:
            row = self.conn.execute(
                "SELECT COUNT(*) c, COUNT(embedding) e FROM kb_docs").fetchone()
        return {"chunks": row["c"], "embedded": row["e"]}

    def get_kb_meta(self, key, default=None):
        with self._lock:
            row = self.conn.execute(
                "SELECT value FROM kb_meta WHERE key=?", (key,)).fetchone()
        if not row:
            return default
        try:
            return json.loads(row["value"])
        except Exception:
            return row["value"]

    def set_kb_meta(self, key, value):
        v = json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value
        with self._lock:
            self.conn.execute(
                "INSERT INTO kb_meta (key,value) VALUES (?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, v))
            self.conn.commit()

    # 备份恢复用：AI 表批量读写
    def list_ai_tables_raw(self):
        """备份恢复用：返回 AI 四张表的原始行字典。"""
        out = {}
        with self._lock:
            for name in ("ai_usage", "ai_cache", "kb_docs", "kb_meta"):
                try:
                    out[name] = [dict(r) for r in self.conn.execute("SELECT * FROM %s" % name).fetchall()]
                except Exception:
                    out[name] = []
        return out

    def restore_ai_tables(self, data, clear=False):
        """恢复 AI 表；clear=True 时先清空（replace 模式）。"""
        with self._lock:
            if clear:
                for name in ("ai_usage", "ai_cache", "kb_docs", "kb_meta"):
                    self.conn.execute("DELETE FROM %s" % name)
            for name, cols in (
                ("ai_usage", ("id", "ts", "userId", "username", "feature", "provider", "model", "inTok", "outTok", "ok", "err")),
                ("ai_cache", ("hash", "feature", "result", "createdAt")),
                ("kb_docs", ("id", "sourceType", "sourceId", "chunkIndex", "content", "embedding", "dim", "embedModel", "createdAt")),
                ("kb_meta", ("key", "value")),
            ):
                rows = (data or {}).get(name, []) or []
                for r in rows:
                    vals = [r.get(c) for c in cols]
                    ph = ",".join("?" for _ in cols)
                    self.conn.execute(
                        "INSERT OR REPLACE INTO %s (%s) VALUES (%s)" % (name, ",".join(cols), ph), vals)
            self.conn.commit()
        return sum(len((data or {}).get(n, []) or []) for n in ("ai_usage", "ai_cache", "kb_docs", "kb_meta"))
