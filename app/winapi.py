"""对 Win32 API 的最小封装：设置桌面壁纸、WorkerW 挂载、全屏检测、会话通知。"""
from __future__ import annotations

import ctypes
import os
import winreg
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
wtsapi32 = ctypes.WinDLL("wtsapi32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
LONG_PTR = ctypes.c_ssize_t
UINT_PTR = ctypes.c_size_t
HMONITOR = ctypes.c_void_p
WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

# ---- user32 签名 ----
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = wintypes.HWND
user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowExW.restype = wintypes.HWND
user32.SendMessageTimeoutW.argtypes = [
    wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
    wintypes.UINT, wintypes.UINT, ctypes.POINTER(UINT_PTR),
]
user32.SendMessageTimeoutW.restype = LRESULT
user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
user32.EnumWindows.restype = wintypes.BOOL
user32.SetParent.argtypes = [wintypes.HWND, wintypes.HWND]
user32.SetParent.restype = wintypes.HWND
user32.GetParent.argtypes = [wintypes.HWND]
user32.GetParent.restype = wintypes.HWND
user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, LONG_PTR]
user32.SetWindowLongPtrW.restype = LONG_PTR
user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongPtrW.restype = LONG_PTR
user32.SetWindowPos.argtypes = [
    wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, wintypes.UINT,
]
user32.SetWindowPos.restype = wintypes.BOOL
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL
user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsWindow.restype = wintypes.BOOL
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.restype = ctypes.c_int
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowRect.restype = wintypes.BOOL
user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsIconic.restype = wintypes.BOOL
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.MonitorFromWindow.restype = HMONITOR
user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
user32.MonitorFromPoint.restype = HMONITOR
user32.GetMonitorInfoW.argtypes = [HMONITOR, ctypes.c_void_p]
user32.GetMonitorInfoW.restype = wintypes.BOOL
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetSystemMetrics.restype = ctypes.c_int
wtsapi32.WTSRegisterSessionNotification.argtypes = [wintypes.HWND, wintypes.DWORD]
wtsapi32.WTSRegisterSessionNotification.restype = wintypes.BOOL
wtsapi32.WTSUnRegisterSessionNotification.argtypes = [wintypes.HWND]
wtsapi32.WTSUnRegisterSessionNotification.restype = wintypes.BOOL


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt_x", wintypes.LONG),
        ("pt_y", wintypes.LONG),
        ("lPrivate", wintypes.DWORD),
    ]


SPI_SETDESKWALLPAPER = 0x0014
SPI_GETDESKWALLPAPER = 0x0073
SPIF_UPDATEINIFILE = 0x01
SPIF_SENDCHANGE = 0x02

GWL_STYLE = -16
WS_POPUP = 0x80000000
WS_CHILD = 0x40000000
WS_VISIBLE = 0x10000000
WS_CLIPCHILDREN = 0x02000000
WS_CLIPSIBLINGS = 0x04000000
WS_CAPTION = 0x00C00000
WS_SYSMENU = 0x00080000

SW_HIDE = 0
SW_SHOWNOACTIVATE = 4
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
SWP_SHOWWINDOW = 0x0040
SMTO_ABORTIFHUNG = 0x0002

WM_WTSSESSION_CHANGE = 0x02B1
WTS_CONSOLE_CONNECT = 0x1
WTS_CONSOLE_DISCONNECT = 0x2
WTS_SESSION_LOCK = 0x7
WTS_SESSION_UNLOCK = 0x8

WM_SETTINGCHANGE = 0x001A
WM_POWERBROADCAST = 0x0218
PBT_APMSUSPEND = 0x4
PBT_APMRESUMESUSPEND = 0x7
PBT_APMRESUMEAUTOMATIC = 0x12

_DESKTOP_CLASSES = {
    "Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd",
    "MultitaskingViewFrame", "ForegroundStaging",
}

_style_ready = False


def _ensure_wallpaper_style() -> None:
    global _style_ready
    if _style_ready:
        return
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Desktop", 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, "WallpaperStyle", 0, winreg.REG_SZ, "10")
            winreg.SetValueEx(key, "TileWallpaper", 0, winreg.REG_SZ, "0")
        _style_ready = True
    except OSError:
        pass


def set_wallpaper(path: str) -> bool:
    """设置当前用户的桌面壁纸（立即生效并写回系统设置）。"""
    if not path or not os.path.isfile(path):
        return False
    _ensure_wallpaper_style()
    res = user32.SystemParametersInfoW(
        SPI_SETDESKWALLPAPER, 0, ctypes.c_wchar_p(os.path.abspath(path)),
        SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
    )
    return bool(res)


def get_wallpaper() -> str:
    buf = ctypes.create_unicode_buffer(1024)
    ok = user32.SystemParametersInfoW(SPI_GETDESKWALLPAPER, len(buf), ctypes.byref(buf), 0)
    return buf.value if ok else ""


def find_desktop_workerw() -> int:
    """找到桌面图标层后面的壁纸层窗口，用来承载动态壁纸。

    - 经典结构（Win10 及部分 Win11）：顶层 WorkerW 里装着 SHELLDLL_DefView，
      它后面的下一个顶层 WorkerW 是壁纸层。
    - 新版结构（Win11 24H2+）：SHELLDLL_DefView 与一个 WorkerW 同为 Progman 的子窗口，
      该 WorkerW 在图标层下方，是壁纸层。
    """
    progman = user32.FindWindowW("Progman", None)
    if not progman:
        return 0
    res = UINT_PTR()
    for wparam, lparam in ((0, 0), (0x0D, 0x01)):
        user32.SendMessageTimeoutW(
            progman, 0x052C, wparam, lparam, SMTO_ABORTIFHUNG, 800, ctypes.byref(res)
        )

    # 1) 经典结构：枚举顶层窗口
    found: list[int] = []

    @WNDENUMPROC
    def _enum(hwnd, _lparam):
        if user32.FindWindowExW(hwnd, None, "SHELLDLL_DefView", None):
            worker = user32.FindWindowExW(None, hwnd, "WorkerW", None)
            if worker:
                found.append(int(worker))
                return False
        return True

    user32.EnumWindows(_enum, 0)
    if found:
        return found[0]

    # 2) 新版结构：Progman 的直接子窗口
    defview = user32.FindWindowExW(progman, None, "SHELLDLL_DefView", None)
    if defview:
        worker = user32.FindWindowExW(progman, defview, "WorkerW", None)
        if worker:
            return int(worker)
        worker = user32.FindWindowExW(progman, None, "WorkerW", None)
        if worker:
            return int(worker)

    # 3) 兜底：直接挂到 Progman
    return int(progman)


def is_window(hwnd: int) -> bool:
    return bool(hwnd) and bool(user32.IsWindow(hwnd))


def is_window_visible(hwnd: int) -> bool:
    return bool(hwnd) and bool(user32.IsWindowVisible(hwnd))


def attach_to_desktop(hwnd: int, workerw: int, x: int, y: int, w: int, h: int) -> bool:
    if not is_window(hwnd) or not is_window(workerw):
        return False
    user32.SetParent(hwnd, workerw)
    style = WS_CHILD | WS_VISIBLE | WS_CLIPCHILDREN | WS_CLIPSIBLINGS
    user32.SetWindowLongPtrW(hwnd, GWL_STYLE, style)
    ok = user32.SetWindowPos(
        hwnd, 0, x, y, w, h,
        SWP_NOZORDER | SWP_NOACTIVATE | SWP_SHOWWINDOW | SWP_FRAMECHANGED,
    )
    return bool(ok)


def detach_from_desktop(hwnd: int) -> None:
    if not hwnd or not is_window(hwnd):
        return
    user32.ShowWindow(hwnd, SW_HIDE)
    user32.SetParent(hwnd, None)
    user32.SetWindowLongPtrW(hwnd, GWL_STYLE, WS_POPUP | WS_CAPTION | WS_SYSMENU | WS_VISIBLE)


def show_window_no_activate(hwnd: int) -> None:
    if hwnd and user32.IsWindow(hwnd):
        user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)


def hide_window(hwnd: int) -> None:
    if hwnd and user32.IsWindow(hwnd):
        user32.ShowWindow(hwnd, SW_HIDE)


def window_parent(hwnd: int) -> int:
    if not hwnd:
        return 0
    return int(user32.GetParent(hwnd) or 0)


def primary_monitor_rect() -> tuple[int, int, int, int]:
    """返回主屏物理像素范围 (x, y, w, h)。"""
    pt = wintypes.POINT(0, 0)
    hmon = user32.MonitorFromPoint(pt, 1)  # MONITOR_DEFAULTTOPRIMARY
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    if hmon and user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
        r = mi.rcMonitor
        return r.left, r.top, r.right - r.left, r.bottom - r.top
    return 0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)


def foreground_is_fullscreen(own_pid: int | None = None) -> bool:
    """当前前台窗口是否铺满其所在显示器（用于全屏游戏/视频时暂停动态壁纸）。"""
    if own_pid is None:
        own_pid = os.getpid()
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return False
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if pid.value == own_pid:
        return False
    if user32.IsIconic(hwnd):
        return False
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    if buf.value in _DESKTOP_CLASSES:
        return False
    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return False
    hmon = user32.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
    if not hmon:
        return False
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    if not user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
        return False
    m = mi.rcMonitor
    tol = 2
    return (
        rect.left <= m.left + tol
        and rect.top <= m.top + tol
        and rect.right >= m.right - tol
        and rect.bottom >= m.bottom - tol
    )


def wts_register(hwnd: int) -> bool:
    if not hwnd or not is_window(hwnd):
        return False
    return bool(wtsapi32.WTSRegisterSessionNotification(hwnd, 0))


def wts_unregister(hwnd: int) -> None:
    if hwnd and is_window(hwnd):
        wtsapi32.WTSUnRegisterSessionNotification(hwnd)


def set_dark_titlebar(hwnd: int, dark: bool = True) -> bool:
    """让 Windows 10/11 的原生标题栏跟随应用主题（深色 / 浅色）。"""
    try:
        dwmapi = ctypes.WinDLL("dwmapi")
        dwmapi.DwmSetWindowAttribute.argtypes = [
            wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
        ]
        dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long
        value = ctypes.c_int(1 if dark else 0)
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (新/旧)
            if dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(value), ctypes.sizeof(value)) == 0:
                return True
    except Exception:
        pass
    return False
