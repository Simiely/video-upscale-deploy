# -*- coding: utf-8 -*-
"""ui.theme —— 设计令牌与 DPI / 字体基础设施。

这是 UI 层唯一的「颜色 / 字号 / 缩放」来源：
  * 颜色按角色收在 Theme 里，模块级常量只是兼容别名；
  * S()/f()/mono() 都读本模块的 SCALE/UIFONT/MONOFONT，
    因此 init_scaling() 只需改这一处，所有控件同步生效。

约定：本模块不 import 任何业务代码。
"""
from dataclasses import dataclass
from tkinter import font as tkfont


@dataclass(frozen=True)
class Theme:
    """深色极简主题的颜色角色。"""

    bg: str = "#15171c"          # 页面底色
    card: str = "#232730"        # 卡片
    card2: str = "#2b303b"       # 卡片内控件
    border: str = "#353b47"      # 描边
    hover: str = "#333a47"       # 悬停
    text: str = "#eef1f5"        # 主文字
    text2: str = "#9aa3b2"       # 次文字
    blue: str = "#4a9eff"        # 强调蓝
    purple: str = "#b389f0"      # 强调紫
    teal: str = "#34d3b0"        # 强调青
    green: str = "#3fb950"
    amber: str = "#e3b341"
    red: str = "#f85149"
    dark_text: str = "#0b1220"   # 亮底上的深色字
    muted: str = "#5b6270"       # 日志 dim / 次要说明
    disabled: str = "#7d8797"    # 禁用按钮文字（比 muted 更清楚，保证可读）


THEME = Theme()

# 兼容别名：现有调用点继续 `from ui_kit import CARD` 等。
# 新代码优先用 THEME.card 这类角色名，避免再散落颜色字面量。
BG = THEME.bg
CARD = THEME.card
CARD2 = THEME.card2
BORDER = THEME.border
HOVER = THEME.hover
TXT = THEME.text
TXT2 = THEME.text2
BLUE = THEME.blue
PURP = THEME.purple
TEAL = THEME.teal
GREEN = THEME.green
AMBER = THEME.amber
RED = THEME.red
DARKTX = THEME.dark_text
MUTED = THEME.muted
DISABLED = THEME.disabled

SCALE = 1.0                     # DPI 缩放系数（init_scaling 里按实际 DPI 计算）
UIFONT = "Microsoft YaHei UI"
MONOFONT = "Consolas"


def S(v):
    """逻辑像素 → 实际像素（按 DPI 缩放）。"""
    return max(1, int(round(v * SCALE)))


def f(pt, bold=False):
    """UI 字体（字号为磅值，随 tk scaling 自动放大）。"""
    return (UIFONT, pt, "bold") if bold else (UIFONT, pt)


def mono(pt):
    """等宽字体（日志区）。"""
    return (MONOFONT, pt)


# ---------------------------------------------------------------- 颜色工具
def _hex2rgb(h):
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _rgb2hex(r, g, b):
    return "#%02x%02x%02x" % (max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)))


def mix(c1, c2, t):
    """按 t（0..1）在两色间线性插值。"""
    a, b = _hex2rgb(c1), _hex2rgb(c2)
    return _rgb2hex(*[int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3)])


def lighten(c, t=0.12):
    """提亮颜色（悬停态用）。"""
    return mix(c, "#ffffff", t)


# ---------------------------------------------------------------- 启动期基础设施
def enable_dpi_awareness():
    """开启进程级 DPI 感知（必须在创建 Tk 窗口之前调用，否则高分屏发虚）。"""
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            import ctypes
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass      # 两种 API 都不可用（非 Windows / 老系统）：DPI 感知只是"更清晰"，
                      # 拿不到就用系统默认缩放，绝不能让启动失败在这里


def pick_font():
    """挑一个本机存在的中文 UI 字体。"""
    try:
        fams = set(tkfont.families())
    except Exception:
        return "TkDefaultFont"
    for name in ("Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Segoe UI"):
        if name in fams:
            return name
    return "TkDefaultFont"


def init_scaling(root):
    """按实际 DPI 设定 SCALE / tk scaling / UI 字体（必须在建控件前调用）。"""
    global SCALE, UIFONT, MONOFONT
    try:
        SCALE = root.winfo_fpixels("1i") / 96.0
    except Exception:
        SCALE = 1.0
    try:
        root.tk.call("tk", "scaling", root.winfo_fpixels("1i") / 72.0)
    except Exception:
        pass      # 个别 Tk 构建/主题里这条调用会失败。字号本身靠磅值交给 Tk 缩放，
                  # 拿不到 scaling 只是比例略不准，不值得为它中断启动
    UIFONT = pick_font()
    try:
        MONOFONT = "Consolas" if "Consolas" in set(tkfont.families()) else "Courier New"
    except Exception:
        MONOFONT = "Courier New"
