# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 打包配置：源码 app/main.py -> 单文件二进制 taskflow
# 说明：web/ 前端静态资源内嵌进二进制（datas），真正单文件运行，拷走 taskflow 一个文件即可。
#       data/ 数据目录不打包，运行时在 conf/conf.toml 指定位置自动生成（默认与二进制同目录 data/）。
#       app/main.py 已适配 sys.frozen / _MEIPASS 路径定位；若同目录另有外置 web/ 也会优先按搜索顺序加载。
import os
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = []
for mod in ("uvicorn", "fastapi", "openpyxl", "httpx", "numpy", "starlette", "anyio"):
    hiddenimports += collect_submodules(mod)
# uvicorn[standard] 的可选加速组件（缺失时 uvicorn 自动降级，不影响启动）
hiddenimports += [
    "uvicorn.logging", "uvicorn.loops", "uvicorn.loops.auto",
    "uvicorn.protocols", "uvicorn.protocols.http", "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets", "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan", "uvicorn.lifespan.on",
]

# 本 spec 位于 scripts/，项目根目录为其上一级；所有资源路径均由 SPECPATH 锚定，
# 避免相对路径被 PyInstaller 误解析为 scripts/web。
ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
APP_DIR = os.path.join(ROOT, "app")
WEB_DIR = os.path.join(ROOT, "web")

a = Analysis(
    [os.path.join(APP_DIR, "main.py")],
    pathex=[APP_DIR],
    binaries=[],
    datas=[(WEB_DIR, "web")],  # 内嵌前端：_MEIPASS/web/ 下含 index.html、static/style.css、static/app.js
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "pytest"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="taskflow",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
