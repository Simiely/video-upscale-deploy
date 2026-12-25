# -*- coding: utf-8 -*-
"""ui_kit —— 兼容门面：UI 组件已按职责拆到 ui/ 下。

本模块只做 re-export，新代码请直接 import ui 子模块。
"""
from ui.theme import (  # noqa: F401
    THEME, Theme,
    BG, CARD, CARD2, BORDER, HOVER, TXT, TXT2,
    BLUE, PURP, TEAL, GREEN, AMBER, RED, DARKTX, MUTED, DISABLED,
    S, f, mono, mix, lighten,
    enable_dpi_awareness, pick_font, init_scaling,
)
from ui.widgets import LogView, ScrollFrame  # noqa: F401
from ui.containers import Panel, RoundedFrame  # noqa: F401
from ui.controls import RButton, LinkButton, ProgressBar  # noqa: F401
from ui.dialogs import HINTS, ask_text  # noqa: F401
from ui.data import SettingsList, wrap_at_separators  # noqa: F401