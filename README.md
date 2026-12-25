# 壁语（WallpaperStudio）— Windows 本地壁纸软件

纯本地运行的 Windows 桌面壁纸工具：静态壁纸一键设置，动态壁纸（MP4 / GIF）自动截取一帧作为电脑的静态壁纸（保底），软件退出、暂停、锁屏、全屏游戏或休眠时都能露出同一张保底图。**不需要联网、不需要登录、没有云数据库。**

![壁纸库（深色）](docs/screenshots/library.png)

## 快速开始

| 场景 | 做法 |
| --- | --- |
| 拿到便携包（推荐给普通用户） | 解压 `WallpaperStudio-1.0.0-win64.zip` 到任意文件夹，双击其中的 `启动壁语.bat` 或 `WallpaperStudio.exe`（无需安装 Python） |
| 本机已打包 | 双击项目根目录的 `启动壁语.bat` |
| 直接运行 | 双击 `dist\WallpaperStudio\WallpaperStudio.exe` |
| 源码运行 | 用安装了依赖的 Python 执行 `python run.py` |

首次运行会自动导入 7 张内置示例壁纸（3 张静态 JPG、2 张 GIF、2 张 MP4，分属“自然风景”“抽象霓虹”两个分类）。打开后点卡片上的“设为壁纸”即可使用；首次启动不会主动替换你当前的桌面壁纸。

> 提示：动态壁纸播放时，**系统桌面壁纸本身就是那张保底静态图**，动态画面由挂载在桌面图标下层（WorkerW）的全屏窗口显示。所以任务栏开着“显示桌面”、切到锁屏、进入全屏游戏、软件被退出时，看到的都是同一张图，不会黑屏或穿帮。

## 功能清单

- **静态壁纸**：导入 JPG / PNG / BMP / WebP，点击卡片上的“使用”立即设为桌面壁纸。
- **动态壁纸**：导入 MP4 / GIF，设为当前后自动播放并循环，同时截取一帧保存为保底静态图并写进系统壁纸。
  - 截图失败（如首帧黑屏）会自动重试；也可以在托盘菜单或设置页点“重新截取保底图”。
- **浅色 / 深色 / 跟随系统**：设置页“外观”里可一键切换浅色或深色界面，或选择“跟随系统”让壁语跟随 Windows 的应用主题自动切换；选择会保存，重启后仍生效。
- **桌面快捷方式**：设置页“桌面快捷方式”里点一下即可在桌面生成（或更新）「壁语」快捷方式；由 Windows 自带的 ShellLink 接口在本进程内直接创建（不启动子进程、不会触发安全软件拦截），也可以命令行执行 `WallpaperStudio.exe --create-shortcut`（成功返回 0，失败返回 2）。
- **首页展示与分类**：壁纸以卡片流展示；内置“全部 / 静态壁纸 / 动态壁纸”，可新建、重命名、删除自定义分类；支持按标题搜索。
- **导入与删除**：右上角“导入壁纸”可一次选多个文件，后台逐个处理；每张卡片有删除按钮（只删库内副本，不动你原始文件）。
- **运行场景（设置页 / 托盘菜单）**：
  - 检测到全屏应用（游戏、全屏视频）时暂停动态壁纸，退出全屏自动恢复；
  - 锁屏或休眠时暂停，解锁 / 唤醒后自动恢复；
  - 省电模式：仅显示保底静态图，不播放动画；
  - 静默模式：不弹气泡通知。播放器不创建音频输出，壁纸本身没有声音、也不占用音频设备。
- **开机自启动**：设置页一个开关即可，写入当前用户的注册表启动项，不需要管理员权限；开机后静默驻留系统托盘，不弹主窗口。
- **托盘常驻**：关闭主窗口只是隐藏到托盘，动态壁纸继续播放；托盘菜单可打开主界面、暂停/继续、重新截取保底图、退出。
- **设置不丢失**：当前壁纸、播放/暂停状态、主题、4 个场景开关、开机自启、自定义分类、窗口大小全部保存在本地磁盘，重启电脑或重新打开软件都会还原（包括恢复保底图并挂载动态壁纸）。
- **单实例**：重复启动只会唤起已运行的主窗口，不会同时跑两份。

## 第一版不做的事

- 在线壁纸商店、壁纸下载、账号登录、云同步、云数据库
- 手机端、网页端、服务器部署、在线自动更新
- 付费会员与授权
- 壁纸编辑（裁剪/滤镜/调色）与社区分享
- 多显示器复杂联动（当前仅作用于主显示器）
- 音效、鼠标交互、粒子特效类“真·动态壁纸”
- 锁屏壁纸单独设置（锁屏继续显示保底静态图）

## 界面截图

| 壁纸库（浅色） | 设置页（浅色） |
| --- | --- |
| ![壁纸库浅色](docs/screenshots/library-light.png) | ![设置浅色](docs/screenshots/settings-light.png) |

| 设置页（深色） | 动态壁纸实际效果 |
| --- | --- |
| ![设置深色](docs/screenshots/settings.png) | ![桌面](docs/screenshots/desktop-dynamic.png) |

## 流畅度与资源占用

针对“切换 / 导入时卡顿、占资源”做了一轮优化，自测里有对应的耗时与状态断言：

| 场景 | 之前 | 现在 |
| --- | --- | --- |
| 点击切换壁纸 | 界面线程同步调用系统接口约 **800ms**，窗口卡住 | 交给后台线程，点击后 **~10–80ms** 返回，界面不卡 |
| 导入大图 / 视频 | 界面线程复制、解码、生成缩略图，大文件时整窗卡住 | 后台线程复制 + 缩略图（一次打开同时取尺寸），点击后 **<1ms** 返回，带进度提示 |
| 动态壁纸兜底截图 | 额外再开一个播放器解码一路视频 | 直接复用主播放器送出的视频帧；主播放器无画面时才启用备用抓帧 |
| 视频封面探测 | 每个导入视频同时开播放器解码 | 排队逐个探测，拿到有效帧立即收尾 |
| 暂停 / 切场景时 | 解码器仍挂在后台 | 释放视频解码器与显存，恢复时重新加载；GIF 暂停解码 |
| 空闲 / 静态壁纸 / 暂停 | 每 1.5 秒轮询全屏和挂载 | 定时器完全停掉，0 轮询 |
| 音频管线 | 每个播放器都挂一路静音音频输出 | 不再创建音频输出 |
| 界面刷新 | 每次刷新都重新读盘解码所有封面 | 封面走 LRU 缓存；侧边栏分类未变化时只更新数量 |
| 打包体积 | 172 MB（Pillow 间接带入 numpy + OpenBLAS） | **143 MB**；启动不再加载 Pillow / numpy，首次导入图片时才按需加载 Pillow |

实测（打包版播放 1080p 动态壁纸）：工作集约 438 MB（其中 Intel 显卡驱动 / 硬件解码相关系统 DLL 占 170 MB 以上）、单核 CPU 约 12%，提交内存从约 1.1 GB 降到约 0.6 GB。

## 数据存放位置

所有数据都在 `%LOCALAPPDATA%\WallpaperStudio\`，卸载时删除该目录即可（不写系统目录，不改系统壁纸以外的设置）：

| 路径 | 内容 |
| --- | --- |
| `config.json` | 当前壁纸、暂停状态、主题（auto/light/dark）、4 个场景开关、窗口大小、首次运行标记 |
| `library.json` | 壁纸库条目与分类 |
| `wallpapers\` | 导入的壁纸副本（删除壁纸时删这里） |
| `thumbs\` | 缩略图与视频封面 |
| `fallback\` | 动态壁纸自动截取的保底静态图（`<id>.jpg`） |
| `cache\` | WebP 等格式转 JPG 后的静态壁纸缓存（导入时预生成） |
| `logs\` | 运行日志（排查问题用） |

系统层面只改三处：桌面壁纸（`HKCU\Control Panel\Desktop` 的填充方式 + `SPI_SETDESKWALLPAPER`）、开机自启动项（`HKCU\Software\Microsoft\Windows\CurrentVersion\Run\WallpaperStudio`，仅在你打开开关时写入，关闭即删除）、以及你主动点击“创建桌面快捷方式”时在桌面生成的 `壁语.lnk`。主题只读写本软件自己的配置文件，不会修改 Windows 的系统主题。

## 项目结构

```
WallpaperStudio/
├─ 启动壁语.bat                 双击启动打包好的程序
├─ run.py                       源码入口
├─ requirements.txt             运行依赖
├─ .gitignore                   Git 忽略规则（build/、dist/、缓存等）
├─ app/
│  ├─ main.py                   启动流程、单实例、托盘、锁屏/休眠/系统主题消息
│  ├─ main_window.py            主窗口：壁纸库页 / 设置页 / 状态栏
│  ├─ engine.py                 壁纸引擎：WorkerW 挂载、动态播放、保底截图、场景判定、后台 I/O 线程
│  ├─ winapi.py                 Win32 API 封装（ctypes）
│  ├─ store.py                  配置与壁纸库的本地持久化、导入准备
│  ├─ autostart.py              开机自启注册表读写
│  ├─ shortcut.py               在桌面创建 / 更新快捷方式（.lnk）
│  ├─ thumbs.py / imgutil.py    缩略图与图片工具（Pillow 延迟导入）
│  ├─ video_probe.py            视频封面抓取
│  ├─ widgets.py / theme.py / icons.py   自定义控件、深浅色主题与样式表、内联图标
│  ├─ tray.py                   系统托盘
│  └─ samples/                  内置示例壁纸与 manifest.json
├─ assets/                      应用图标
├─ tools/
│  ├─ make_samples.py           生成示例壁纸与图标（仅开发期）
│  ├─ selftest.py               自测脚本（90 项断言 + 截图）
│  └─ package_release.py        生成便携包、GitHub 源码包与原版备份
├─ docs/screenshots/            界面截图
└─ dist/WallpaperStudio/        本地打包产物（可直接分发，不提交 Git）
```

## 开发与自测

环境：Windows 10/11，Python 3.13，PySide6 6.12（Essentials + Addons），Pillow。

```bash
# 安装依赖（源码运行只需要这三个）
pip install -r requirements.txt

# 源码启动
python run.py

# 自测：验证保底图、WorkerW 挂载、暂停/省电/锁屏/全屏/重新截取、视频暂停释放解码器、
# 分类增删改、搜索、后台导入大图/webp/mp4、删除、自启注册表、浅色/深色/跟随系统主题、
# 桌面快捷方式等 90 项断言，并输出截图到 tools/preview/
python tools/selftest.py
```

> 自测说明：
> - 壁纸库与配置写入系统临时目录下的 `WallpaperStudio_selftest`（通过环境变量 `WALLPAPER_STUDIO_DATA` 隔离），**不会动你真实的壁纸库和设置**；
> - 运行过程会真实切换系统壁纸、短暂弹出全屏测试窗口、创建桌面快捷方式并写注册表，结束时全部还原（系统壁纸恢复为真实配置里当前正在用的壁纸，桌面快捷方式按测试前的状态恢复或删除）；
> - 请先退出正在运行的壁语再自测，避免两个实例争抢桌面壁纸层；源码版与打包版整轮耗时约 2 分钟。

## 重新打包

```bash
pyinstaller --noconfirm --clean --windowed --name WallpaperStudio ^
  --icon "assets\icon.ico" ^
  --add-data "<项目绝对路径>\app\samples;app\samples" ^
  --add-data "<项目绝对路径>\assets;assets" ^
  --paths "<项目绝对路径>" ^
  --exclude-module numpy --exclude-module scipy ^
  --distpath "<项目绝对路径>\dist" ^
  --workpath "<项目绝对路径>\build" ^
  --specpath "<项目绝对路径>\build" ^
  run.py
```

- `--add-data` 与 `--paths` 建议写绝对路径（PyInstaller 会相对 `--specpath` 解析相对路径）。
- `--exclude-module numpy` 很重要：Pillow 的类型标注会尝试导入 `numpy.typing`，不排除就会把 numpy + OpenBLAS 整套打进包里（多约 29MB、启动多占几十 MB 内存）；Pillow 对缺失 numpy 有兼容处理，不影响缩略图功能。
- 产物在 `dist\WallpaperStudio\`，整目录复制即可分发，目标机器无需安装 Python。

## 生成发布包与备份

```bash
python tools/package_release.py
```

产物都在项目上一级目录（工作区根目录）：

| 路径 | 用途 |
| --- | --- |
| `release\WallpaperStudio-1.0.0-win64.zip` | 绿色便携包，发给别人：解压后双击 `启动壁语.bat` 或 `WallpaperStudio.exe`，无需安装 Python |
| `release\WallpaperStudio-1.0.0-source.zip` | GitHub 源码包（不含 `dist` / `build` / 缓存，含 `.gitignore`、README、截图、示例素材） |
| `release\github\WallpaperStudio\` | 源码包对应的展开目录，可直接 `git init` 后推送到 GitHub |
| `release\SHA256SUMS.txt` | 三个压缩包的 SHA-256 校验值 |
| `backup\WallpaperStudio-v1.0.0-<日期>\` 及同名 `.zip` | 原版完整快照（源码 + 打包产物 + 文档） |

上传 GitHub 的最短路径：新建空仓库 → 在 `release\github\WallpaperStudio` 目录执行 `git init`、`git add .`、`git commit`、`git remote add origin <仓库地址>`、`git push -u origin main`；也可以把 `WallpaperStudio-1.0.0-source.zip` 解压后的文件直接上传。可运行的绿色包放到仓库的 Releases 页面即可。

## 已知限制

- 仅支持主显示器；多显示器扩展时副屏保持原有壁纸。
- 动态壁纸靠桌面图标下方的窗口显示，因此桌面图标会一直显示在动态画面之上（这是有意保留的，图标可用）。
- 仅支持 MP4 与 GIF；其他视频编码取决于系统自带的解码器。
- 动态壁纸本身始终静音，不提供声音播放。
- 未在物理重启后做自动化验证；持久化通过“退出后重新启动进程 + 读取磁盘文件”的方式回归，实际重启效果等价于以 `--autostart` 启动。
