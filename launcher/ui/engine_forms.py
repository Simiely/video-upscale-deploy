# -*- coding: utf-8 -*-
"""引擎参数表单：FlashVSR / SeedVR2 / MiniMax H3。

每张表单只负责铺控件，并把创建出来的控件交回宿主；业务动作（运行、选文件、
切工作流、恢复提示词）由宿主以回调提供 —— 本模块不 import 主程序与业务模块。

host 需提供的成员：
  fields_input(parent) / field_label(parent, text)
  run_button(parent, text, command, color) / goto_wf(parent)
  run_flashvsr() / run_seedvr2() / _reset_mm_prompt()
"""
import tkinter as tk

from ui.base import swatch_text
from ui.controls import CheckBox, ChipRow, Dropdown, RButton
from ui.theme import S, f, BLUE, CARD, CARD2, BORDER, TXT, TXT2, DARKTX

TITLES = {"flashvsr": "FlashVSR 放大", "seedvr2": "SeedVR2 放大",
          "minimax": "MiniMax H3 生成"}
TAGS = {"flashvsr": "2x / 3x / 4x", "seedvr2": "短边自适应", "minimax": "网页工作流"}


def build_header(parent, meta, title, tag):
    """卡片头：引擎头像 + 标题 + 右上角标签 + 分隔线。"""
    head = tk.Frame(parent, bg=CARD)
    head.pack(fill="x", pady=(0, S(10)))
    swatch_text(head, 32, meta["color"], meta["avatar"], outer=CARD, radius=S(9),
                font=f(13, True)).pack(side="left")
    tk.Label(head, text=title, bg=CARD, fg=TXT, font=f(11, True)).pack(
        side="left", padx=(S(10), 0))
    tk.Label(head, text=tag, bg=CARD2, fg=meta["color"], font=f(8, True),
             padx=S(8), pady=S(2)).pack(side="right")
    tk.Frame(parent, height=1, bg=BORDER).pack(fill="x", pady=(0, S(12)))


def _wf_row(parent, host):
    """工作流选择行：与右栏共用同一份清单（内置 + workflows/ 扫描 + 已加载）。"""
    host.field_label(parent, "工作流（选中后：推到画布调参，或直接运行）")
    wf = host.wf_picker(parent)
    wf.pack(fill="x", pady=(0, S(8)))
    return wf


def _action_row(parent, host, run_text, run_cmd, color):
    """一行两个按钮：推到画布（只加载、不执行） / 运行（用图内素材或界面素材）。"""
    row = tk.Frame(parent, bg=CARD)
    row.pack(fill="x", pady=(S(4), 0))
    RButton(row, text="推到画布", command=host._load_canvas, fill="transparent",
            fg=TXT, border=BORDER, outer=CARD, font=f(9), stretch=True, pady=8).pack(
                side="left", fill="x", expand=True, padx=(0, S(6)))
    run = RButton(row, text=run_text, command=run_cmd, fill=color, fg=DARKTX,
                  border=None, outer=CARD, font=f(10, True), stretch=True, pady=8)
    run.pack(side="left", fill="x", expand=True)
    return run


def _out_row(parent, host):
    """输出目录行：输入框 + 浏览（选目录，转成相对 ComfyUI output 的前缀）。"""
    host.field_label(parent, "输出目录（相对 ComfyUI output，可浏览选择）")
    row = tk.Frame(parent, bg=CARD)
    row.pack(fill="x", pady=(0, S(10)))
    ent = tk.Entry(row, bg=CARD2, fg=TXT, font=f(9), insertbackground=TXT,
                   relief="flat", highlightthickness=1, highlightbackground=BORDER,
                   highlightcolor=BLUE)
    ent.pack(side="left", fill="x", expand=True, ipady=S(5))
    RButton(row, text="浏览…", command=lambda: host.pick_out_dir(ent),
            fill=CARD2, fg=TXT, outer=CARD, font=f(9), pady=5).pack(
                side="left", padx=(S(6), 0))
    return ent


def build_flashvsr(parent, meta, host):
    """FlashVSR 表单；返回 {wf, scale, out, run}。"""
    host.fields_input(parent)
    wf = _wf_row(parent, host)
    host.field_label(parent, "放大倍数（写回图里的 scale，默认跟随）")
    scale = ChipRow(parent, ["跟随", "2x", "3x", "4x"], outer=CARD, default="跟随",
                    on_fill=meta["color"])
    scale.pack(fill="x", pady=(0, S(8)))
    out = _out_row(parent, host)
    run = _action_row(parent, host, "运行放大", host.run_flashvsr, meta["color"])
    host.goto_wf(parent)
    return {"wf": wf, "scale": scale, "out": out, "run": run}


def build_seedvr2(parent, meta, host):
    """SeedVR2 表单；返回 {wf, res, out, run}。"""
    host.fields_input(parent)
    wf = _wf_row(parent, host)
    host.field_label(parent, "目标短边（写回图里的 resolution，默认跟随）")
    res = ChipRow(parent, ["跟随", "720", "1080", "1440"], outer=CARD, default="跟随",
                  on_fill=meta["color"])
    res.pack(fill="x", pady=(0, S(8)))
    out = _out_row(parent, host)
    run = _action_row(parent, host, "运行放大", host.run_seedvr2, meta["color"])
    host.goto_wf(parent)
    return {"wf": wf, "res": res, "out": out, "run": run}


def build_minimax(parent, meta, host, *, prompt_cache, default_prompt, on_open_web):
    """MiniMax H3 表单；返回 {prompt, run}。"""
    tk.Label(parent, text="提示词按 MiniMax 官方 I2VA 结构写入（首行对齐句自动补），"
                          "你只写「画面怎么动」。\n"
                          "图生视频的输入取素材首帧（视频或图片都行）；帧数 / 步数仍在网页里调。",
             bg=CARD, fg=TXT2, font=f(9), anchor="w", justify="left",
             wraplength=S(600)).pack(fill="x", pady=(0, S(10)))
    host.field_label(parent, "提示词（英文 · 只写动作与运镜，别重复画面里已有的东西）")
    prompt = tk.Text(parent, height=4, bg=CARD2, fg=TXT, font=f(9),
                     insertbackground=TXT, relief="flat", wrap="word",
                     highlightthickness=1, highlightbackground=BORDER,
                     highlightcolor=meta["color"], padx=S(7), pady=S(6))
    prompt.pack(fill="x", pady=(0, S(8)))
    prompt.insert("1.0", prompt_cache or default_prompt)
    RButton(parent, text="恢复默认提示词", command=host._reset_mm_prompt,
            fill=CARD2, fg=TXT, outer=CARD, font=f(9), pady=6).pack(
                fill="x", pady=(0, S(10)))
    run = host.run_button(parent, "打开 ComfyUI 网页", on_open_web, meta["color"])
    host.goto_wf(parent)
    return {"prompt": prompt, "run": run}
