"""AI 模型网关：统一 chat() / embed() 接口，屏蔽云端 / 本地 Ollama 差异。

设计原则：
- 所有 AI 功能只依赖本模块，不直接调任何厂商 SDK，避免被单一 provider 绑定。
- 配置来自 store 的 aiConfig（API Key 只存后端，绝不下发前端）。
- 集中处理超时、重试、token 统计、错误归一化。
- httpx 缺失时降级用标准库 urllib，保证系统无额外依赖也能启动。
"""
import hashlib
import json
import time
import urllib.request
import urllib.error

try:
    import httpx
    _HAS_HTTPX = True
except Exception:
    httpx = None
    _HAS_HTTPX = False

# 云端 provider 的 OpenAI 兼容端点默认值
CLOUD_ENDPOINTS = {
    "deepseek": "https://api.deepseek.com/v1/chat/completions",
    "qwen": "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
    "hunyuan": "https://api.hunyuan.cloud.tencent.com/v1/chat/completions",
    "openai": "https://api.openai.com/v1/chat/completions",
}
CLOUD_EMBED_ENDPOINTS = {
    "qwen": "https://dashscope.aliyuncs.com/compatible-mode/v1/embeddings",
    "openai": "https://api.openai.com/v1/embeddings",
    "deepseek": "",  # deepseek 无 embedding 接口
    "hunyuan": "",
}


class GatewayResult:
    """归一化的调用结果，成功/失败都带统一字段。"""
    def __init__(self, ok, text="", in_tok=0, out_tok=0, err="", model="", provider="", vectors=None, dim=0):
        self.ok = ok
        self.text = text
        self.inTok = in_tok
        self.outTok = out_tok
        self.err = err
        self.model = model
        self.provider = provider
        self.vectors = vectors or []
        self.dim = dim

    def as_dict(self):
        d = {"ok": self.ok, "text": self.text, "inTok": self.inTok, "outTok": self.outTok,
             "err": self.err, "model": self.model, "provider": self.provider}
        if self.vectors is not None:
            d["dim"] = self.dim
        return d


def _post_json(url, headers, payload, timeout):
    """统一 POST JSON，返回 (status, dict)；httpx 优先，urllib 兜底。"""
    if _HAS_HTTPX:
        try:
            with httpx.Client(timeout=timeout) as client:
                r = client.post(url, headers=headers, json=payload)
                try:
                    body = r.json()
                except Exception:
                    body = {"raw": r.text}
                return r.status_code, body
        except Exception as e:
            return 0, {"error": str(e)}
    # urllib 兜底
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            return resp.status, body
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode("utf-8"))
        except Exception:
            body = {"error": str(e)}
        return e.code, body
    except Exception as e:
        return 0, {"error": str(e)}


def _tokens_from(usage):
    if not isinstance(usage, dict):
        return 0, 0
    return (usage.get("prompt_tokens") or usage.get("input_tokens") or 0,
            usage.get("completion_tokens") or usage.get("output_tokens") or 0)


def _err_msg(status, body):
    if isinstance(body, dict):
        err = body.get("error")
        if isinstance(err, dict):
            return str(err.get("message") or err.get("code") or err)[:300]
        if err:
            return str(err)[:300]
        if body.get("raw"):
            return str(body["raw"])[:300]
    return "HTTP %s" % status if status else "网络错误"


def chat(config, messages, temperature=None, max_tokens=None, timeout=None):
    """统一对话接口。

    config: store 的 aiConfig dict
    messages: [{"role": "system"|"user"|"assistant", "content": "..."}]
    返回 GatewayResult。
    """
    provider = config.get("provider", "cloud")
    timeout = timeout or config.get("timeout", 40)
    model = ""
    if provider == "ollama":
        base = (config.get("ollamaBase") or "http://127.0.0.1:11434").rstrip("/")
        url = base + "/v1/chat/completions"
        model = config.get("ollamaChatModel") or "qwen2.5:7b"
        headers = {"Content-Type": "application/json"}
        payload = {
            "model": model, "messages": messages, "stream": False,
            "temperature": temperature if temperature is not None else config.get("temperature", 0.5),
            "max_tokens": max_tokens or config.get("maxTokens", 1500),
        }
        status, body = _post_json(url, headers, payload, timeout)
        if status != 200:
            return GatewayResult(False, err=_err_msg(status, body), model=model, provider=provider)
        try:
            text = body["choices"][0]["message"]["content"]
        except Exception:
            return GatewayResult(False, err="响应格式异常", model=model, provider=provider)
        itok, otok = _tokens_from(body.get("usage"))
        return GatewayResult(True, text=text, in_tok=itok, out_tok=otok,
                             model=model, provider=provider)

    # 云端（OpenAI 兼容）
    cp = config.get("cloudProvider", "deepseek")
    url = (config.get("apiBase") or "").strip() or CLOUD_ENDPOINTS.get(cp, CLOUD_ENDPOINTS["deepseek"])
    model = config.get("chatModel") or "deepseek-chat"
    api_key = config.get("apiKey", "")
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    payload = {
        "model": model, "messages": messages, "stream": False,
        "temperature": temperature if temperature is not None else config.get("temperature", 0.5),
        "max_tokens": max_tokens or config.get("maxTokens", 1500),
    }
    status, body = _post_json(url, headers, payload, timeout)
    if status != 200:
        return GatewayResult(False, err=_err_msg(status, body), model=model, provider=cp)
    try:
        text = body["choices"][0]["message"]["content"]
    except Exception:
        return GatewayResult(False, err="响应格式异常", model=model, provider=cp)
    itok, otok = _tokens_from(body.get("usage"))
    return GatewayResult(True, text=text, in_tok=itok, out_tok=otok, model=model, provider=cp)


def embed(config, texts, timeout=None):
    """统一向量接口。texts: [str]。返回 GatewayResult，vectors 为 list[list[float]]。"""
    provider = config.get("embedProvider", config.get("provider", "cloud"))
    timeout = timeout or config.get("timeout", 40)
    if isinstance(texts, str):
        texts = [texts]

    if provider == "ollama":
        base = (config.get("ollamaBase") or "http://127.0.0.1:11434").rstrip("/")
        url = base + "/api/embed"
        model = config.get("ollamaEmbedModel") or "nomic-embed-text"
        status, body = _post_json(url, {"Content-Type": "application/json"},
                                  {"model": model, "input": texts}, timeout)
        if status != 200:
            return GatewayResult(False, err=_err_msg(status, body), model=model, provider=provider)
        try:
            vecs = body["embeddings"]
            dim = len(vecs[0]) if vecs else 0
            return GatewayResult(True, vectors=vecs, dim=dim, model=model, provider=provider)
        except Exception:
            return GatewayResult(False, err="向量响应格式异常", model=model, provider=provider)

    # 云端 embedding（OpenAI 兼容）
    cp = config.get("cloudProvider", "deepseek")
    # O3：与 chat() 一致地支持自定义 apiBase —— 优先 embedApiBase，
    # 否则从 chat 的 apiBase 派生 /embeddings 端点（自建 OpenAI 兼容网关也能用）
    embed_base = (config.get("embedApiBase") or "").strip()
    if not embed_base:
        api_base = (config.get("apiBase") or "").strip().rstrip("/")
        if api_base:
            if api_base.endswith("/chat/completions"):
                embed_base = api_base[:-len("/chat/completions")] + "/embeddings"
            elif api_base.endswith("/embeddings"):
                embed_base = api_base
            else:
                embed_base = api_base + "/embeddings"
    url = embed_base or CLOUD_EMBED_ENDPOINTS.get(cp, "")
    if not url:
        return GatewayResult(False, err="当前云端 provider 不支持 embedding，请在 AI 设置改用 Ollama 或支持 embedding 的 provider",
                             provider=cp)
    model = config.get("embedModel") or "text-embedding-v3"
    api_key = config.get("apiKey", "")
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    status, body = _post_json(url, headers,
                              {"model": model, "input": texts}, timeout)
    if status != 200:
        return GatewayResult(False, err=_err_msg(status, body), model=model, provider=cp)
    try:
        data = sorted(body["data"], key=lambda x: x.get("index", 0))
        vecs = [d["embedding"] for d in data]
        dim = len(vecs[0]) if vecs else 0
        itok, _ = _tokens_from(body.get("usage"))
        return GatewayResult(True, vectors=vecs, dim=dim, in_tok=itok, model=model, provider=cp)
    except Exception:
        return GatewayResult(False, err="向量响应格式异常", model=model, provider=cp)


def check_config(config):
    """连通性自检：按当前配置发一条极短请求，返回结果说明。"""
    if not config.get("enabled"):
        return {"ok": False, "msg": "AI 功能未启用"}
    r = chat(config, [{"role": "user", "content": " reply with OK only"}],
             max_tokens=8, timeout=min(config.get("timeout", 40), 20))
    if r.ok:
        return {"ok": True, "msg": "连接成功：%s / %s" % (r.provider, r.model)}
    return {"ok": False, "msg": r.err}


def input_hash(feature, text):
    """缓存键：feature + 归一化输入，避免同义空格造成缓存失效。"""
    norm = " ".join(str(text or "").split())
    return hashlib.sha256((feature + "|" + norm).encode("utf-8")).hexdigest()
