"""在桌面创建 / 更新「壁语」快捷方式（仅当前用户，无需管理员权限，不联网）。"""
from __future__ import annotations

import ctypes
import locale
import os
import subprocess
import sys
from ctypes import wintypes
from pathlib import Path

from . import paths

SHORTCUT_NAME = "壁语.lnk"
_CREATE_NO_WINDOW = 0x08000000
_FOLDERID_DESKTOP = "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}"


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


def _make_guid(text: str) -> _GUID:
    """把 "{XXXXXXXX-XXXX-XXXX-XXXX-XXXXXXXXXXXX}" 解析为 Windows GUID（前 3 段是数值，后 2 段是字节）。"""
    parts = text.strip("{}").split("-")
    tail = bytes.fromhex(parts[3] + parts[4])
    return _GUID(int(parts[0], 16), int(parts[1], 16), int(parts[2], 16), (ctypes.c_ubyte * 8)(*tail))


def desktop_dir() -> Path:
    """取当前用户桌面目录（兼容 OneDrive 等被重定向的桌面）。"""
    override = os.environ.get("WALLPAPER_STUDIO_SHORTCUT_DIR")
    if override:
        return Path(override)
    try:
        shell32 = ctypes.WinDLL("shell32")
        ole32 = ctypes.WinDLL("ole32")
        shell32.SHGetKnownFolderPath.argtypes = [
            ctypes.POINTER(_GUID), wintypes.DWORD, wintypes.HANDLE, ctypes.POINTER(ctypes.c_void_p),
        ]
        shell32.SHGetKnownFolderPath.restype = ctypes.c_long
        ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
        ptr = ctypes.c_void_p()
        guid = _make_guid(_FOLDERID_DESKTOP)
        if shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(ptr)) == 0 and ptr.value:
            try:
                return Path(ctypes.wstring_at(ptr.value))
            finally:
                ole32.CoTaskMemFree(ptr)
    except Exception:
        pass
    return Path(os.environ.get("USERPROFILE") or str(Path.home())) / "Desktop"


def shortcut_path() -> Path:
    return desktop_dir() / SHORTCUT_NAME


def exists() -> bool:
    try:
        p = shortcut_path()
        return p.is_file() and p.stat().st_size > 0
    except OSError:
        return False


def target_info() -> tuple[str, str, str, str]:
    """返回快捷方式应指向的（目标程序, 参数, 起始位置, 图标）。"""
    root = paths.app_root()
    icon = paths.asset_path("icon.ico")
    if getattr(sys, "frozen", False):
        exe = str(Path(sys.executable).resolve())
        return exe, "", str(Path(exe).parent), exe
    py = Path(sys.executable)
    pyw = py.with_name("pythonw.exe")
    target = str(pyw if pyw.is_file() else py)
    return target, f'"{root / "run.py"}"', str(root), str(icon if icon.is_file() else target)


def _com_method(ptr, index: int, restype, *argtypes):
    """取 COM 对象 vtable 里的第 index 个方法。"""
    vtable = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    proto = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
    return proto(vtable[index])


def _create_with_com(lnk: Path, target: str, args: str, workdir: str, icon: str) -> tuple[bool, str]:
    """通过 ShellLink COM 接口在本进程内写 .lnk（不启动子进程，立即完成）。"""
    CLSID_ShellLink = _make_guid("{00021401-0000-0000-C000-000000000046}")
    IID_IShellLinkW = _make_guid("{000214F9-0000-0000-C000-000000000046}")
    IID_IPersistFile = _make_guid("{0000010b-0000-0000-C000-000000000046}")
    CLSCTX_INPROC_SERVER = 1
    COINIT_APARTMENTTHREADED = 0x2

    try:
        ole32 = ctypes.WinDLL("ole32")
        ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
        ole32.CoInitializeEx.restype = ctypes.c_long
        ole32.CoCreateInstance.argtypes = [
            ctypes.POINTER(_GUID), ctypes.c_void_p, wintypes.DWORD,
            ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p),
        ]
        ole32.CoCreateInstance.restype = ctypes.c_long
        ole32.CoUninitialize.argtypes = []
    except Exception as exc:
        return False, str(exc)

    hr = ole32.CoInitializeEx(None, COINIT_APARTMENTTHREADED)
    need_uninit = hr in (0, 1)  # S_OK / S_FALSE
    link = ctypes.c_void_p()
    persist = ctypes.c_void_p()
    try:
        hr = ole32.CoCreateInstance(
            ctypes.byref(CLSID_ShellLink), None, CLSCTX_INPROC_SERVER,
            ctypes.byref(IID_IShellLinkW), ctypes.byref(link),
        )
        if hr != 0 or not link.value:
            return False, f"无法创建 ShellLink 对象（0x{hr & 0xFFFFFFFF:08X}）"
        HRESULT = ctypes.c_long
        BSTR = wintypes.LPCWSTR
        # IShellLinkW：SetDescription(7) SetWorkingDirectory(9) SetArguments(11)
        # SetShowCmd(15) SetIconLocation(17) SetPath(20)
        _com_method(link, 7, HRESULT, BSTR)(link, "壁语 · 本地壁纸")
        _com_method(link, 9, HRESULT, BSTR)(link, workdir)
        if args:
            _com_method(link, 11, HRESULT, BSTR)(link, args)
        _com_method(link, 15, HRESULT, ctypes.c_int)(link, 1)  # SW_SHOWNORMAL
        if icon:
            _com_method(link, 17, HRESULT, BSTR, ctypes.c_int)(link, icon, 0)
        hr = _com_method(link, 20, HRESULT, BSTR)(link, target)
        if hr != 0:
            return False, f"设置快捷方式目标失败（0x{hr & 0xFFFFFFFF:08X}）"
        # QueryInterface(0) -> IPersistFile
        hr = _com_method(link, 0, HRESULT, ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p))(
            link, ctypes.byref(IID_IPersistFile), ctypes.byref(persist)
        )
        if hr != 0 or not persist.value:
            return False, f"无法获取 IPersistFile（0x{hr & 0xFFFFFFFF:08X}）"
        # IPersistFile::Save(6)
        hr = _com_method(persist, 6, HRESULT, BSTR, wintypes.BOOL)(persist, str(lnk), True)
        if hr != 0:
            return False, f"写入快捷方式失败（0x{hr & 0xFFFFFFFF:08X}）"
        if not exists():
            return False, "快捷方式写入后未找到文件"
        return True, str(lnk)
    except Exception as exc:
        return False, str(exc)
    finally:
        try:
            if persist.value:
                _com_method(persist, 2, ctypes.c_ulong)(persist)
        except Exception:
            pass
        try:
            if link.value:
                _com_method(link, 2, ctypes.c_ulong)(link)
        except Exception:
            pass
        if need_uninit:
            try:
                ole32.CoUninitialize()
            except Exception:
                pass


def _create_with_script(lnk: Path, target: str, args: str, workdir: str, icon: str) -> tuple[bool, str]:
    """兜底方案：本进程内创建失败时，改用系统自带的 PowerShell 写 .lnk。"""
    script = (
        "$ErrorActionPreference = 'Stop'; "
        "$ws = New-Object -ComObject WScript.Shell; "
        "$s = $ws.CreateShortcut($env:WS_LNK); "
        "$s.TargetPath = $env:WS_TARGET; "
        "if ($env:WS_ARGS) { $s.Arguments = $env:WS_ARGS }; "
        "$s.WorkingDirectory = $env:WS_WORKDIR; "
        "if ($env:WS_ICON) { $s.IconLocation = $env:WS_ICON }; "
        "$s.Description = '壁语 · 本地壁纸'; "
        "$s.WindowStyle = 1; "
        "$s.Save()"
    )
    env = dict(os.environ)
    env.update(WS_LNK=str(lnk), WS_TARGET=target, WS_ARGS=args, WS_WORKDIR=workdir, WS_ICON=icon)
    try:
        proc = subprocess.run(
            [
                "powershell.exe", "-NoProfile", "-NonInteractive",
                "-ExecutionPolicy", "Bypass", "-Command", script,
            ],
            env=env,
            capture_output=True,
            timeout=25,
            creationflags=_CREATE_NO_WINDOW,
        )
    except FileNotFoundError:
        return False, "系统里找不到 PowerShell，无法创建快捷方式"
    except subprocess.TimeoutExpired:
        return False, "创建快捷方式超时，请稍后再试"
    except OSError as exc:
        return False, f"创建快捷方式失败：{exc}"
    if proc.returncode == 0 and exists():
        return True, str(lnk)
    detail = (proc.stderr or b"").decode(locale.getpreferredencoding(False), errors="replace").strip()
    if len(detail) > 120:
        detail = detail.splitlines()[0][:120]
    return False, f"创建快捷方式失败{('：' + detail) if detail else ''}"


def create() -> tuple[bool, str]:
    """创建或更新桌面快捷方式，返回（是否成功, 提示文字）。"""
    lnk = shortcut_path()
    target, args, workdir, icon = target_info()
    try:
        lnk.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return False, f"创建快捷方式失败：{exc}"
    ok, msg = _create_with_com(lnk, target, args, workdir, icon)
    if ok:
        return True, msg
    # 进程内 COM 失败时才回退到脚本（例如系统策略限制）
    ok2, msg2 = _create_with_script(lnk, target, args, workdir, icon)
    if ok2:
        return True, msg2
    return False, msg2 or msg
