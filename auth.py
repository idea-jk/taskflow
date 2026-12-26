import base64
import hashlib
import hmac
import json
import re
import secrets
import time

COOKIE_NAME = "tf_token"
TOKEN_TTL = 7 * 24 * 3600  # 7 天

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
ALPHA_RE = re.compile(r"^[A-Za-z]+$")

# 特殊字符集合（用 chr(96) 表示反引号，避免 shell 误解析）
SPECIAL_CHARS = "!@#$%^&*()_+=-[]{};:'\",.<>/?\\" + chr(96) + "~"


def new_id():
    return secrets.token_hex(6)


def get_secret(store):
    s = store.get_setting("jwt_secret")
    if not s:
        s = secrets.token_hex(32)
        store.set_setting("jwt_secret", s)
    return s


def new_salt():
    return secrets.token_hex(16)


def hash_password(pwd, salt):
    return hashlib.pbkdf2_hmac("sha256", pwd.encode("utf-8"),
                               salt.encode("utf-8"), 120000).hex()


def verify_password(pwd, salt, pwd_hash):
    return hmac.compare_digest(hash_password(pwd, salt), pwd_hash)


def validate_username(name):
    """账户名：邮箱，或纯英文字母（不含数字/空格/特殊字符）。"""
    if not name:
        return False, "账户名不能为空"
    if len(name) > 64:
        return False, "账户名过长"
    if EMAIL_RE.match(name) or ALPHA_RE.match(name):
        return True, ""
    return False, "账户名需为邮箱，或纯英文字母（不含数字、空格与特殊字符）"


def validate_password(pwd):
    """密码：至少 8 位且包含至少一个特殊字符（遵循原始需求，不强制大小写+数字）。"""
    if not pwd or len(pwd) < 8:
        return False, "密码至少 8 位"
    if not any(c in SPECIAL_CHARS for c in pwd):
        return False, "密码必须包含至少一个特殊字符"
    return True, ""


def _b64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _b64url_decode(s):
    pad = "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode(s + pad)


def make_token(user, secret, sid=None, ttl=TOKEN_TTL):
    header = {"alg": "HS256", "typ": "JWT"}
    now = int(time.time())
    payload = {
        "sub": user["id"],
        "role": user.get("role", "member"),
        "sid": sid or "",
        "iat": now,
        "exp": now + ttl,
    }
    seg = _b64url(json.dumps(header, separators=(",", ":")).encode()) + "." + \
        _b64url(json.dumps(payload, separators=(",", ":")).encode())
    sig = hmac.new(secret.encode(), seg.encode(), hashlib.sha256).digest()
    return seg + "." + _b64url(sig)


def decode_token(token, secret):
    try:
        seg, sig = token.rsplit(".", 1)
        expect = _b64url(hmac.new(secret.encode(), seg.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expect):
            return None
        payload = json.loads(_b64url_decode(seg.split(".")[1]))
        if payload.get("exp", 0) < time.time():
            return None
        return payload
    except Exception:
        return None


def is_email(name):
    return bool(EMAIL_RE.match(name or ""))
