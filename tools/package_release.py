"""生成发布包与备份：便携绿色包、GitHub 源码包、原版完整快照。

用法：python tools/package_release.py

产物写到本项目上一级目录（工作区根目录）：
  release/WallpaperStudio-<版本>-win64.zip    绿色便携包（解压即用，发给别人）
  release/WallpaperStudio-<版本>-source.zip   GitHub 源码包（不含 dist / build / 缓存）
  release/github/WallpaperStudio/             源码包对应的展开目录（可直接 git init）
  release/SHA256SUMS.txt                      三个压缩包的 SHA-256
  backup/WallpaperStudio-v<版本>-<日期>/       原版完整快照（源码 + dist + 文档）
  backup/WallpaperStudio-v<版本>-<日期>.zip
"""
from __future__ import annotations

import hashlib
import shutil
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import paths  # noqa: E402

VERSION = paths.APP_VERSION
TODAY = time.strftime("%Y-%m-%d")
WORKSPACE = ROOT.parent
RELEASE_DIR = WORKSPACE / "release"
BACKUP_DIR = WORKSPACE / "backup"
GITHUB_DIR = RELEASE_DIR / "github" / "WallpaperStudio"

EXCLUDED_NAMES = {
    "__pycache__", ".git", ".idea", ".vscode", ".pytest_cache",
    ".DS_Store", "Thumbs.db",
}
EXCLUDED_SUFFIXES = (".pyc", ".pyo")

# 完整快照（备份原版）：源码 + 打包产物 + 文档
SNAPSHOT_ITEMS = [
    "app", "assets", "docs", "tools", "dist",
    "run.py", "requirements.txt", "README.md", "启动壁语.bat", ".gitignore",
]
# GitHub 源码包：不含 dist（发布到 Releases）与本地构建产物
SOURCE_ITEMS = [
    "app", "assets", "docs",
    "run.py", "requirements.txt", "README.md", "启动壁语.bat", ".gitignore",
]
SOURCE_TOOLS = ["make_samples.py", "selftest.py", "package_release.py"]

PORTABLE_BAT = '@echo off\r\nstart "" "%~dp0WallpaperStudio.exe"\r\n'

USAGE_TEXT = """\
壁语（WallpaperStudio）{version} · Windows 绿色版
================================================

这是一个纯本地运行的 Windows 桌面壁纸工具：不需要安装、不需要联网、不需要登录。

一、怎么运行
1. 先把整个压缩包解压到任意文件夹（不要在压缩包预览窗口里直接双击）。
2. 双击「启动壁语.bat」或「WallpaperStudio.exe」。
3. 首次运行会自动准备好 7 张示例壁纸。点卡片上的“设为壁纸”即可使用；
   点右上角“导入壁纸”可以换成你自己的图片或视频。
4. 关闭主窗口后程序会缩到右下角托盘继续运行；要彻底退出，在托盘图标上点右键 →“退出”。

二、主要功能
- 静态壁纸：支持 JPG / PNG / BMP / WebP。
- 动态壁纸：支持 MP4 / GIF，播放时会自动截取一帧设为系统静态壁纸作为保底；
  退出、暂停、锁屏、全屏游戏或视频、休眠时露出的都是同一张图。
- 壁纸以卡片展示，可分类、搜索、删除（只删软件库里的副本，不动你的原始文件）。
- 设置页可切换浅色 / 深色 / 跟随系统主题、开机自启动、创建桌面快捷方式。
- 场景开关：全屏时暂停、锁屏时暂停、省电模式（只显示保底图）、静默模式。
- 当前壁纸、分类、主题和场景开关都会保存，重启电脑后不会丢失。
- 开机自启动默认关闭，需要时在设置页手动打开。

三、数据与卸载
- 所有数据保存在 %LOCALAPPDATA%\\WallpaperStudio\\，与程序所在文件夹无关；
  移动或删除程序文件夹不会丢壁纸库（换位置后重新设置一次开机自启 / 快捷方式即可）。
- 彻底卸载：退出程序 → 在设置页关闭“开机自启动” → 删除解压出来的程序文件夹 →
  删除 %LOCALAPPDATA%\\WallpaperStudio\\ → 删除桌面上的「壁语」快捷方式（如果创建过）。
- 想换回自己的静态壁纸：先在托盘右键退出壁语，再到 Windows 右键桌面 →“个性化”里设置。

四、系统要求
- Windows 10 / 11（64 位），无需安装 Python 或其他运行库（已内置）。
- 仅作用于主显示器；桌面图标仍显示在动态壁纸上方。

五、常见问题
- 再次打开时没有新窗口？程序是单实例的，再次运行会把已有窗口调出来。
- 部分视频放不出来？动态壁纸支持 MP4（常见编码）与 GIF，其他格式取决于系统解码器。
- 被安全软件或 SmartScreen 提示？程序没有数字签名，选择“仍要运行 / 信任”即可。
- 创建快捷方式：打开「场景与设置」→ 底部「桌面快捷方式」→ 点“创建桌面快捷方式”。
""".format(version=VERSION)


def _ignore(dirpath: str, names: list[str]) -> set[str]:
    drop: set[str] = set()
    d = Path(dirpath)
    for name in names:
        p = d / name
        if name in EXCLUDED_NAMES or name.endswith(EXCLUDED_SUFFIXES):
            drop.add(name)
        elif p.is_dir() and (p == ROOT / "tools" / "preview" or p == ROOT / "tools" / "_selftest_data"):
            drop.add(name)
    return drop


def _copy_item(src: Path, dst: Path) -> None:
    if src.is_dir():
        shutil.copytree(src, dst, ignore=_ignore)
    elif src.is_file():
        shutil.copy2(src, dst)
    else:
        print(f"  (跳过不存在的条目：{src.name})")


def _add_text(zf: zipfile.ZipFile, arcname: str, data: bytes) -> None:
    info = zipfile.ZipInfo(arcname, date_time=time.localtime(time.time())[:6])
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    zf.writestr(info, data)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def build_portable() -> Path:
    """绿色便携包：dist/WallpaperStudio + 启动脚本 + 使用说明。"""
    dist_dir = ROOT / "dist" / "WallpaperStudio"
    if not (dist_dir / "WallpaperStudio.exe").is_file():
        raise SystemExit("未找到 dist/WallpaperStudio/WallpaperStudio.exe，请先按 README 打包。")
    out = RELEASE_DIR / f"WallpaperStudio-{VERSION}-win64.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as zf:
        _add_text(zf, "WallpaperStudio/启动壁语.bat", PORTABLE_BAT.encode("ascii"))
        usage = USAGE_TEXT.replace("\r\n", "\n").replace("\n", "\r\n")
        _add_text(zf, "WallpaperStudio/使用说明.txt", b"\xef\xbb\xbf" + usage.encode("utf-8"))
        for f in sorted(dist_dir.rglob("*")):
            if not f.is_file():
                continue
            rel = f.relative_to(dist_dir).as_posix()
            zf.write(f, f"WallpaperStudio/{rel}")
    return out


def build_source() -> Path:
    """GitHub 源码包：干净仓库目录 + zip（顶层均为 WallpaperStudio/）。"""
    if GITHUB_DIR.parent.exists():
        shutil.rmtree(GITHUB_DIR.parent)
    GITHUB_DIR.mkdir(parents=True)
    for item in SOURCE_ITEMS:
        _copy_item(ROOT / item, GITHUB_DIR / item)
    (GITHUB_DIR / "tools").mkdir(parents=True, exist_ok=True)
    for name in SOURCE_TOOLS:
        src = ROOT / "tools" / name
        if src.is_file():
            shutil.copy2(src, GITHUB_DIR / "tools" / name)

    out = RELEASE_DIR / f"WallpaperStudio-{VERSION}-source.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as zf:
        for f in sorted(GITHUB_DIR.rglob("*")):
            if not f.is_file():
                continue
            rel = f.relative_to(GITHUB_DIR).as_posix()
            zf.write(f, f"WallpaperStudio/{rel}")
    return out


def build_snapshot() -> Path:
    """原版完整快照：项目当前内容（含 dist）复制一份并压缩。"""
    snap_name = f"WallpaperStudio-v{VERSION}-{TODAY}"
    snap = BACKUP_DIR / snap_name
    if snap.exists():
        shutil.rmtree(snap)
    snap.mkdir(parents=True)
    for item in SNAPSHOT_ITEMS:
        _copy_item(ROOT / item, snap / item)
    out = BACKUP_DIR / f"{snap_name}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as zf:
        for f in sorted(snap.rglob("*")):
            if not f.is_file():
                continue
            rel = f.relative_to(snap).as_posix()
            zf.write(f, f"{snap_name}/{rel}")
    return out


def main() -> int:
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    print(f"壁语 {VERSION} · {TODAY}")
    print("生成 GitHub 源码包 …")
    source_zip = build_source()
    print("生成绿色便携包 …")
    portable_zip = build_portable()
    print("生成原版完整备份 …")
    backup_zip = build_snapshot()

    sums = []
    for p in (portable_zip, source_zip, backup_zip):
        sums.append(f"{_sha256(p)}  {p.name}")
    sums_path = RELEASE_DIR / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(sums) + "\n", encoding="utf-8")

    print("\n完成：")
    for p in (portable_zip, source_zip, sums_path, backup_zip, backup_zip.with_suffix("")):
        if p.is_dir():
            size = sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
            print(f"  {p}  ({size / 1048576:.1f} MB)")
        else:
            print(f"  {p}  ({p.stat().st_size / 1048576:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
