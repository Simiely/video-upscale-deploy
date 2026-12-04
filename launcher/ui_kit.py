# -*- coding: utf-8 -*-
"""ui_kit —— 兼容门面：深色自绘控件库已按职责拆到 ui/ 下。

新代码请直接 import 具体模块：
  * ui/base.py        —— 圆角几何 + 小色块
  * ui/containers.py  —— 圆角卡片
  * ui/controls.py    —— 按钮 / 导航项 / 下拉 / 胶囊 / 复选框 / 进度条
  * ui/data.py        —— 设置项列表 / 工作流详情
  * ui/dialogs.py     —— 模态输入弹窗

本模块只做 re-export，保证 `from ui_kit import CARD, RButton, ...` 的旧调用不变。
"""
from ui.theme import (  # noqa: F401
    THEME, Theme,
    BG, CARD, CARD2, BORDER, HOVER, TXT, TXT2,
    BLUE, PURP, TEAL, GREEN, AMBER, RED, DARKTX, MUTED,
    S, f, mono, mix, lighten,
    enable_dpi_awareness, pick_font, init_scaling,
)
from ui.widgets import LogView, ScrollFrame  # noqa: F401
from ui.base import border_of, round_pts, swatch, swatch_text  # noqa: F401
from ui.containers import RoundedFrame  # noqa: F401
from ui.controls import (  # noqa: F401
    RButton, NavItem, Dropdown, ChipRow, CheckBox, ProgressBar,
)
from ui.dialogs import HINTS, ask_text  # noqa: F401
from ui.data import (  # noqa: F401
    WF_DETAIL_H, SettingsList, WorkflowDetail, wrap_at_separators,
)
