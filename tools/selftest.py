"""开发自测：在隔离的数据目录里驱动真实界面与引擎，逐项验证功能并输出截图。

用法：python tools/selftest.py
说明：
- 壁纸库与配置写入系统临时目录下的 WallpaperStudio_selftest（通过 WALLPAPER_STUDIO_DATA 隔离），不会动你真实的壁纸库和设置；
- 会真实切换系统桌面壁纸、临时创建/清理桌面快捷方式与开机自启注册表项，结束时恢复；
- 结束时把系统壁纸还原为真实配置里当前正在用的壁纸。
"""
from __future__ import annotations

import ctypes
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEST_ROOT = Path(tempfile.gettempdir()) / "WallpaperStudio_selftest"
os.environ["WALLPAPER_STUDIO_DATA"] = str(TEST_ROOT)
sys.path.insert(0, str(ROOT))

import numpy as np
from PIL import Image, ImageGrab
from PySide6.QtCore import QEventLoop, Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

import app.main_window as mw
from app import autostart, paths, shortcut, theme, winapi
from app.engine import DynamicEngine
from app.main import _seed_samples_if_needed, make_icon
from app.main_window import MainWindow
from app.store import Config, Library
from app.tray import AppTray

OUT = ROOT / "tools" / "preview"
OUT.mkdir(parents=True, exist_ok=True)

user32 = ctypes.windll.user32
results: list[tuple[str, bool, str]] = []


def log(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))
    print(("PASS  " if ok else "FAIL  ") + name + (f"  | {detail}" if detail else ""), flush=True)


def wait(ms: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def wait_until(cond, timeout: float = 8.0, step_ms: int = 80) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            if cond():
                return True
        except Exception:
            pass
        wait(step_ms)
    try:
        return bool(cond())
    except Exception:
        return False


def norm(p) -> str:
    return os.path.normcase(os.path.normpath(str(p)))


def is_visible(hwnd: int) -> bool:
    return bool(user32.IsWindowVisible(hwnd))


def img_diff(a: Path, b: Path) -> float:
    ia = Image.open(a).convert("RGB").resize((320, 180))
    ib = Image.open(b).convert("RGB").resize((320, 180))
    arr_a = np.asarray(ia, dtype=np.float32)
    arr_b = np.asarray(ib, dtype=np.float32)
    return float(np.abs(arr_a - arr_b).mean())


def win_d() -> None:
    user32.keybd_event(0x5B, 0, 0, 0)
    user32.keybd_event(0x44, 0, 0, 0)
    time.sleep(0.05)
    user32.keybd_event(0x44, 0, 2, 0)
    user32.keybd_event(0x5B, 0, 2, 0)


def grab_desktop(win: MainWindow, name: str) -> Path:
    """通过“显示桌面”露出真正的桌面（含图标与任务栏）后截图。"""
    win_d()
    wait(1300)
    path = OUT / name
    ImageGrab.grab().save(path)
    win_d()
    wait(900)
    return path


def restore_real_desktop() -> None:
    """把系统壁纸还原为真实用户配置里当前使用的壁纸。"""
    try:
        base = os.environ.get("LOCALAPPDATA") or ""
        real_root = Path(base) / paths.APP_ID
        if not real_root.exists():
            return
        rcfg = Config(real_root)
        rlib = Library(real_root)
        entry = rlib.get(rcfg.current_id)
        if not entry:
            return
        if entry.get("kind") == "dynamic":
            path = rlib.fallback_path(entry["id"])
        else:
            path = rlib.file_path(entry)
            if path.suffix.lower() == ".webp":
                cache = real_root / "cache" / f"static-{entry['id']}.jpg"
                if cache.is_file():
                    path = cache
        if path.is_file():
            winapi.set_wallpaper(str(path))
    except Exception:
        pass


def main() -> int:
    # 隔离测试数据目录
    if TEST_ROOT.exists():
        shutil.rmtree(TEST_ROOT, ignore_errors=True)

    autostart_was_enabled = False
    try:
        autostart_was_enabled = autostart.is_enabled()
    except Exception:
        pass
    lnk_path = shortcut.shortcut_path()
    lnk_backup = lnk_path.read_bytes() if lnk_path.is_file() else None

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    app.setFont(QFont("Microsoft YaHei UI", 10))
    icon = make_icon()
    app.setWindowIcon(icon)

    root = paths.data_dir()
    cfg = Config(root)
    cfg.set_theme("dark")  # 先以深色进入，主题切换单独测
    theme.apply(app, cfg.theme_mode)
    lib = Library(root)
    seeded_videos = _seed_samples_if_needed(lib, cfg)
    engine = DynamicEngine(lib, cfg)
    win = MainWindow(lib, cfg, engine)
    tray = AppTray(icon, win, cfg, engine, lambda: None)
    for e in seeded_videos:
        e2 = lib.get(e["id"])
        if e2:
            win.start_probe(e2)

    win.show()
    win.raise_()
    win.activateWindow()
    wait(800)
    engine.start()
    wait(600)

    def by_source(name: str):
        for e in lib.wallpapers:
            if e.get("source_name") == name:
                return e
        return None

    def state() -> str:
        return win.status_text.text()

    hwnd = int(engine.container.winId())

    # ---------- 0. 界面与示例数据 ----------
    log("示例壁纸已导入（7 张）", lib.count() == 7, f"count={lib.count()} cats={lib.categories}")
    log("示例中文标题生效", (by_source("aurora_night.jpg") or {}).get("title") == "极光夜空")
    log("托盘图标已显示", tray.isVisible())
    log("空闲时监控定时器不运行（省资源）", not engine._monitor_timer.isActive())
    log("播放器未创建音频输出（省资源）", engine.player.audioOutput() is None)
    win.grab().save(str(OUT / "ui_library.png"))

    # ---------- 1. 静态壁纸（后台设置，不阻塞界面） ----------
    static = by_source("aurora_night.jpg")
    t0 = time.perf_counter()
    win._apply_wallpaper(static["id"])
    call_ms = (time.perf_counter() - t0) * 1000
    log("静态壁纸：点击后界面立即返回（不阻塞）", call_ms < 150, f"{call_ms:.1f}ms")
    ok_set = wait_until(lambda: norm(winapi.get_wallpaper()) == norm(lib.file_path(static)), 6)
    log("静态壁纸：系统壁纸路径一致", ok_set, winapi.get_wallpaper())
    log("静态壁纸：状态文字", "静态壁纸已生效" in state(), state())
    log("静态壁纸：卡片标记使用中", bool(win._cards[static["id"]]._is_current))
    log("静态壁纸：无动态播放时监控定时器停止", not engine._monitor_timer.isActive())
    shot_static = grab_desktop(win, "desktop_static.png")
    log("静态壁纸：桌面预览非空", shot_static.stat().st_size > 20000, f"{shot_static.stat().st_size // 1024} KB")

    # ---------- 2. 动态壁纸（MP4）+ 自动兜底静态图 ----------
    video = by_source("aurora_drift.mp4")
    t0 = time.perf_counter()
    win._apply_wallpaper(video["id"])
    call_ms = (time.perf_counter() - t0) * 1000
    log("动态壁纸切换：点击后界面立即返回（不阻塞）", call_ms < 200, f"{call_ms:.1f}ms")
    fb_video = lib.fallback_path(video["id"])
    ok_fb = wait_until(lambda: fb_video.is_file() and fb_video.stat().st_size > 15000, 10)
    wait_until(lambda: "播放中" in state() and "兜底静态图已同步" in state(), 8)
    wait(300)
    workerw = engine._workerw
    cls_buf = ctypes.create_unicode_buffer(64)
    if workerw:
        user32.GetClassNameW(workerw, cls_buf, 64)
    log("动态视频：模式为 video", engine.mode == "video", str(engine.mode))
    log("动态视频：兜底静态图已生成", ok_fb, f"{fb_video.stat().st_size // 1024 if fb_video.exists() else 0} KB")
    log("动态视频：复用主播放器画面生成兜底图（不额外开解码器）", engine.last_fallback_source == "sink", engine.last_fallback_source)
    log("动态视频：系统壁纸=兜底图", norm(winapi.get_wallpaper()) == norm(fb_video), winapi.get_wallpaper())
    log("动态视频：窗口挂到 WorkerW", engine._attached and winapi.window_parent(hwnd) == workerw and cls_buf.value == "WorkerW", f"parent={winapi.window_parent(hwnd)} workerw={workerw} class={cls_buf.value}")
    log("动态视频：容器窗口可见", is_visible(hwnd))
    log("动态视频：正在播放", engine.player.playbackState() == engine.player.PlaybackState.PlayingState, str(engine.player.playbackState()))
    log("动态视频：状态文字", "播放中" in state() and "兜底静态图已同步" in state(), state())
    log("动态视频：播放时监控定时器运行", engine._monitor_timer.isActive())
    shot_video = grab_desktop(win, "desktop_video.png")
    diff_video = img_diff(shot_video, fb_video)
    log("动态视频：桌面画面≈兜底图", diff_video < 40, f"diff={diff_video:.2f}")
    fb_video_size = Image.open(fb_video).size
    log("动态视频：兜底图为视频原分辨率", fb_video_size[0] >= 1280 and fb_video_size[1] >= 720, str(fb_video_size))

    # 暂停时释放视频解码器（省 CPU / 显存），继续时重新加载
    engine.set_user_paused(True)
    wait(450)
    log("视频暂停：已释放解码器（不占资源）", engine.player.source().isEmpty(), f"state={engine.player.playbackState()}")
    engine.set_user_paused(False)
    ok_replay = wait_until(
        lambda: not engine.player.source().isEmpty()
        and engine.player.playbackState() == engine.player.PlaybackState.PlayingState,
        8,
    )
    log("视频继续：重新加载并恢复播放", ok_replay and "播放中" in state(), state())
    wait(500)

    # ---------- 3. 动态壁纸（GIF） ----------
    gif = by_source("gif_flow.gif")
    win._apply_wallpaper(gif["id"])
    fb_gif = lib.fallback_path(gif["id"])
    ok_gif = wait_until(lambda: fb_gif.is_file() and fb_gif.stat().st_size > 15000, 8)
    wait_until(lambda: "GIF 动态壁纸播放中" in state(), 6)
    wait(300)
    log("动态 GIF：模式为 gif", engine.mode == "gif", str(engine.mode))
    log("动态 GIF：兜底静态图已生成", ok_gif, f"{fb_gif.stat().st_size // 1024 if fb_gif.exists() else 0} KB")
    log("动态 GIF：系统壁纸=兜底图", norm(winapi.get_wallpaper()) == norm(fb_gif))
    log("动态 GIF：状态文字", "GIF 动态壁纸播放中" in state(), state())
    shot_gif = grab_desktop(win, "desktop_gif.png")
    diff_gif = img_diff(shot_gif, fb_gif)
    log("动态 GIF：桌面画面≈兜底图", diff_gif < 55, f"diff={diff_gif:.2f}")

    # ---------- 4. 手动暂停 / 继续 ----------
    engine.set_user_paused(True)
    wait(500)
    log("手动暂停：状态文字", "已手动暂停" in state(), state())
    log("手动暂停：窗口隐藏露出兜底图", not is_visible(hwnd))
    log("手动暂停：写入配置", cfg.dynamic_paused is True)
    log("手动暂停：监控定时器停止（不空转）", not engine._monitor_timer.isActive())
    engine.toggle_user_pause()
    wait_until(lambda: "播放中" in state() and is_visible(hwnd), 5)
    log("继续播放：状态文字", "播放中" in state(), state())
    log("继续播放：窗口恢复可见", is_visible(hwnd))
    log("继续播放：监控定时器恢复", engine._monitor_timer.isActive())

    # ---------- 5. 省电模式 ----------
    cfg.set_mode("power_saver", True)
    engine.refresh_modes()
    wait(500)
    log("省电模式：状态文字", "省电模式" in state(), state())
    log("省电模式：窗口隐藏", not is_visible(hwnd))
    log("省电模式：监控定时器停止", not engine._monitor_timer.isActive())
    cfg.set_mode("power_saver", False)
    engine.refresh_modes()
    wait_until(lambda: is_visible(hwnd) and "播放中" in state(), 5)
    log("关闭省电：恢复播放", is_visible(hwnd) and "播放中" in state(), state())

    # ---------- 6. 锁屏 / 解锁 ----------
    engine.on_session_lock()
    wait(400)
    log("锁屏：状态文字", "锁屏或休眠中" in state(), state())
    log("锁屏：窗口隐藏", not is_visible(hwnd))
    engine.on_session_unlock()
    wait_until(lambda: is_visible(hwnd) and "播放中" in state(), 5)
    log("解锁：恢复播放", is_visible(hwnd) and "播放中" in state(), state())

    # ---------- 7. 全屏应用自动暂停（用另一个进程的全屏窗口模拟） ----------
    fs_code = (
        "import sys\n"
        "from PySide6.QtCore import Qt, QTimer\n"
        "from PySide6.QtWidgets import QApplication, QWidget\n"
        "app = QApplication(sys.argv)\n"
        "w = QWidget()\n"
        "w.setWindowTitle('FULLSCREEN_TEST')\n"
        "w.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)\n"
        "w.setStyleSheet('background: black;')\n"
        "w.showFullScreen()\n"
        "QTimer.singleShot(20000, app.quit)\n"
        "app.exec()\n"
    )
    proc = subprocess.Popen([sys.executable, "-c", fs_code], cwd=str(ROOT))
    fs_hwnd = 0
    for _ in range(40):
        wait(250)
        fs_hwnd = int(user32.FindWindowW(None, "FULLSCREEN_TEST") or 0)
        if fs_hwnd:
            break
    if fs_hwnd:
        user32.keybd_event(0x12, 0, 0, 0)
        user32.ShowWindow(fs_hwnd, 5)
        user32.SetForegroundWindow(fs_hwnd)
        user32.keybd_event(0x12, 0, 2, 0)
    wait_until(lambda: "检测到全屏应用" in state(), 6)
    log("全屏应用：找到模拟全屏窗口", bool(fs_hwnd), f"hwnd={fs_hwnd}")
    log("全屏应用：检测到并暂停", "检测到全屏应用" in state(), state())
    log("全屏应用：窗口隐藏", not is_visible(hwnd))
    log("全屏应用：暂停期间仍保持轮询以检测退出", engine._monitor_timer.isActive())
    user32.PostMessageW(fs_hwnd, 0x0010, 0, 0)  # WM_CLOSE
    try:
        proc.kill()
    except Exception:
        pass
    ok_resume = wait_until(lambda: is_visible(hwnd) and "播放中" in state(), 9)
    log("退出全屏：自动恢复播放", ok_resume, state())

    # ---------- 8. 兜底图重新截取（当前是 GIF） ----------
    before = fb_gif.stat().st_mtime
    wait(1100)
    win._regrab()
    ok_re = wait_until(lambda: fb_gif.stat().st_mtime > before, 8)
    wait_until(lambda: "播放中" in state(), 5)
    after = fb_gif.stat().st_mtime
    log("重新截取兜底图：文件已更新", ok_re, f"{before:.2f} -> {after:.2f}")
    log("重新截取后仍在播放", "播放中" in state(), state())

    # ---------- 9. 分类：新建 / 归入 / 筛选 / 重命名 / 删除 ----------
    orig_ask, orig_confirm = mw.ask_text, mw.confirm
    target = by_source("sunset_peaks.jpg")
    mw.ask_text = lambda *a, **k: "测试分类"
    win._new_category_and_assign(target["id"])
    wait(200)
    log("分类：新建并归入", "测试分类" in lib.categories and lib.get(target["id"])["category"] == "测试分类", str(lib.categories))
    log("分类：侧边栏出现", "cat:测试分类" in win._cat_items)
    win._filter = "cat:测试分类"
    win._refresh_library()
    wait(150)
    log("分类：筛选只显示该分类", len(win._cards) == 1 and target["id"] in win._cards, f"cards={len(win._cards)} title={win.lib_title.text()}")
    mw.ask_text = lambda *a, **k: "改名后的分类"
    win._rename_category("测试分类")
    wait(200)
    log("分类：重命名", "改名后的分类" in lib.categories and lib.get(target["id"])["category"] == "改名后的分类", str(lib.categories))
    log("分类：筛选跟随重命名", win._filter == "cat:改名后的分类", win._filter)
    mw.confirm = lambda *a, **k: True
    win._delete_category("改名后的分类")
    wait(200)
    log("分类：删除后壁纸回到未分类", "改名后的分类" not in lib.categories and lib.get(target["id"])["category"] == "")
    win._filter = "filter:all"
    win._refresh_library()

    # ---------- 10. 搜索 ----------
    win.search.setText("极光")
    wait(250)
    log("搜索：匹配“极光”两张", len(win._cards) == 2, f"cards={len(win._cards)}")
    win.search.clear()
    wait(250)
    log("搜索：清空后恢复全部", len(win._cards) == 7, f"cards={len(win._cards)}")

    # ---------- 11. 后台导入（大图 + webp + mp4）与删除 ----------
    big_jpg = TEST_ROOT / "导入测试大图.jpg"
    grad = Image.linear_gradient("L").rotate(90, expand=True).resize((3840, 2160)).convert("RGB")
    r, g, b = grad.split()
    Image.merge("RGB", (b, r, g)).save(big_jpg, "JPEG", quality=88)
    test_webp = TEST_ROOT / "导入测试.webp"
    Image.open(big_jpg).resize((1600, 900)).save(test_webp, "WEBP", quality=90)
    test_mp4 = TEST_ROOT / "测试视频.mp4"
    shutil.copyfile(ROOT / "app" / "samples" / "neon_waves.mp4", test_mp4)

    count_before = lib.count()
    t0 = time.perf_counter()
    win.import_files([str(big_jpg), str(test_webp), str(test_mp4)])
    import_call_ms = (time.perf_counter() - t0) * 1000
    log("导入：点击导入后界面立即返回（后台处理）", import_call_ms < 200, f"{import_call_ms:.1f}ms")
    ok_imp = wait_until(lambda: win._import_worker is None and win._import_state is None, 15)
    wait_until(lambda: lib.count() == count_before + 3, 3)
    log("导入：3 个文件全部完成", ok_imp and lib.count() == count_before + 3, f"{count_before} -> {lib.count()}")
    new_jpg = by_source("导入测试大图.jpg")
    new_webp = by_source("导入测试.webp")
    new_mp4 = by_source("测试视频.mp4")
    log("导入：大图识别为静态并读到 3840×2160", bool(new_jpg) and new_jpg["kind"] == "static" and (new_jpg["width"], new_jpg["height"]) == (3840, 2160), str(new_jpg and (new_jpg["width"], new_jpg["height"])))
    log("导入：webp 识别为静态", bool(new_webp) and new_webp["kind"] == "static" and new_webp["format"] == "image", str(new_webp and new_webp["kind"]))
    log("导入：mp4 识别为动态视频", bool(new_mp4) and new_mp4["kind"] == "dynamic" and new_mp4["format"] == "video")
    ready = lib.root / "cache" / f"static-{new_webp['id']}.jpg"
    log("导入：webp 的 JPG 缓存在导入阶段已预生成", ready.is_file() and ready.stat().st_size > 5000, f"{ready.stat().st_size // 1024 if ready.exists() else 0} KB")
    ok_cover = wait_until(lambda: new_mp4 and lib.thumb_path(new_mp4).stat().st_size > 5000, 10)
    log("导入：视频封面（排队探测）已生成", ok_cover, f"{lib.thumb_path(new_mp4).stat().st_size // 1024 if new_mp4 else 0} KB")
    log("导入：界面卡片更新为 10 张", len(win._cards) == 10, f"cards={len(win._cards)}")

    win._apply_wallpaper(new_webp["id"])
    ok_webp = wait_until(lambda: norm(winapi.get_wallpaper()) == norm(ready), 6)
    log("webp 静态壁纸：直接使用缓存并生效", ok_webp and ready.is_file(), winapi.get_wallpaper())
    win.grab().save(str(OUT / "ui_library_after_import.png"))
    win._delete_wallpaper(new_webp["id"])
    wait(300)
    log("删除：当前壁纸被移除后清空状态", lib.get(new_webp["id"]) is None and cfg.current_id is None and win.engine.current is None, state())
    log("删除：库内文件/缩略图/缓存已清理", not lib.abs(new_webp["file"]).exists() and not ready.exists())
    win._delete_wallpaper(new_jpg["id"])
    win._delete_wallpaper(new_mp4["id"])
    wait(400)
    log("删除：库恢复 7 张", lib.count() == 7, str(lib.count()))

    # ---------- 12. 开机自启（注册表） ----------
    autostart.disable()
    log("开机自启：初始为关闭", not autostart.is_enabled())
    autostart.enable()
    cmd = autostart.current_command()
    log("开机自启：开启后写入 Run 项", autostart.is_enabled() and "run.py" in cmd and "--autostart" in cmd, cmd)
    autostart.disable()
    log("开机自启：关闭后移除", not autostart.is_enabled())

    # ---------- 13. 主题：浅色 / 深色 / 跟随系统 ----------
    win.show_settings()
    wait(300)
    win._on_theme_selected("light")
    wait(350)
    log("主题：切换浅色生效", theme.effective() == "light" and cfg.theme_mode == "light" and theme.color("bg") == "#f3f5fa", f"{theme.effective()} {theme.color('bg')}")
    log("主题：浅色已写入配置文件", json.loads((root / "config.json").read_text(encoding="utf-8")).get("theme") == "light")
    log("主题：浅色按钮选中 / 深色未选中", win._theme_buttons["light"].isChecked() and not win._theme_buttons["dark"].isChecked())
    log("主题：浅色样式表已应用", "#f3f5fa" in app.styleSheet() and "#0d0f13" not in app.styleSheet())
    win.grab().save(str(OUT / "ui_settings_light.png"))
    win.show_library()
    wait(300)
    win.grab().save(str(OUT / "ui_library_light.png"))
    win.show_settings()
    wait(300)

    win._on_theme_selected("dark")
    wait(350)
    log("主题：切换深色生效", theme.effective() == "dark" and cfg.theme_mode == "dark" and theme.color("bg") == "#0d0f13", f"{theme.effective()} {theme.color('bg')}")
    log("主题：深色按钮选中", win._theme_buttons["dark"].isChecked() and not win._theme_buttons["auto"].isChecked())
    log("主题：深色样式表已应用", "#0d0f13" in app.styleSheet())
    win.grab().save(str(OUT / "ui_settings_dark.png"))

    sys_scheme = theme.system_scheme()
    win._on_theme_selected("auto")
    wait(350)
    log("主题：跟随系统与 Windows 当前主题一致", cfg.theme_mode == "auto" and theme.effective() == sys_scheme and win._theme_buttons["auto"].isChecked(), f"system={sys_scheme} effective={theme.effective()}")
    orig_system = theme.system_scheme
    flipped = "dark" if sys_scheme == "light" else "light"
    theme.system_scheme = lambda: flipped
    win.on_system_theme_changed()
    wait(300)
    log("主题：系统主题变化时自动跟随切换", theme.effective() == flipped and cfg.theme_mode == "auto", f"{sys_scheme} -> {theme.effective()}")
    win._on_theme_selected("dark")
    wait(300)
    theme.system_scheme = lambda: sys_scheme
    win.on_system_theme_changed()
    wait(250)
    log("主题：手动选深色后不受系统变化影响", theme.effective() == "dark", theme.effective())
    theme.system_scheme = orig_system
    win._on_theme_selected("auto")
    wait(300)
    log("主题：恢复跟随系统", theme.effective() == sys_scheme and cfg.theme_mode == "auto", theme.effective())

    # ---------- 14. 桌面快捷方式 ----------
    events: list[tuple[bool, str]] = []
    win.shortcutCreated.connect(lambda ok, msg: events.append((bool(ok), str(msg))))
    t0 = time.perf_counter()
    win._create_shortcut()
    sc_call_ms = (time.perf_counter() - t0) * 1000
    ok_evt = wait_until(lambda: bool(events), 12)
    ok_sc, sc_msg = events[0] if events else (False, "timeout")
    log("桌面快捷方式：按钮异步创建成功", ok_evt and ok_sc and lnk_path.is_file() and lnk_path.stat().st_size > 500, sc_msg)
    log("桌面快捷方式：点击后界面立即返回", sc_call_ms < 100, f"{sc_call_ms:.1f}ms")
    log("桌面快捷方式：按钮更新为重新创建", "重新创建" in win.shortcut_btn.text() and win.shortcut_btn.isEnabled(), win.shortcut_btn.text())
    tgt, args, workdir, ico = shortcut.target_info()
    log("桌面快捷方式：指向当前程序", ("run.py" in args) or (tgt.lower().endswith(".exe")), f"{tgt} {args}")

    # ---------- 15. 设置页截图（当前动态壁纸） ----------
    cfg.set_mode("power_saver", False)
    cfg.set_mode("silent", False)
    cfg.set_mode("pause_on_fullscreen", True)
    cfg.set_mode("pause_on_lock", True)
    win._on_theme_selected("dark")
    win.show_library()
    win._apply_wallpaper(video["id"])
    wait_until(lambda: cfg.current_id == video["id"] and "播放中" in state(), 10)
    wait(400)
    log("收尾：当前为“极光流动”并正在播放", cfg.current_id == video["id"] and "播放中" in state(), state())
    win.grab().save(str(OUT / "ui_library_final.png"))
    win.show_settings()
    wait(600)
    win.grab().save(str(OUT / "ui_settings_current.png"))
    bar = win.settings_scroll.verticalScrollBar()
    bar.setValue(bar.maximum())
    wait(400)
    win.grab().save(str(OUT / "ui_settings_bottom.png"))
    win.show_library()
    wait(300)

    mw.ask_text, mw.confirm = orig_ask, orig_confirm

    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print(f"\n==== 自测结果 {passed}/{total} 通过 ====", flush=True)
    for name, ok, detail in results:
        if not ok:
            print("  FAILED:", name, detail, flush=True)

    win.set_allow_close(True)
    tray.hide()
    win.close()
    engine.shutdown()
    win.deleteLater()
    tray.deleteLater()
    engine.deleteLater()
    for _ in range(5):
        app.processEvents()

    # 还原环境：桌面快捷方式、开机自启、真实用户的系统壁纸、测试数据目录
    try:
        if lnk_backup is not None:
            lnk_path.write_bytes(lnk_backup)
        elif lnk_path.exists():
            lnk_path.unlink()
    except Exception:
        pass
    try:
        if autostart_was_enabled:
            autostart.enable()
        else:
            autostart.disable()
    except Exception:
        pass
    restore_real_desktop()
    shutil.rmtree(TEST_ROOT, ignore_errors=True)
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
