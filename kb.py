"""知识库模块：切片、embedding 写入、余弦检索、增量索引、查重。

设计：
- 需求/任务文本切片后写入 kb_docs，embedding 存 float32 BLOB。
- 用 numpy 做余弦相似度；numpy 缺失时降级纯 Python。
- kb_meta 记录 embedModel/dim，切换 embedding provider 导致维度不一致时，
  检索会给出明确提示，要求重建索引（避免"搜出来乱七八糟"的隐性故障）。
"""
import hashlib
import math
import struct
import time

try:
    import numpy as np
    _HAS_NUMPY = True
except Exception:
    np = None
    _HAS_NUMPY = False

import ai_gateway as GW

CHUNK_SIZE = 500   # 每片字符数
CHUNK_OVERLAP = 80  # 重叠字符数


def _doc_id(key):
    """B3：确定性的切片文档 ID。过去用 abs(hash(key)) 受 PYTHONHASHSEED 影响，
    进程重启或备份恢复后 ID 会变化，导致按 ID 定位/删除 kb_docs 对不上。
    """
    return hashlib.md5(str(key).encode("utf-8")).hexdigest()


def _pack(vec):
    """float 向量 -> BLOB(float32)，带 4 字节维度前缀。"""
    dim = len(vec)
    return struct.pack("<I", dim) + struct.pack("<%df" % dim, *[float(x) for x in vec])


def _unpack(blob):
    if not blob:
        return []
    try:
        dim = struct.unpack("<I", blob[:4])[0]
        return list(struct.unpack("<%df" % dim, blob[4:4 + dim * 4]))
    except Exception:
        return []


def chunk_text(text, size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    """按字符切片，带重叠，尽量在换行/句号处断开。"""
    text = (text or "").strip()
    if not text:
        return []
    if len(text) <= size:
        return [text]
    chunks = []
    start = 0
    n = len(text)
    while start < n:
        end = min(start + size, n)
        if end < n:
            # 在窗口后 1/3 里找一个断点
            window = text[start:end]
            cut = -1
            for sep in ("\n", "。", "；", ". ", " "):
                pos = window.rfind(sep, int(size * 0.6))
                if pos > cut:
                    cut = pos
            if cut > 0:
                end = start + cut + 1
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= n:
            break
        start = max(end - overlap, start + 1)
    return chunks


def _source_text(source_type, obj):
    """把需求/任务对象拼成可切片的文本。"""
    if source_type == "req":
        parts = [obj.get("title", ""), obj.get("content", ""),
                 "状态：" + str(obj.get("status", "")), "优先级：" + str(obj.get("priority", ""))]
    elif source_type == "task":
        parts = [obj.get("title", ""), obj.get("content", ""),
                 "状态：" + str(obj.get("status", "")), obj.get("completeNote", "")]
    else:
        parts = [obj.get("title", ""), obj.get("content", "")]
    return "\n".join(str(p) for p in parts if p)


def current_embed_identity(config):
    """当前 embedding 的 (provider, model) 标识。"""
    provider = config.get("embedProvider", config.get("provider", "cloud"))
    model = (config.get("ollamaEmbedModel") if provider == "ollama" else config.get("embedModel")) or ""
    return provider, model


def rebuild_index(store, config, on_progress=None):
    """全量重建索引。返回统计 dict。"""
    store.clear_kb()
    store.set_kb_meta("rebuilding", True)
    stats = {"chunks": 0, "embedded": 0, "errors": 0, "dim": 0, "model": ""}
    try:
        # 收集所有切片（管理员视角全量；调用方需保证权限校验）
        docs = []
        for stype, objs in (("req", store.list_requirements()), ("task", store.list_tasks())):
            for obj in objs:
                if obj.get("deleted"):
                    continue
                text = _source_text(stype, obj)
                for idx, chunk in enumerate(chunk_text(text)):
                    docs.append({
                        "_key": "%s|%s|%d" % (stype, obj.get("id", ""), idx),
                        "sourceType": stype, "sourceId": obj.get("id", ""),
                        "chunkIndex": idx, "content": chunk,
                    })
        stats["chunks"] = len(docs)
        prov, model = current_embed_identity(config)
        stats["model"] = model
        if not docs:
            store.set_kb_meta("embedModel", model)
            store.set_kb_meta("embedProvider", prov)
            store.set_kb_meta("dim", 0)
            store.set_kb_meta("lastIndexed", int(time.time()))
            store.set_kb_meta("dirty", False)
            return stats

        # 批量 embedding（分批，避免单次请求过大）
        BATCH = 16
        for i in range(0, len(docs), BATCH):
            batch = docs[i:i + BATCH]
            r = GW.embed(config, [d["content"] for d in batch])
            if not r.ok or not r.vectors:
                stats["errors"] += len(batch)
                if on_progress:
                    on_progress(i + len(batch), len(docs), r.err)
                continue
            dim = r.dim or (len(r.vectors[0]) if r.vectors else 0)
            stats["dim"] = dim
            for d, vec in zip(batch, r.vectors):
                d["embedding"] = _pack(vec)
                d["dim"] = dim
                d["embedModel"] = model
                d["id"] = _doc_id(d["_key"])
                store.upsert_kb_doc(d)
                stats["embedded"] += 1
            if on_progress:
                on_progress(i + len(batch), len(docs), "")
        store.set_kb_meta("embedModel", model)
        store.set_kb_meta("embedProvider", prov)
        store.set_kb_meta("dim", stats["dim"])
        store.set_kb_meta("lastIndexed", int(time.time()))
        store.set_kb_meta("dirty", False)
        return stats
    finally:
        store.set_kb_meta("rebuilding", False)


def incremental_index(store, config, source_type, source_id, obj):
    """增量更新单个对象的切片（保存需求/任务后调用）。"""
    if store.get_kb_meta("rebuilding", False):
        return
    # 先删旧切片
    store.delete_kb_source(source_type, source_id)
    prov, model = current_embed_identity(config)
    meta_model = store.get_kb_meta("embedModel", "")
    if meta_model and meta_model != model:
        store.set_kb_meta("dirty", True)
        return
    chunks = chunk_text(_source_text(source_type, obj))
    if not chunks:
        return
    r = GW.embed(config, chunks)
    if not r.ok or not r.vectors:
        store.set_kb_meta("dirty", True)
        return
    dim = r.dim or (len(r.vectors[0]) if r.vectors else 0)
    for idx, (chunk, vec) in enumerate(zip(chunks, r.vectors)):
        key = "%s|%s|%d" % (source_type, source_id, idx)
        store.upsert_kb_doc({
            "id": _doc_id(key), "sourceType": source_type, "sourceId": source_id,
            "chunkIndex": idx, "content": chunk, "embedding": _pack(vec),
            "dim": dim, "embedModel": model,
        })
    store.set_kb_meta("dirty", False)


def _cosine(a, b):
    if _HAS_NUMPY:
        va, vb = np.array(a, dtype=float), np.array(b, dtype=float)
        denom = np.linalg.norm(va) * np.linalg.norm(vb)
        if denom == 0:
            return 0.0
        return float(np.dot(va, vb) / denom)
    denom = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(x * x for x in b))
    if denom == 0:
        return 0.0
    return sum(x * y for x, y in zip(a, b)) / denom


def search(store, config, query, top_k=5, allowed_ids=None):
    """语义检索。

    allowed_ids: {"req": set(ids), "task": set(ids)}，用于数据归属隔离；
                 为 None 表示不限制（管理员全量）。
    返回 [{"sourceType","sourceId","content","score","title"}]。
    """
    prov, model = current_embed_identity(config)
    meta_model = store.get_kb_meta("embedModel", "")
    meta_dim = store.get_kb_meta("dim", 0)
    if meta_model and meta_model != model:
        return {"error": "知识库由 %s 建立，当前配置为 %s，维度可能不一致，请到 AI 设置重建索引。" % (meta_model, model)}
    docs = store.list_kb_docs()
    if not docs:
        return {"error": "知识库为空，请先在 AI 设置中重建索引。"}
    r = GW.embed(config, [query])
    if not r.ok or not r.vectors:
        return {"error": r.err}
    qvec = r.vectors[0]
    if meta_dim and len(qvec) != meta_dim:
        return {"error": "向量维度不匹配（当前 %d，索引 %d），请重建索引。" % (len(qvec), meta_dim)}

    # B5：钳制 topK 边界，避免负数（results[:-1] 返回几乎全部）或超大值拖垮检索
    try:
        top_k = max(1, min(int(top_k), 50))
    except (TypeError, ValueError):
        top_k = 5
    results = []
    for d in docs:
        if allowed_ids is not None:
            ids = allowed_ids.get(d["sourceType"], set())
            if d["sourceId"] not in ids:
                continue
        vec = _unpack(d.get("embedding"))
        if not vec:
            continue
        score = _cosine(qvec, vec)
        results.append({
            "sourceType": d["sourceType"], "sourceId": d["sourceId"],
            "content": d["content"], "score": round(score, 4),
        })
    results.sort(key=lambda x: x["score"], reverse=True)
    return {"items": results[:top_k]}


def kb_status(store, config):
    """知识库状态摘要。"""
    cnt = store.kb_count()
    prov, model = current_embed_identity(config)
    meta_model = store.get_kb_meta("embedModel", "")
    return {
        "chunks": cnt["chunks"],
        "embedded": cnt["embedded"],
        "embedModel": meta_model,
        "currentModel": model,
        "dim": store.get_kb_meta("dim", 0),
        "lastIndexed": store.get_kb_meta("lastIndexed", 0),
        "dirty": bool(store.get_kb_meta("dirty", False)),
        "rebuilding": bool(store.get_kb_meta("rebuilding", False)),
        "modelMismatch": bool(meta_model and meta_model != model),
    }
