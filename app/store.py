"""本机持久化：配置与壁纸库（JSON + 本地文件，不联网）。"""
from __future__ import annotations

import json
import os
import shutil
import time
import uuid
from pathlib import Path
from typing import Any, Optional

from . import thumbs

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
GIF_EXTS = {".gif"}
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi", ".wmv"}
SUPPORTED_EXTS = IMAGE_EXTS | GIF_EXTS | VIDEO_EXTS
IMPORT_FILTER = (
    "壁纸文件 (*.jpg *.jpeg *.png *.bmp *.webp *.gif *.mp4 *.mov *.m4v *.webm *.mkv *.avi *.wmv);;"
    "图片 (*.jpg *.jpeg *.png *.bmp *.webp);;动态壁纸 (*.gif *.mp4 *.mov *.m4v *.webm *.mkv *.avi *.wmv)"
)

DEFAULT_MODES = {
    "pause_on_fullscreen": True,
    "pause_on_lock": True,
    "power_saver": False,
    "silent": False,
}

DEFAULT_CONFIG: dict[str, Any] = {
    "version": 1,
    "current": None,
    "dynamic_paused": False,
    "modes": dict(DEFAULT_MODES),
    "window": {"w": 1220, "h": 790},
    "first_run_done": False,
    "theme": "auto",
}


def _atomic_write_json(path: Path, data: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.flush()
        try:
            os.fsync(f.fileno())
        except OSError:
            pass
    os.replace(tmp, path)


class Config:
    def __init__(self, root: Path):
        self.path = root / "config.json"
        data = json.loads(json.dumps(DEFAULT_CONFIG))
        if self.path.exists():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    data.update({k: v for k, v in raw.items() if k != "modes"})
                    modes = dict(DEFAULT_MODES)
                    if isinstance(raw.get("modes"), dict):
                        for key in DEFAULT_MODES:
                            if key in raw["modes"]:
                                modes[key] = bool(raw["modes"][key])
                    data["modes"] = modes
                    win = raw.get("window") or {}
                    if isinstance(win, dict):
                        data["window"] = {
                            "w": int(win.get("w", 1220)),
                            "h": int(win.get("h", 790)),
                        }
            except Exception:
                pass
        self.data = data

    def save(self) -> None:
        _atomic_write_json(self.path, self.data)

    # ---- 场景模式 ----
    @property
    def modes(self) -> dict[str, bool]:
        return self.data["modes"]

    def set_mode(self, key: str, value: bool) -> None:
        self.data["modes"][key] = bool(value)
        self.save()

    @property
    def silent(self) -> bool:
        return bool(self.data["modes"].get("silent", False))

    # ---- 当前壁纸 / 暂停 ----
    @property
    def current_id(self) -> Optional[str]:
        return self.data.get("current")

    def set_current(self, wid: Optional[str]) -> None:
        if self.data.get("current") != wid:
            self.data["current"] = wid
            self.save()

    @property
    def dynamic_paused(self) -> bool:
        return bool(self.data.get("dynamic_paused", False))

    def set_dynamic_paused(self, paused: bool) -> None:
        self.data["dynamic_paused"] = bool(paused)
        self.save()

    # ---- 外观主题（light / dark / auto）----
    @property
    def theme_mode(self) -> str:
        mode = self.data.get("theme", "auto")
        return mode if mode in ("auto", "light", "dark") else "auto"

    def set_theme(self, mode: str) -> None:
        mode = mode if mode in ("auto", "light", "dark") else "auto"
        if self.data.get("theme") != mode:
            self.data["theme"] = mode
            self.save()

    # ---- 首次运行 ----
    @property
    def first_run_done(self) -> bool:
        return bool(self.data.get("first_run_done", False))

    def mark_first_run_done(self) -> None:
        self.data["first_run_done"] = True
        self.save()

    # ---- 窗口尺寸 ----
    def window_size(self) -> tuple[int, int]:
        w = self.data.get("window", {})
        return int(w.get("w", 1220)), int(w.get("h", 790))

    def set_window_size(self, width: int, height: int) -> None:
        self.data["window"] = {"w": int(width), "h": int(height)}
        self.save()


def prepare_file(root: Path, src: Path, category: str = "", title: Optional[str] = None) -> tuple[Optional[dict], Optional[str]]:
    """导入的耗时部分：校验、复制文件、生成封面/尺寸、必要时预生成 JPG 缓存。

    只做文件与图片处理，不改内存里的壁纸库，可安全地放在后台线程执行。
    """
    src = Path(src)
    if not src.is_file():
        return None, "文件不存在"
    ext = src.suffix.lower()
    if ext in GIF_EXTS:
        kind, fmt = "dynamic", "gif"
    elif ext in VIDEO_EXTS:
        kind, fmt = "dynamic", "video"
    elif ext in IMAGE_EXTS:
        kind, fmt = "static", "image"
    else:
        return None, f"不支持的格式：{ext or '未知'}"

    wid = uuid.uuid4().hex[:12]
    dest_rel = f"wallpapers/{wid}{ext}"
    dest = root / dest_rel
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        # 大文件（视频）分块复制，避免一次性占用大量内存
        with open(src, "rb") as fsrc, open(dest, "wb") as fdst:
            shutil.copyfileobj(fsrc, fdst, 1024 * 1024)
        try:
            shutil.copystat(src, dest)
        except OSError:
            pass
        size = dest.stat().st_size
    except OSError as exc:
        try:
            if dest.exists():
                dest.unlink()
        except OSError:
            pass
        return None, f"复制失败：{exc}"

    entry: dict[str, Any] = {
        "id": wid,
        "title": ((title or src.stem or "未命名").strip())[:60],
        "kind": kind,
        "format": fmt,
        "file": dest_rel,
        "thumb": f"thumbs/{wid}.jpg",
        "added_at": int(time.time()),
        "source_name": src.name,
        "category": (category or "").strip(),
        "width": 0,
        "height": 0,
        "size": size,
    }
    thumb_abs = root / entry["thumb"]
    if fmt == "video":
        thumbs.make_video_placeholder(thumb_abs, seed=int(wid[:4], 16) % 4)
    else:
        ok, w, h = thumbs.make_image_thumb_and_size(dest, thumb_abs)
        if ok:
            entry["width"], entry["height"] = w, h
        else:
            thumbs.make_video_placeholder(thumb_abs, seed=int(wid[:4], 16) % 4)
    # WebP 等 Windows 桌面不能直接显示的格式，导入时就把 JPG 缓存准备好
    if fmt == "image" and ext == ".webp":
        thumbs.convert_to_jpg(dest, root / "cache" / f"static-{wid}.jpg")
    return entry, None


class Library:
    """壁纸库：所有文件都复制进软件自己的目录，重启不丢。"""

    def __init__(self, root: Path):
        self.root = root
        self.path = root / "library.json"
        self.wallpapers: list[dict] = []
        self.categories: list[str] = []
        self._load()

    # ---- 读取与保存 ----
    def _load(self) -> None:
        raw: dict[str, Any] = {}
        if self.path.exists():
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    raw = loaded
            except Exception:
                raw = {}
        entries: list[dict] = []
        for e in raw.get("wallpapers", []):
            if not isinstance(e, dict) or not e.get("id") or not e.get("file"):
                continue
            if not self.abs(str(e["file"])).is_file():
                continue
            e.setdefault("title", "未命名")
            e.setdefault("kind", "static")
            e.setdefault("format", "image")
            e.setdefault("category", "")
            e.setdefault("source_name", "")
            e.setdefault("width", 0)
            e.setdefault("height", 0)
            e.setdefault("size", 0)
            e.setdefault("added_at", int(time.time()))
            entries.append(e)
        cats = raw.get("categories", [])
        self.categories = [c for c in cats if isinstance(c, str) and c.strip()]
        for e in entries:
            c = e.get("category") or ""
            if c and c not in self.categories:
                self.categories.append(c)
        self.wallpapers = entries

    def save(self) -> None:
        _atomic_write_json(
            self.path,
            {"wallpapers": self.wallpapers, "categories": self.categories},
        )

    # ---- 路径 ----
    def abs(self, rel: str) -> Path:
        return self.root / rel

    def file_path(self, entry: dict) -> Path:
        return self.abs(entry["file"])

    def thumb_path(self, entry: dict) -> Path:
        return self.abs(entry.get("thumb") or f"thumbs/{entry['id']}.jpg")

    def fallback_path(self, wid: str) -> Path:
        return self.root / "fallback" / f"{wid}.jpg"

    # ---- 查询 ----
    def get(self, wid: Optional[str]) -> Optional[dict]:
        if not wid:
            return None
        for e in self.wallpapers:
            if e["id"] == wid:
                return e
        return None

    def count(self) -> int:
        return len(self.wallpapers)

    # ---- 导入 ----
    def add_prepared(self, entry: dict, save: bool = True) -> dict:
        """把后台准备好的条目登记进壁纸库（只在主线程调用）。"""
        cat = (entry.get("category") or "").strip()
        if cat and cat not in self.categories:
            self.categories.append(cat)
        entry["category"] = cat
        self.wallpapers.append(entry)
        if save:
            self.save()
        return entry

    def add_file(self, src: Path, category: str = "", title: Optional[str] = None) -> tuple[Optional[dict], Optional[str]]:
        entry, err = prepare_file(self.root, src, category, title)
        if entry is None:
            return None, err
        return self.add_prepared(entry), None

    # ---- 删除（只删库内副本，不动用户原文件） ----
    def remove(self, wid: str) -> Optional[dict]:
        entry = self.get(wid)
        if not entry:
            return None
        self.wallpapers = [e for e in self.wallpapers if e["id"] != wid]
        for p in (
            self.file_path(entry),
            self.thumb_path(entry),
            self.fallback_path(wid),
            self.root / "cache" / f"static-{wid}.jpg",
        ):
            try:
                if p.exists():
                    p.unlink()
            except OSError:
                pass
        self.save()
        return entry

    # ---- 分类 ----
    def add_category(self, name: str) -> bool:
        name = (name or "").strip()
        if not name or name in self.categories:
            return False
        self.categories.append(name)
        self.save()
        return True

    def rename_category(self, old: str, new: str) -> bool:
        new = (new or "").strip()
        if not new or new == old or new in self.categories or old not in self.categories:
            return False
        self.categories[self.categories.index(old)] = new
        for e in self.wallpapers:
            if e.get("category") == old:
                e["category"] = new
        self.save()
        return True

    def remove_category(self, name: str) -> bool:
        if name not in self.categories:
            return False
        self.categories.remove(name)
        for e in self.wallpapers:
            if e.get("category") == name:
                e["category"] = ""
        self.save()
        return True

    def set_category(self, wid: str, category: str) -> bool:
        entry = self.get(wid)
        if not entry:
            return False
        category = (category or "").strip()
        if category and category not in self.categories:
            self.categories.append(category)
        entry["category"] = category
        self.save()
        return True

    def category_count(self, name: str) -> int:
        return sum(1 for e in self.wallpapers if e.get("category") == name)
