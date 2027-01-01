import datetime
import gzip
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import time

MAGIC = b"TFBK0002"  # 备份包魔数 + 版本
DEFAULT_KEEP_DAYS = 7
DEFAULT_BACKUP_TIME = "02:00"


def _now():
    return int(time.time() * 1000)


def ensure_dir(backup_dir):
    os.makedirs(backup_dir, exist_ok=True)
    return backup_dir


def _default_config():
    return {
        "autoBackup": False,
        "backupTime": DEFAULT_BACKUP_TIME,
        "keepDays": DEFAULT_KEEP_DAYS,
        "lastAutoDate": "",
    }


def get_config(store):
    cfg = store.get_setting("backupConfig")
    base = _default_config()
    if isinstance(cfg, dict):
        base.update(cfg)
    return base


def set_config(store, cfg):
    cur = get_config(store)
    for k in ("autoBackup", "backupTime", "keepDays"):
        if k in cfg:
            cur[k] = cfg[k]
    store.set_setting("backupConfig", cur)
    return cur


def _build_meta(store, conn):
    """从快照连接统计元数据。"""
    def count(table):
        try:
            return conn.execute("SELECT COUNT(*) FROM %s" % table).fetchone()[0]
        except Exception:
            return 0
    return {
        "requirements": count("requirements"),
        "tasks": count("tasks"),
        "issues": count("issues"),
        "files": count("files"),
        "users": count("users"),
        "dict": count("dict"),
        "permissions": count("permissions"),
        "settings": count("settings"),
        "ai_usage": count("ai_usage"),
        "ai_cache": count("ai_cache"),
        "kb_docs": count("kb_docs"),
        "kb_meta": count("kb_meta"),
    }


def create_snapshot(store, backup_dir, label="manual"):
    """用 SQLite VACUUM INTO 生成一致性快照，连同附件打包为 gzip 备份包。"""
    ensure_dir(backup_dir)
    ts = int(time.time())
    stamp = datetime.datetime.fromtimestamp(ts).strftime("%Y%m%d_%H%M%S")
    fname = "TaskFlow_%s_%s.tfbak" % (label, stamp)
    fpath = os.path.join(backup_dir, fname)

    tmpdir = tempfile.mkdtemp(prefix="tfbackup_")
    try:
        snap_db = os.path.join(tmpdir, "data.db")
        # VACUUM INTO 保证事务一致性，不锁死主库写入过久
        with store._lock:
            store.conn.execute("VACUUM INTO '%s'" % snap_db.replace("'", "''"))
        sconn = sqlite3.connect(snap_db)
        sconn.row_factory = sqlite3.Row
        meta = _build_meta(store, sconn)
        sconn.close()

        # 附件
        up_snap = os.path.join(tmpdir, "uploads")
        os.makedirs(up_snap, exist_ok=True)
        if os.path.isdir(store.upload_dir):
            for name in os.listdir(store.upload_dir):
                src = os.path.join(store.upload_dir, name)
                if os.path.isfile(src):
                    shutil.copy2(src, os.path.join(up_snap, name))

        payload = {
            "magic": "TFBK",
            "version": 2,
            "createdAt": _now(),
            "label": label,
            "meta": meta,
        }
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")

        import tarfile
        # 先把快照 db 与附件打成 tar 字节
        import io
        tar_buf = io.BytesIO()
        with tarfile.open(fileobj=tar_buf, mode="w") as tf:
            tf.add(snap_db, arcname="data.db")
            tf.add(up_snap, arcname="uploads")
        tar_bytes = tar_buf.getvalue()

        with open(fpath, "wb") as f:
            f.write(MAGIC)
            f.write(gzip.compress(raw))
            f.write(b"\x00\x00UPLD")
            f.write(tar_bytes)
            f.write(MAGIC[::-1])

        # 完整性校验
        verify_result = verify_snapshot(fpath, store.upload_dir, dry=True)
        size = os.path.getsize(fpath)
        record = {
            "id": fname, "name": fname, "createdAt": _now(),
            "size": size, "label": label, "meta": meta,
            "verified": verify_result.get("ok", False),
            "sha256": _sha256(fpath),
        }
        return record
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def quick_check(path):
    """O5 列表页快检：只验魔数、尾标识、分隔符与 gzip 元数据段，
    不解压 tar、不做 PRAGMA integrity_check，避免备份多时列表接口卡顿。
    深度完整性校验仍由 verify_snapshot 提供（前端「校验」按钮调用）。
    """
    try:
        with open(path, "rb") as f:
            head = f.read(len(MAGIC))
            f.seek(-len(MAGIC[::-1]), os.SEEK_END)
            tail = f.read()
            f.seek(len(MAGIC))  # 跳过头部 MAGIC，从 gzip 元数据段起点读取
            chunk = f.read(65536)
        if head != MAGIC or tail != MAGIC[::-1]:
            return False
        gz_end = chunk.find(b"\x00\x00UPLD")
        if gz_end < 0:
            return False
        payload = json.loads(gzip.decompress(chunk[:gz_end]).decode("utf-8"))
        return payload.get("magic") == "TFBK"
    except Exception:
        return False


def _check_tar_members(tf, base_dir=None):
    """S3 防 tar 路径穿越：拒绝绝对路径、.. 越界与链接成员。"""
    base = os.path.abspath(base_dir) if base_dir else None
    for m in tf.getmembers():
        name = m.name.replace("\\", "/")
        parts = name.split("/")
        if name.startswith("/") or ".." in parts or (len(parts) > 1 and parts[0] == "~"):
            raise ValueError("备份包包含非法路径成员：%s" % m.name)
        if m.issym() or m.islnk():
            raise ValueError("备份包包含链接成员，已拒绝：%s" % m.name)
        if base is not None:
            target = os.path.normpath(os.path.join(base, m.name))
            if not (target == base or target.startswith(base + os.sep)):
                raise ValueError("备份包成员路径越界：%s" % m.name)


def list_snapshots(backup_dir, store):
    """扫描备份目录，返回记录列表（快检状态；深度校验走 /api/backup/verify）。"""
    ensure_dir(backup_dir)
    items = []
    for name in sorted(os.listdir(backup_dir)):
        if not name.endswith(".tfbak"):
            continue
        path = os.path.join(backup_dir, name)
        if not os.path.isfile(path):
            continue
        items.append({
            "id": name, "name": name,
            "createdAt": int(os.path.getmtime(path) * 1000),
            "size": os.path.getsize(path),
            "verified": quick_check(path),
        })
    items.sort(key=lambda x: x["createdAt"], reverse=True)
    return items


def verify_snapshot(path, upload_dir, dry=True):
    """完整性校验：魔数、gzip/JSON 解包、元数据、附件 tar 真正解包可读、快照 db 可打开。

    修复：过去只验魔数与 gzip/JSON，tar 附件段损坏时仍显示"已校验"，恢复才失败。
    现在会实际解包 tar、校验成员 CRC，并尝试打开快照 db 做一次完整性检查。
    """
    try:
        import io
        import tarfile
        with open(path, "rb") as f:
            data = f.read()
        if not data.startswith(MAGIC):
            return {"ok": False, "error": "魔数不匹配"}
        if not data.endswith(MAGIC[::-1]):
            return {"ok": False, "error": "备份尾标识缺失（文件可能被截断）"}
        body = data[len(MAGIC):-len(MAGIC[::-1])]
        gz_end = body.find(b"\x00\x00UPLD")
        if gz_end < 0:
            return {"ok": False, "error": "备份结构损坏"}
        raw = gzip.decompress(body[:gz_end])
        payload = json.loads(raw.decode("utf-8"))
        if payload.get("magic") != "TFBK":
            return {"ok": False, "error": "负载标识错误"}
        # 真正解包 tar 并校验内容（含 CRC），确认 data.db 存在且完好
        tar_bytes = body[gz_end + 6:]
        with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:*") as tf:
            _check_tar_members(tf)  # S3：校验成员路径，拒绝穿越/链接
            members = tf.getmembers()
            names = [m.name for m in members]
            db_member = next((m for m in members
                              if m.isfile() and os.path.basename(m.name) == "data.db"), None)
            if not db_member:
                return {"ok": False, "error": "备份缺少 data.db 快照"}
            # 读取快照 db 到内存并做 integrity_check
            fh = tf.extractfile(db_member)
            if not fh:
                return {"ok": False, "error": "快照 db 无法读取"}
            db_bytes = fh.read()
            tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
            try:
                tmp.write(db_bytes)
                tmp.close()
                c = sqlite3.connect(tmp.name)
                try:
                    chk = c.execute("PRAGMA integrity_check").fetchone()
                    if not chk or chk[0] != "ok":
                        return {"ok": False, "error": "快照 db 完整性检查失败"}
                finally:
                    c.close()
            finally:
                try:
                    os.unlink(tmp.name)
                except OSError:
                    pass
        return {"ok": True, "meta": payload.get("meta", {}),
                "createdAt": payload.get("createdAt", 0), "label": payload.get("label", ""),
                "entries": len(names)}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def parse_snapshot(path):
    """解析备份包，返回 (payload, uploads_dir临时路径)。调用方负责清理临时目录。"""
    with open(path, "rb") as f:
        data = f.read()
    if not data.startswith(MAGIC):
        raise ValueError("不是有效的备份包")
    body = data[len(MAGIC):]
    gz_end = body.find(b"\x00\x00UPLD")
    if gz_end < 0:
        raise ValueError("备份包结构损坏")
    payload = json.loads(gzip.decompress(body[:gz_end]).decode("utf-8"))
    tail = body[gz_end + 6:]
    if tail.endswith(MAGIC[::-1]):
        tail = tail[:-len(MAGIC[::-1])]
    tmpdir = tempfile.mkdtemp(prefix="tfrestore_")
    import tarfile
    with tarfile.open(fileobj=__import__("io").BytesIO(tail), mode="r:*") as tf:
        _check_tar_members(tf, tmpdir)  # S3：解包前逐成员校验路径，拒绝 ../ 与链接
        tf.extractall(tmpdir)
    return payload, tmpdir


def restore_snapshot(store, backup_dir, snapshot_id, mode="replace"):
    """从备份包恢复业务数据。replace 清空后写入；merge 直接合并。"""
    path = os.path.join(backup_dir, os.path.basename(snapshot_id))
    if not os.path.isfile(path):
        raise ValueError("备份文件不存在")
    payload, tmpdir = parse_snapshot(path)
    try:
        # 从备份内的 data.db 读取业务数据（若存在）
        snap_db = os.path.join(tmpdir, "data.db")
        # 备份里未单独放 data.db（VACUUM 快照在打包时以 db 文件形式加入），兼容两种
        if not os.path.isfile(snap_db):
            # 再从 tar 中查找
            for root, _, files in os.walk(tmpdir):
                for fn in files:
                    if fn.endswith(".db"):
                        snap_db = os.path.join(root, fn)
                        break
        counts = {"requirements": 0, "tasks": 0, "files": 0, "issues": 0}
        if os.path.isfile(snap_db):
            conn = sqlite3.connect(snap_db)
            conn.row_factory = sqlite3.Row
            reqs = [dict(r) for r in conn.execute("SELECT * FROM requirements").fetchall()]
            tasks = [dict(r) for r in conn.execute("SELECT * FROM tasks").fetchall()]
            file_rows = [dict(r) for r in conn.execute("SELECT * FROM files").fetchall()]
            # 问题表（老备份可能没有该表，容错为空）
            try:
                issue_rows = [dict(r) for r in conn.execute("SELECT * FROM issues").fetchall()]
            except Exception:
                issue_rows = []
            # 字典 / 权限 / 设置 / 用户 一并恢复
            try:
                dict_rows = [dict(r) for r in conn.execute("SELECT * FROM dict").fetchall()]
            except Exception:
                dict_rows = []
            try:
                perm_rows = [dict(r) for r in conn.execute("SELECT * FROM permissions").fetchall()]
            except Exception:
                perm_rows = []
            try:
                setting_rows = [dict(r) for r in conn.execute("SELECT * FROM settings").fetchall()]
            except Exception:
                setting_rows = []
            try:
                user_rows = [dict(r) for r in conn.execute("SELECT * FROM users").fetchall()]
            except Exception:
                user_rows = []
            # AI 模块表：调用记录/缓存/知识库切片/元信息
            ai_tables = {}
            for name in ("ai_usage", "ai_cache", "kb_docs", "kb_meta"):
                try:
                    ai_tables[name] = [dict(r) for r in conn.execute("SELECT * FROM %s" % name).fetchall()]
                except Exception:
                    ai_tables[name] = []
            conn.close()

            if mode == "replace":
                store.clear_all()
            for r in reqs:
                r["history"] = json.loads(r.get("history") or "[]")
                r["attachments"] = json.loads(r.get("attachments") or "[]")
                store.save_requirement(r)
                counts["requirements"] += 1
            for t in tasks:
                t["attachments"] = json.loads(t.get("attachments") or "[]")
                t["history"] = json.loads(t.get("history") or "[]")
                store.save_task(t)
                counts["tasks"] += 1
            for it in issue_rows:
                it["attachments"] = json.loads(it.get("attachments") or "[]")
                it["history"] = json.loads(it.get("history") or "[]")
                store.save_issue(it)
                counts["issues"] += 1
            # 附件
            up = os.path.join(tmpdir, "uploads")
            for fr in file_rows:
                src = os.path.join(up, fr.get("id", ""))
                if os.path.isfile(src):
                    with open(src, "rb") as fh:
                        blob = fh.read()
                    # 修复：传入快照里的 hash，保证恢复后内容寻址去重仍然有效
                    store.save_file(fr["id"], fr.get("name", fr["id"]),
                                    fr.get("size", len(blob)), fr.get("type", ""),
                                    blob, fr.get("ownerId", ""), fr.get("hash", ""))
                    counts["files"] += 1
            # 恢复字典与权限（仅当有快照数据时）
            if dict_rows:
                store.restore_dict(dict_rows)
                # 老备份里的中文需求状态字典 code 恢复后归一为英文，并补齐问题状态字典
                store._migrate_status_codes(force=True)
            if perm_rows:
                matrix = {}
                for pr in perm_rows:
                    matrix.setdefault(pr["role"], {}).setdefault(pr["module"], {})[pr["action"]] = bool(pr["allowed"])
                store.set_permissions_matrix(matrix)
            # 恢复设置与用户账号，避免 replace 模式丢失安全/外观/备份配置与账号体系
            if setting_rows:
                if mode == "replace":
                    store.clear_settings()
                store.restore_settings(setting_rows)
            if user_rows:
                if mode == "replace":
                    store.clear_users()
                store.restore_users(user_rows)
            # 恢复 AI 表（replace 模式先清空）
            if any(ai_tables.values()):
                store.restore_ai_tables(ai_tables, clear=(mode == "replace"))
        return counts
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def delete_snapshot(backup_dir, snapshot_id):
    path = os.path.join(backup_dir, os.path.basename(snapshot_id))
    if os.path.isfile(path):
        os.remove(path)
        return True
    return False


def cleanup_old(backup_dir, keep_days):
    """按保留天数清理过期备份。"""
    ensure_dir(backup_dir)
    cutoff = time.time() - max(1, int(keep_days)) * 86400
    removed = []
    for name in os.listdir(backup_dir):
        if not name.endswith(".tfbak"):
            continue
        path = os.path.join(backup_dir, name)
        if os.path.isfile(path) and os.path.getmtime(path) < cutoff:
            try:
                os.remove(path)
                removed.append(name)
            except OSError:
                pass
    return removed


def auto_backup_tick(store, backup_dir):
    """供定时器调用：到点自动备份一次，每天最多一次。"""
    cfg = get_config(store)
    if not cfg.get("autoBackup"):
        return None
    now = datetime.datetime.now()
    today = now.strftime("%Y-%m-%d")
    if cfg.get("lastAutoDate") == today:
        return None
    target = str(cfg.get("backupTime", DEFAULT_BACKUP_TIME))
    try:
        hh, mm = [int(x) for x in target.split(":")[:2]]
    except Exception:
        hh, mm = 2, 0
    if now.hour < hh or (now.hour == hh and now.minute < mm):
        return None
    rec = create_snapshot(store, backup_dir, label="auto")
    cur = get_config(store)
    cur["lastAutoDate"] = today
    store.set_setting("backupConfig", cur)
    cleanup_old(backup_dir, cur.get("keepDays", DEFAULT_KEEP_DAYS))
    return rec
