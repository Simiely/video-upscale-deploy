# -*- coding: utf-8 -*-
"""控件画廊（手动跑，不参与 unittest 自动发现）。

把 ui/ 下的控件铺在一屏里：改控件后目测 + 截图用，不用起整个启动器。
    python launcher/tests/manual/gallery_ui.py             # 打开画廊
    python launcher/tests/manual/gallery_ui.py --selftest  # 建完即关，只验证不报错
"""
import os
import sys
import tkinter as tk

HERE = os.path.dirname(os.path.abspath(__file__))
LAUNCHER = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, LAUNCHER)

if sys.platform == "win32":
    _base = sys.base_prefix
    os.environ["TCL_LIBRARY"] = os.path.join(_base, "tcl", "tcl8.6")
    os.environ["TK_LIBRARY"] = os.path.join(_base, "tcl", "tk8.6")

from ui.theme import (  # noqa: E402
    BG, CARD, CARD2, BORDER, TXT, TXT2, MUTED,
    BLUE, PURP, TEAL, GREEN, AMBER, DARKTX, S, f,
)
from ui.base import swatch_text  # noqa: E402
from ui.containers import RoundedFrame  # noqa: E402
from ui.controls import (  # noqa: E402
    RButton, NavItem, Dropdown, ChipRow, CheckBox, ProgressBar,
)
from ui.data import SettingsList, WorkflowDetail  # noqa: E402
from ui.dialogs import ask_text  # noqa: E402


def section(parent, title):
    tk.Label(parent, text=title, bg=BG, fg=TXT2, font=f(9, True), anchor="w").pack(
        fill="x", pady=(S(10), S(4)))
    card = RoundedFrame(parent, outer=BG, pad=(10, 10))
    card.pack(fill="x", pady=(0, S(6)))
    return card.body


def main():
    selftest = "--selftest" in sys.argv
    root = tk.Tk()
    root.title("UI 控件画廊")
    root.configure(bg=BG)
    root.geometry("%dx%d" % (S(760), S(900)))

    page = tk.Frame(root, bg=BG)
    page.pack(fill="both", expand=True, padx=S(14), pady=S(14))

    row = section(page, "按钮 · RButton")
    RButton(row, text="普通按钮", fill=CARD2, fg=TXT, outer=CARD,
            font=f(9), pady=6).pack(side="left")
    RButton(row, text="主按钮", fill=BLUE, fg=DARKTX, border=None, outer=CARD,
            font=f(9, True), pady=6).pack(side="left", padx=(S(8), 0))
    RButton(row, text="幽灵按钮", fill="transparent", fg=TXT, border=BORDER,
            outer=CARD, font=f(9), pady=6).pack(side="left", padx=(S(8), 0))
    RButton(row, text="禁用", fill=CARD2, fg=TXT, outer=CARD, font=f(9), pady=6,
            state="disabled").pack(side="left", padx=(S(8), 0))

    row = section(page, "色块 · swatch_text")
    for color, ch in ((BLUE, "F"), (PURP, "S"), (TEAL, "M")):
        swatch_text(row, 28, color, ch, outer=CARD, radius=S(8)).pack(
            side="left", padx=(0, S(8)))

    row = section(page, "下拉 · Dropdown")
    dd = Dropdown(row, ["通用 · 动画", "长视频", "完整质量"], outer=CARD,
                  font=f(9), height=S(32))
    dd.pack(fill="x")
    dd.set("通用 · 动画")

    row = section(page, "胶囊 · ChipRow / 复选框 · CheckBox / 进度条 · ProgressBar")
    ChipRow(row, ["720", "1080", "2160"], outer=CARD, default="1080",
            on_fill=TEAL).pack(fill="x", pady=(0, S(8)))
    CheckBox(row, "覆盖已有输出", on=True, outer=CARD, color=GREEN).pack(
        fill="x", pady=(0, S(8)))
    pb = ProgressBar(row, outer=CARD)
    pb.pack(fill="x")
    pb.set(46)

    row = section(page, "导航 · NavItem")
    NavItem(row, "FlashVSR 放大", outer=CARD).pack(fill="x")
    active = NavItem(row, "SeedVR2 放大", color=PURP, outer=CARD)
    active.pack(fill="x")
    active.set_active(True)

    row = section(page, "设置列表 · SettingsList")
    sl = SettingsList(row, [
        {"key": "comfy_dir", "label": "ComfyUI 目录", "value": r"C:\AI\ComfyUI",
         "kind": "dir", "note": ""},
        {"key": "comfy_py", "label": "ComfyUI Python",
         "value": r"C:\AI\ComfyUI\.venv\Scripts\python.exe",
         "kind": "file", "note": "缺 main.py"},
    ], outer=CARD)
    sl.pack(fill="x")

    tk.Label(page, text="工作流详情 · WorkflowDetail", bg=BG, fg=TXT2,
             font=f(9, True), anchor="w").pack(fill="x", pady=(S(10), S(4)))
    holder = tk.Frame(page, bg=BG, width=S(360))
    holder.pack(fill="x", anchor="w")
    holder.pack_propagate(False)
    WorkflowDetail(
        holder,
        engines={"flashvsr": {"color": BLUE, "label": "FlashVSR"}},
        outer=BG,
        wf={"engine": "flashvsr", "name": "FlashVSR · 4x",
            "desc": "通用放大：动画与真人素材都能用。",
            "steps": [("加载视频", "mp4"), ("FlashVSR 放大", "4x"), ("保存视频", "h264")],
            "inN": 1, "outN": 1},
    )

    row = section(page, "弹窗 · ask_text")
    RButton(row, text="打开输入弹窗", command=lambda: ask_text(
        root, "示例输入", r"C:\AI\ComfyUI", hint="演示用，不会保存任何东西。",
        browse="dir"), fill=CARD2, fg=TXT, outer=CARD, font=f(9), pady=6).pack(
            side="left")

    if selftest:
        root.after(600, root.destroy)
    root.mainloop()
    if selftest:
        print("gallery ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
