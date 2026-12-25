"""应用内使用的路径与常量。"""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "壁语"
APP_ID = "WallpaperStudio"
APP_VERSION = "1.0.0"


def app_root() -> Path:
    """源码运行时的项目根目录；打包后为 exe 所在目录。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def resource_dir() -> Path:
    """只读资源（图标、示例壁纸）所在目录。"""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base)
    return app_root()


def data_dir() -> Path:
    """所有可变数据放在本机 LocalAppData 下。

    设置环境变量 WALLPAPER_STUDIO_DATA 可指向别的目录（自测时用来隔离真实数据）。
    """
    override = os.environ.get("WALLPAPER_STUDIO_DATA")
    if override:
        root = Path(override)
    else:
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        root = Path(base) / APP_ID
    for sub in ("", "wallpapers", "thumbs", "fallback", "cache", "logs"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    return root


def samples_dir() -> Path:
    return resource_dir() / "app" / "samples"


def asset_path(name: str) -> Path:
    return resource_dir() / "assets" / name
