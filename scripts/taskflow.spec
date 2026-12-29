# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 打包配置：源码 app/main.py -> onedir 目录版（dist/taskflow/）
# 说明：onedir 模式下 bootloader 直接运行同目录的主程序，systemd 下只显示 1 条进程，
#       且无需每次启动解压到 /tmp，启动更快、内存略低。
#       web/ 前端静态资源内嵌进 _internal/web（datas），拷走整个 taskflow/ 目录即可运行。
#       data/ 数据目录不打包，运行时在 conf/conf.toml 指定位置自动生成（默认与可执行文件同目录 data/）。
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
    [],
    exclude_binaries=True,   # onedir：二进制与依赖分离，不放进 EXE
    name="taskflow",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

# onedir：把依赖库、前端静态资源与可执行文件一起收集到 dist/taskflow/
# 布局：dist/taskflow/taskflow + dist/taskflow/_internal/（依赖与 web）
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="taskflow",
)
