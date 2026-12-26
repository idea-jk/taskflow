import os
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


def _parse_size(s: str) -> int:
    """解析日志大小：支持 5MB / 5M / 500KB / 500K / 1024（纯字节）等写法。"""
    s = s.strip().upper()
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


def load_config(path: str) -> Config:
    cfg = Config()
    if not os.path.exists(path):
        print(f"[config] {path} 不存在，使用默认配置")
        return cfg
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or line.startswith(";"):
                continue
            if "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip().lower()
            v = v.strip().strip('"').strip("'")
            if k == "port":
                try:
                    n = int(v)
                    if n > 0:
                        cfg.port = n
                except ValueError:
                    pass
            elif k == "https":
                cfg.https = v.lower() in ("true", "1", "yes", "on")
            elif k == "cert_dir" and v:
                cfg.cert_dir = v
            elif k == "cert_name":
                cfg.cert_name = v
            elif k == "upload_dir" and v:
                cfg.upload_dir = v
            elif k == "db_path" and v:
                cfg.db_path = v
            elif k == "backup_dir" and v:
                cfg.backup_dir = v
            elif k == "log_dir" and v:
                cfg.log_dir = v
            elif k == "log_max_bytes":
                n = _parse_size(v)
                if n > 0:
                    cfg.log_max_bytes = n
            elif k == "log_max_files":
                try:
                    n = int(v)
                    if n >= 1:
                        cfg.log_max_files = n
                except ValueError:
                    pass
    return cfg
