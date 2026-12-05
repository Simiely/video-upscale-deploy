# -*- coding: utf-8 -*-
"""引擎参数表单：FlashVSR / SeedVR2 / MiniMax H3。

每张表单只负责铺控件，并把创建出来的控件交回宿主；业务动作（选文件、切工作流、
恢复提示词、打开网页）由宿主以回调提供 —— 本模块不 import 主程序与业务模块。

host 需提供的成员：
  fields_input(parent) / field_label(parent, text)
  run_button(parent, text, command, color) / wf_hint(parent, wf)
  run_flashvsr() / run_seedvr2() / _reset_mm_prompt()
"""
import tkinter as tk

from ui.base import swatch_text
from ui.controls import ChipRow, RButton
from ui.theme import S, f, CARD, CARD2, BORDER, TXT, TXT2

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
    """工作流选择行：内置 + 工作流目录扫描结果。"""
    host.field_label(parent, "工作流（选中后到 ComfyUI 左下角「工作流」里打开）")
    wf = host.wf_picker(parent)
    wf.pack(fill="x", pady=(0, S(6)))
    host.wf_hint(parent, wf)
    return wf


def _batch_row(parent, host, run_text, run_cmd, color):
    """批量任务：直接跑本地 批量放大.ps1（与上方 ComfyUI 工作流互不影响）。"""
    host.field_label(parent, "批量任务（直接跑本地 批量放大.ps1，与上方工作流无关）")
    return host.run_button(parent, run_text, run_cmd, color)


def build_flashvsr(parent, meta, host):
    """FlashVSR 表单；返回 {wf, scale, run}。v1.8.0 起不再从这里推送工作流。"""
    host.fields_input(parent)
    wf = _wf_row(parent, host)
    host.field_label(parent, "放大倍数（批量脚本参数）")
    scale = ChipRow(parent, ["2x", "3x", "4x"], outer=CARD, default="2x",
                    on_fill=meta["color"])
    scale.pack(fill="x", pady=(0, S(8)))
    run = _batch_row(parent, host, "开始批量任务", host.run_flashvsr, meta["color"])
    return {"wf": wf, "scale": scale, "run": run}


def build_seedvr2(parent, meta, host):
    """SeedVR2 表单；返回 {wf, res, run}。v1.8.0 起不再从这里推送工作流。"""
    host.fields_input(parent)
    wf = _wf_row(parent, host)
    host.field_label(parent, "目标短边（批量脚本参数）")
    res = ChipRow(parent, ["720", "1080", "1440"], outer=CARD, default="1080",
                  on_fill=meta["color"])
    res.pack(fill="x", pady=(0, S(8)))
    run = _batch_row(parent, host, "开始批量任务", host.run_seedvr2, meta["color"])
    return {"wf": wf, "res": res, "run": run}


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
    return {"prompt": prompt, "run": run}
