"""界面配色、主题（浅色 / 深色 / 跟随系统）与全局样式表。"""
from __future__ import annotations

import winreg

THEME_MODES = ("auto", "light", "dark")
MODE_LABELS = {"auto": "跟随系统", "light": "浅色模式", "dark": "深色模式"}

# 深色与浅色两套语义色板，QSS 与自绘控件都只引用这里的键
DARK: dict[str, str] = {
    "bg": "#0d0f13",
    "sidebar": "#12141a",
    "sidebar_border": "#1b1f28",
    "sidebar_hover": "#1a1e27",
    "sidebar_sel_bg": "rgba(109, 139, 255, 0.16)",
    "brand_title": "#ffffff",
    "brand_sub": "#77808f",
    "section": "#626b7c",
    "side_text": "#a9b1c1",
    "side_text_sel": "#ffffff",
    "side_count": "#667085",
    "side_count_sel": "#b9c6ff",
    "addcat_text": "#77808f",
    "addcat_border": "#2a303c",
    "addcat_hover_text": "#cfd7e6",
    "addcat_hover_border": "#414b60",
    "addcat_hover_bg": "#171b23",
    "foot_bg": "#15181f",
    "foot_border": "#1f242e",
    "foot_title": "#b7c0d0",
    "foot_sub": "#77808f",
    "title": "#ffffff",
    "sub": "#77808f",
    "muted": "#77808f",
    "panel_bg": "#151920",
    "panel_border": "#1f2530",
    "panel_title": "#f3f6fb",
    "row_title": "#e8edf5",
    "row_desc": "#77808f",
    "row_value": "#97a1b3",
    "divider": "#1e242e",
    "card_bg": "#161a21",
    "card_border": "#1f2530",
    "card_hover_bg": "#1a1f29",
    "card_hover_border": "#2c3442",
    "card_cur_bg": "#171d2c",
    "card_cur_border": "#6d8bff",
    "card_title": "#eef2f8",
    "card_sub": "#7c8698",
    "input_bg": "#151920",
    "input_border": "#232935",
    "input_focus_border": "#4a60c4",
    "input_focus_bg": "#171b24",
    "input_text": "#e8edf5",
    "input_sel": "#3d55b8",
    "lineedit_bg": "#11151c",
    "lineedit_border": "#2a3140",
    "lineedit_focus": "#566fd6",
    "lineedit_text": "#eef1f6",
    "btn_bg": "#1d222c",
    "btn_border": "#2b323f",
    "btn_text": "#dce3f0",
    "btn_hover_bg": "#262d3a",
    "btn_hover_border": "#3a4457",
    "btn_pressed_bg": "#1a1f29",
    "btn_disabled_text": "#5c6576",
    "btn_disabled_bg": "#181c24",
    "btn_disabled_border": "#232833",
    "ghost_bg": "#1a1f28",
    "ghost_border": "#2a3140",
    "ghost_text": "#d5dce9",
    "ghost_hover_bg": "#232936",
    "ghost_hover_border": "#3c475c",
    "ghost_hover_text": "#ffffff",
    "status_btn_border": "#262c37",
    "status_btn_text": "#a9b1c1",
    "status_btn_hover_bg": "#1c212b",
    "status_btn_hover_text": "#ffffff",
    "status_btn_hover_border": "#3a4457",
    "accent": "#6d8bff",
    "accent2": "#9a7bff",
    "accent_hover_a": "#7d98ff",
    "accent_hover_b": "#a288ff",
    "accent_press_a": "#5f7bef",
    "accent_press_b": "#8368ef",
    "link_hover": "#a9bcff",
    "danger_link": "#ff8790",
    "danger_link_hover": "#ffb0b6",
    "current_name": "#ffffff",
    "current_state": "#77808f",
    "statusbar_bg": "#11141a",
    "statusbar_border": "#1c212a",
    "status_text": "#9aa3b4",
    "green": "#4cd28a",
    "amber": "#f5b14c",
    "dot_idle": "#556072",
    "danger": "#ff5f6d",
    "toast_bg": "#232a38",
    "toast_border": "#3a4560",
    "toast_text": "#ffffff",
    "empty_title": "#e9eef7",
    "empty_desc": "#77808f",
    "scroll_handle": "#2a3140",
    "scroll_handle_hover": "#3b4557",
    "menu_bg": "#191d26",
    "menu_border": "#2a3140",
    "menu_text": "#dbe2ef",
    "menu_sel_bg": "#263048",
    "menu_sel_text": "#ffffff",
    "menu_disabled": "#5c6576",
    "menu_sep": "#262d3a",
    "tooltip_bg": "#1d222c",
    "tooltip_text": "#e8edf5",
    "tooltip_border": "#2e3645",
    "dialog_bg": "#161a22",
    "msg_text": "#e8edf5",
    "switch_off": "#2a303c",
    "theme_btn_bg": "#1a1f28",
    "theme_btn_border": "#2a3140",
    "theme_btn_text": "#c3ccdb",
    "theme_btn_sel_bg": "#27325c",
    "theme_btn_sel_border": "#6d8bff",
    "theme_btn_sel_text": "#ffffff",
    "icon_btn": "#cdd6e6",
    "icon_muted": "#7c8698",
    "icon_side": "#a9b1c1",
    "icon_side_sel": "#ffffff",
    "icon_ok": "#a7e8c2",
    "icon_danger": "#ff9aa2",
    "icon_accent": "#93a9ff",
}

LIGHT: dict[str, str] = {
    "bg": "#f3f5fa",
    "sidebar": "#e9edf5",
    "sidebar_border": "#d8dfeb",
    "sidebar_hover": "#dfe6f2",
    "sidebar_sel_bg": "rgba(79, 110, 247, 0.14)",
    "brand_title": "#141a26",
    "brand_sub": "#6b7688",
    "section": "#7b8598",
    "side_text": "#465066",
    "side_text_sel": "#1b2440",
    "side_count": "#7b8598",
    "side_count_sel": "#3d56d8",
    "addcat_text": "#6b7688",
    "addcat_border": "#c3ccda",
    "addcat_hover_text": "#2a3550",
    "addcat_hover_border": "#93a3c4",
    "addcat_hover_bg": "#dfe6f2",
    "foot_bg": "#ffffff",
    "foot_border": "#dde4ef",
    "foot_title": "#33405a",
    "foot_sub": "#6b7688",
    "title": "#141a26",
    "sub": "#6b7688",
    "muted": "#6b7688",
    "panel_bg": "#ffffff",
    "panel_border": "#dde4ef",
    "panel_title": "#1a2233",
    "row_title": "#1e2738",
    "row_desc": "#6b7688",
    "row_value": "#4d5a70",
    "divider": "#e6ebf3",
    "card_bg": "#ffffff",
    "card_border": "#dfe5ef",
    "card_hover_bg": "#f7f9fd",
    "card_hover_border": "#b9c6dd",
    "card_cur_bg": "#eef2ff",
    "card_cur_border": "#4f6ef7",
    "card_title": "#161e2e",
    "card_sub": "#6b7688",
    "input_bg": "#ffffff",
    "input_border": "#d5ddea",
    "input_focus_border": "#4f6ef7",
    "input_focus_bg": "#ffffff",
    "input_text": "#1a2233",
    "input_sel": "#b9c6ff",
    "lineedit_bg": "#ffffff",
    "lineedit_border": "#cfd8e6",
    "lineedit_focus": "#4f6ef7",
    "lineedit_text": "#1a2233",
    "btn_bg": "#ffffff",
    "btn_border": "#d2dae8",
    "btn_text": "#26324a",
    "btn_hover_bg": "#eef2f9",
    "btn_hover_border": "#aebbd3",
    "btn_pressed_bg": "#e2e8f2",
    "btn_disabled_text": "#a8b1c0",
    "btn_disabled_bg": "#f2f4f8",
    "btn_disabled_border": "#e1e6ee",
    "ghost_bg": "#f2f5fa",
    "ghost_border": "#d5ddea",
    "ghost_text": "#26324a",
    "ghost_hover_bg": "#e7edf7",
    "ghost_hover_border": "#aebbd3",
    "ghost_hover_text": "#111827",
    "status_btn_border": "#d5ddea",
    "status_btn_text": "#4a566d",
    "status_btn_hover_bg": "#e9eef7",
    "status_btn_hover_text": "#141a26",
    "status_btn_hover_border": "#aebbd3",
    "accent": "#4f6ef7",
    "accent2": "#7c5cf5",
    "accent_hover_a": "#627ffb",
    "accent_hover_b": "#8d70fa",
    "accent_press_a": "#3f5be0",
    "accent_press_b": "#6b4ce0",
    "link_hover": "#2f49c9",
    "danger_link": "#d23c4c",
    "danger_link_hover": "#a92a38",
    "current_name": "#141a26",
    "current_state": "#6b7688",
    "statusbar_bg": "#ffffff",
    "statusbar_border": "#dfe5ef",
    "status_text": "#566176",
    "green": "#1a9c63",
    "amber": "#c27a12",
    "dot_idle": "#a3adbd",
    "danger": "#e04a58",
    "toast_bg": "#243049",
    "toast_border": "#3a4c74",
    "toast_text": "#ffffff",
    "empty_title": "#1a2233",
    "empty_desc": "#6b7688",
    "scroll_handle": "#c6cfdd",
    "scroll_handle_hover": "#a5b1c5",
    "menu_bg": "#ffffff",
    "menu_border": "#d5ddea",
    "menu_text": "#26324a",
    "menu_sel_bg": "#e4ebfb",
    "menu_sel_text": "#141a26",
    "menu_disabled": "#a8b1c0",
    "menu_sep": "#e4e9f1",
    "tooltip_bg": "#1d2433",
    "tooltip_text": "#f1f4fa",
    "tooltip_border": "#2c3648",
    "dialog_bg": "#ffffff",
    "msg_text": "#1a2233",
    "switch_off": "#c3cbd9",
    "theme_btn_bg": "#f2f5fa",
    "theme_btn_border": "#d5ddea",
    "theme_btn_text": "#465268",
    "theme_btn_sel_bg": "#e1e9ff",
    "theme_btn_sel_border": "#4f6ef7",
    "theme_btn_sel_text": "#1b2f8a",
    "icon_btn": "#3c4860",
    "icon_muted": "#7b8598",
    "icon_side": "#5d6980",
    "icon_side_sel": "#1b2440",
    "icon_ok": "#1a8f5c",
    "icon_danger": "#d23c4c",
    "icon_accent": "#4f6ef7",
}

PALETTES: dict[str, dict[str, str]] = {"dark": DARK, "light": LIGHT}

_mode = "auto"
_effective = "dark"
_current: dict[str, str] = dict(DARK)
QSS = ""

# 兼容旧代码：模块级颜色常量始终指向“当前生效主题”，切换主题时刷新
BG = SIDEBAR = PANEL = CARD = BORDER = TEXT = TEXT_2 = MUTED = ""
ACCENT = ACCENT_2 = GREEN = AMBER = DANGER = SWITCH_OFF = ICON_BTN = ICON_MUTED = ""
for _k, _v in DARK.items():
    globals()[_k.upper()] = _v


def _update_globals() -> None:
    g = globals()
    for k, v in _current.items():
        g[k.upper()] = v


def repolish(widget) -> None:
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


def system_scheme() -> str:
    """读取 Windows“默认应用模式”：浅色返回 light，否则 dark。"""
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as key:
            light = int(winreg.QueryValueEx(key, "AppsUseLightTheme")[0])
            return "light" if light else "dark"
    except Exception:
        return "dark"


def resolve(mode: str | None) -> str:
    mode = mode if mode in THEME_MODES else "auto"
    if mode == "auto":
        return system_scheme()
    return mode


def effective() -> str:
    return _effective


def is_dark() -> bool:
    return _effective == "dark"


def palette() -> dict[str, str]:
    return _current


def color(key: str) -> str:
    return _current.get(key, "#888888")


def icon_color(key: str) -> str:
    """给 SVG 图标取当前主题下的颜色，key 形如 btn / ok / danger / muted。"""
    return _current.get(f"icon_{key}", _current.get("icon_btn", "#cdd6e6"))


def _build_qss(p: dict[str, str]) -> str:
    is_dark = p is DARK
    handle = p["scroll_handle"]
    return f"""
* {{ outline: none; }}
QWidget {{
    color: {p['row_title']};
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", sans-serif;
    font-size: 13px;
}}
QMainWindow, #Root {{ background: {p['bg']}; }}
#Sidebar {{
    background: {p['sidebar']};
    border-right: 1px solid {p['sidebar_border']};
}}
#BrandTitle {{ font-size: 19px; font-weight: 700; letter-spacing: 2px; color: {p['brand_title']}; }}
#BrandSub {{ font-size: 11px; color: {p['brand_sub']}; letter-spacing: 1px; }}
#SectionLabel {{ color: {p['section']}; font-size: 11px; font-weight: 600; letter-spacing: 1px; padding: 4px 6px; }}
#SideItem {{
    border-radius: 10px;
    background: transparent;
}}
#SideItem:hover {{ background: {p['sidebar_hover']}; }}
#SideItem[selected="true"] {{ background: {p['sidebar_sel_bg']}; }}
#SideItemText {{ color: {p['side_text']}; font-size: 13px; background: transparent; }}
#SideItem[selected="true"] #SideItemText {{ color: {p['side_text_sel']}; font-weight: 600; }}
#SideItemCount {{ color: {p['side_count']}; font-size: 11px; background: transparent; }}
#SideItem[selected="true"] #SideItemCount {{ color: {p['side_count_sel']}; }}
#AddCatBtn {{
    text-align: left;
    padding: 9px 14px;
    color: {p['addcat_text']};
    background: transparent;
    border: 1px dashed {p['addcat_border']};
    border-radius: 10px;
    font-size: 12.5px;
}}
#AddCatBtn:hover {{ color: {p['addcat_hover_text']}; border-color: {p['addcat_hover_border']}; background: {p['addcat_hover_bg']}; }}
#SidebarFoot {{
    background: {p['foot_bg']};
    border: 1px solid {p['foot_border']};
    border-radius: 12px;
}}
#FootTitle {{ color: {p['foot_title']}; font-size: 12px; font-weight: 600; background: transparent; }}
#FootSub {{ color: {p['foot_sub']}; font-size: 11px; background: transparent; }}

#PageTitle {{ font-size: 24px; font-weight: 700; color: {p['title']}; }}
#PageSub {{ color: {p['sub']}; font-size: 13px; }}

QLineEdit#Search {{
    background: {p['input_bg']};
    border: 1px solid {p['input_border']};
    border-radius: 11px;
    padding: 9px 10px;
    color: {p['input_text']};
    selection-background-color: {p['input_sel']};
    selection-color: {'#ffffff' if is_dark else '#1a2233'};
}}
QLineEdit#Search:focus {{ border-color: {p['input_focus_border']}; background: {p['input_focus_bg']}; }}

QPushButton {{
    background: {p['btn_bg']};
    border: 1px solid {p['btn_border']};
    border-radius: 9px;
    padding: 7px 16px;
    color: {p['btn_text']};
}}
QPushButton:hover {{ background: {p['btn_hover_bg']}; border-color: {p['btn_hover_border']}; }}
QPushButton:pressed {{ background: {p['btn_pressed_bg']}; }}
QPushButton:disabled {{ color: {p['btn_disabled_text']}; background: {p['btn_disabled_bg']}; border-color: {p['btn_disabled_border']}; }}

QPushButton#Primary {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {p['accent']}, stop:1 {p['accent2']});
    border: none;
    border-radius: 11px;
    padding: 10px 18px;
    color: #ffffff;
    font-weight: 600;
    font-size: 13px;
}}
QPushButton#Primary:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {p['accent_hover_a']}, stop:1 {p['accent_hover_b']});
}}
QPushButton#Primary:pressed {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {p['accent_press_a']}, stop:1 {p['accent_press_b']});
}}
QPushButton#Primary:disabled {{ color: #dbe2f5; background: {p['ghost_bg']}; }}

QPushButton#Ghost {{
    background: {p['ghost_bg']};
    border: 1px solid {p['ghost_border']};
    border-radius: 10px;
    padding: 8px 14px;
    color: {p['ghost_text']};
}}
QPushButton#Ghost:hover {{ background: {p['ghost_hover_bg']}; border-color: {p['ghost_hover_border']}; color: {p['ghost_hover_text']}; }}
QPushButton#Ghost:disabled {{ color: {p['btn_disabled_text']}; background: {p['btn_disabled_bg']}; border-color: {p['btn_disabled_border']}; }}

QPushButton#StatusBtn {{
    background: transparent;
    border: 1px solid {p['status_btn_border']};
    border-radius: 8px;
    padding: 5px 12px;
    color: {p['status_btn_text']};
    font-size: 12px;
}}
QPushButton#StatusBtn:hover {{ background: {p['status_btn_hover_bg']}; color: {p['status_btn_hover_text']}; border-color: {p['status_btn_hover_border']}; }}

QPushButton#LinkBtn {{
    background: transparent;
    border: none;
    padding: 4px 2px;
    color: {p['accent']};
    font-size: 12.5px;
}}
QPushButton#LinkBtn:hover {{ color: {p['link_hover']}; }}
QPushButton#DangerLink {{
    background: transparent;
    border: none;
    padding: 4px 2px;
    color: {p['danger_link']};
    font-size: 12.5px;
}}
QPushButton#DangerLink:hover {{ color: {p['danger_link_hover']}; }}

QPushButton#ThemeOpt {{
    background: {p['theme_btn_bg']};
    border: 1px solid {p['theme_btn_border']};
    border-radius: 10px;
    padding: 7px 12px;
    color: {p['theme_btn_text']};
    font-size: 12.5px;
}}
QPushButton#ThemeOpt:hover {{ border-color: {p['theme_btn_sel_border']}; color: {p['theme_btn_sel_text']}; }}
QPushButton#ThemeOpt:checked {{
    background: {p['theme_btn_sel_bg']};
    border: 1px solid {p['theme_btn_sel_border']};
    color: {p['theme_btn_sel_text']};
    font-weight: 600;
}}

#Card {{
    background: {p['card_bg']};
    border: 1px solid {p['card_border']};
    border-radius: 16px;
}}
#Card:hover {{ background: {p['card_hover_bg']}; border-color: {p['card_hover_border']}; }}
#Card[current="true"] {{ border: 1px solid {p['card_cur_border']}; background: {p['card_cur_bg']}; }}
#CardTitle {{ font-size: 13.5px; font-weight: 600; color: {p['card_title']}; background: transparent; }}
#CardSub {{ font-size: 11.5px; color: {p['card_sub']}; background: transparent; }}

#KindBadge {{
    background: rgba(10, 12, 18, 0.72);
    border-radius: 8px;
    padding: 3px 8px;
    font-size: 11px;
    color: #dfe6f5;
}}
#KindBadge[kind="dynamic"] {{ background: rgba(120, 98, 255, 0.86); color: #ffffff; }}
#KindBadge[kind="static"] {{ background: rgba(18, 22, 30, 0.78); color: #c8d0df; }}
#CurrentBadge {{
    background: rgba(76, 210, 138, 0.94);
    border-radius: 8px;
    padding: 3px 9px;
    font-size: 11px;
    font-weight: 700;
    color: #052211;
}}
QPushButton#ApplyBtn {{
    background: rgba(9, 11, 16, 0.80);
    border: 1px solid rgba(255, 255, 255, 0.22);
    border-radius: 10px;
    padding: 7px 18px;
    color: #ffffff;
    font-weight: 600;
    font-size: 12.5px;
}}
QPushButton#ApplyBtn:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #6d8bff, stop:1 #9378ff);
    border-color: transparent;
}}
QPushButton#CircleBtn {{
    background: rgba(9, 11, 16, 0.72);
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 14px;
    padding: 0px;
}}
QPushButton#CircleBtn:hover {{ background: rgba(36, 44, 62, 0.95); border-color: rgba(255, 255, 255, 0.3); }}
QPushButton#CircleBtn[danger="true"]:hover {{ background: #e04756; border-color: #ff8b95; }}

#Panel {{
    background: {p['panel_bg']};
    border: 1px solid {p['panel_border']};
    border-radius: 16px;
}}
#PanelTitle {{ font-size: 14px; font-weight: 700; color: {p['panel_title']}; background: transparent; }}
#PanelSub {{ font-size: 12px; color: {p['muted']}; background: transparent; }}
#RowTitle {{ font-size: 13.5px; font-weight: 600; color: {p['row_title']}; background: transparent; }}
#RowDesc {{ font-size: 12px; color: {p['row_desc']}; background: transparent; }}
#RowValue {{ font-size: 12px; color: {p['row_value']}; background: transparent; }}
#Divider {{ background: {p['divider']}; border: none; max-height: 1px; min-height: 1px; }}
#CurrentName {{ font-size: 15px; font-weight: 700; color: {p['current_name']}; background: transparent; }}
#CurrentState {{ font-size: 12px; color: {p['current_state']}; background: transparent; }}

#StatusBar {{
    background: {p['statusbar_bg']};
    border-top: 1px solid {p['statusbar_border']};
}}
#StatusText {{ color: {p['status_text']}; font-size: 12.5px; }}
#Dot {{ border-radius: 4px; }}
#Dot[level="play"] {{ background: {p['green']}; }}
#Dot[level="paused"] {{ background: {p['amber']}; }}
#Dot[level="idle"] {{ background: {p['dot_idle']}; }}
#Dot[level="static"] {{ background: {p['accent']}; }}
#Dot[level="error"] {{ background: {p['danger']}; }}

#Toast {{
    background: {p['toast_bg']};
    border: 1px solid {p['toast_border']};
    border-radius: 12px;
    padding: 10px 18px;
    color: {p['toast_text']};
    font-size: 13px;
}}

#EmptyTitle {{ font-size: 18px; font-weight: 700; color: {p['empty_title']}; background: transparent; }}
#EmptyDesc {{ font-size: 13px; color: {p['empty_desc']}; background: transparent; }}

QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px 0 2px 0; }}
QScrollBar::handle:vertical {{ background: {handle}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {p['scroll_handle_hover']}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle:horizontal {{ background: {handle}; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0px; }}

QMenu {{
    background: {p['menu_bg']};
    border: 1px solid {p['menu_border']};
    border-radius: 10px;
    padding: 6px;
}}
QMenu::item {{ padding: 8px 28px 8px 12px; border-radius: 7px; color: {p['menu_text']}; background: transparent; }}
QMenu::item:selected {{ background: {p['menu_sel_bg']}; color: {p['menu_sel_text']}; }}
QMenu::item:disabled {{ color: {p['menu_disabled']}; }}
QMenu::separator {{ height: 1px; background: {p['menu_sep']}; margin: 5px 8px; }}
QMenu::indicator {{ width: 0px; }}

QToolTip {{
    background: {p['tooltip_bg']};
    color: {p['tooltip_text']};
    border: 1px solid {p['tooltip_border']};
    padding: 5px 8px;
}}

QDialog, QMessageBox, QInputDialog {{ background: {p['dialog_bg']}; }}
QMessageBox QLabel {{ color: {p['msg_text']}; font-size: 13.5px; }}
QLineEdit {{
    background: {p['lineedit_bg']};
    border: 1px solid {p['lineedit_border']};
    border-radius: 8px;
    padding: 7px 10px;
    color: {p['lineedit_text']};
    selection-background-color: {p['input_sel']};
    selection-color: {'#ffffff' if is_dark else '#1a2233'};
}}
QLineEdit:focus {{ border-color: {p['lineedit_focus']}; }}
"""


def apply(app, mode: str | None = "auto") -> str:
    """应用主题到整个应用，返回实际生效的明暗（light / dark）。"""
    global _mode, _effective, _current, QSS
    _mode = mode if mode in THEME_MODES else "auto"
    _effective = resolve(_mode)
    _current = PALETTES[_effective]
    _update_globals()
    QSS = _build_qss(_current)
    if app is not None:
        app.setStyleSheet(QSS)
    return _effective


# 模块导入时初始化一次默认（深色）样式表
QSS = _build_qss(_current)
