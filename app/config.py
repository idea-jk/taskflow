import os
import tomllib
from dataclasses import dataclass


@dataclass
class Config:
    port: int = 8080
    https: bool = True
    cert_dir: str = "data/certs"
    cert_name: str = ""
    upload_dir: str = "data/uploads"
    db_path: str = "data/data.db"
    backup_dir: str = "data/backups"
    # 日志轮转：目录、单文件最大字节数、最多保留的日志文件总数（含当前文件）
    log_dir: str = "data/log"
    log_max_bytes: int = 5 * 1024 * 1024  # 默认单文件 5MB
    log_max_files: int = 6                # 默认最多 6 个日志文件（当前 + 5 个轮转备份）


def _parse_size(s) -> int:
    """解析日志大小：支持 5MB / 5M / 500KB / 500K / 1024（纯字节）等写法。"""
    s = str(s).strip().upper()
    units = {"B": 1, "K": 1024, "KB": 1024, "M": 1024 ** 2, "MB": 1024 ** 2,
             "G": 1024 ** 3, "GB": 1024 ** 3}
    for suffix in ("GB", "MB", "KB", "G", "M", "K", "B"):
        if s.endswith(suffix):
            num = s[:-len(suffix)].strip()
            try:
                return max(1, int(float(num) * units[suffix]))
            except ValueError:
                return 0
    try:
        return max(1, int(s))
    except ValueError:
        return 0


def _apply(cfg: Config, k: str, v):
    """把单个配置项写入 Config；类型容错，非法值保留默认。"""
    k = k.strip().lower()
    if k == "port":
        try:
            n = int(str(v).strip())
            if n > 0:
                cfg.port = n
        except ValueError:
            pass
    elif k == "https":
        if isinstance(v, bool):
            cfg.https = v
        else:
            cfg.https = str(v).strip().lower() in ("true", "1", "yes", "on")
    elif k == "cert_dir" and str(v).strip():
        cfg.cert_dir = str(v).strip()
    elif k == "cert_name":
        cfg.cert_name = str(v).strip()
    elif k == "upload_dir" and str(v).strip():
        cfg.upload_dir = str(v).strip()
    elif k == "db_path" and str(v).strip():
        cfg.db_path = str(v).strip()
    elif k == "backup_dir" and str(v).strip():
        cfg.backup_dir = str(v).strip()
    elif k == "log_dir" and str(v).strip():
        cfg.log_dir = str(v).strip()
    elif k == "log_max_bytes":
        n = _parse_size(v)
        if n > 0:
            cfg.log_max_bytes = n
    elif k == "log_max_files":
        try:
            n = int(str(v).strip())
            if n >= 1:
                cfg.log_max_files = n
        except ValueError:
            pass


def _load_toml(path: str, cfg: Config):
    """解析 TOML 配置（Python 3.11+ 标准库 tomllib）；支持分组，键名大小写不敏感。"""
    with open(path, "rb") as f:
        data = tomllib.load(f)

    def walk(node):
        for k, v in node.items():
            if isinstance(v, dict):
                walk(v)          # 递归展开 [server] / [log] 等分组
            else:
                _apply(cfg, k, v)

    walk(data)


def _load_plain(path: str, cfg: Config):
    """兼容旧的扁平 key = value 配置（历史 conf.ini）。"""
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or line.startswith(";"):
                continue
            if "=" not in line:
                continue
            k, v = line.split("=", 1)
            v = v.strip().strip('"').strip("'")
            _apply(cfg, k, v)


def load_config(path: str) -> Config:
    cfg = Config()
    if not os.path.exists(path):
        print(f"[config] {path} 不存在，使用默认配置")
        return cfg
    try:
        if path.lower().endswith(".toml"):
            _load_toml(path, cfg)
        else:
            _load_plain(path, cfg)
    except (OSError, ValueError, tomllib.TOMLDecodeError) as e:
        print(f"[config] 解析 {path} 失败（{e}），使用默认配置")
    return cfg
