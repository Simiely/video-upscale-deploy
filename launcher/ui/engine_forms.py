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
    """工作流选择行：与右栏共用同一份清单（内置 + workflows/ 扫描 + 已加载）。"""
    host.field_label(parent, "工作流")
    wf = host.wf_picker(parent)
    wf.pack(fill="x", pady=(0, S(6)))
    tk.Label(parent, text="选中后「运行放大」直接推送这套工作流（倍数 / 编码由图决定）；"
                          "不选才走下面的批量参数。",
             bg=CARD, fg=TXT2, font=f(8), anchor="w", justify="left",
             wraplength=S(420)).pack(fill="x", pady=(0, S(10)))
    return wf


def build_flashvsr(parent, meta, host):
    """FlashVSR 表单；返回 {wf, adv, mode, scale, fmt, auto, run}。"""
    host.fields_input(parent)
    wf = _wf_row(parent, host)

    adv = CheckBox(parent, "高级：手动指定批量参数（没选工作流时生效）", on=False,
                   outer=CARD, color=meta["color"])
    adv.pack(fill="x", pady=(S(2), S(8)))
    box = tk.Frame(parent, bg=CARD)

    host.field_label(box, "模式")
    mode = Dropdown(box, ["通用 · 动画", "长视频", "完整质量"], outer=CARD,
                    font=f(10), height=S(34))
    mode.pack(fill="x", pady=(0, S(12)))
    mode.set("通用 · 动画")
    host.field_label(box, "放大倍数")
    scale = ChipRow(box, ["2x", "3x", "4x"], outer=CARD, default="2x",
                    on_fill=meta["color"])
    scale.pack(fill="x", pady=(0, S(12)))
    host.field_label(box, "编码格式")
    fmt = Dropdown(box, ["video/h264-mp4", "video/h265-mp4",
                         "video/nvenc_h264-mp4", "video/nvenc_hevc-mp4"],
                   outer=CARD, font=f(10), height=S(34))
    fmt.pack(fill="x", pady=(0, S(12)))
    fmt.set("video/h264-mp4")
    auto = CheckBox(box, "服务没跑就自动拉起", on=True,
                    outer=CARD, color=meta["color"])
    auto.pack(fill="x", pady=(S(6), S(12)))
    run = host.run_button(parent, "运行放大", host.run_flashvsr, meta["color"])
    host.goto_wf(parent)

    def toggle(_=None):
        if adv.get():
            box.pack(fill="x", before=run)
        else:
            box.pack_forget()

    adv._cmd = toggle  # CheckBox 构造后再绑，装箱顺序才拿得到 run
    return {"wf": wf, "adv": adv, "mode": mode, "scale": scale, "fmt": fmt,
            "auto": auto, "run": run}


def build_seedvr2(parent, meta, host):
    """SeedVR2 表单；返回 {wf, adv, prof, res, over, run}。"""
    host.fields_input(parent)
    wf = _wf_row(parent, host)

    adv = CheckBox(parent, "高级：手动指定批量参数（没选工作流时生效）", on=False,
                   outer=CARD, color=meta["color"])
    adv.pack(fill="x", pady=(S(2), S(8)))
    box = tk.Frame(parent, bg=CARD)

    host.field_label(box, "档位（显存档）")
    prof = Dropdown(box, ["标准 · 12g", "平衡 · 16g", "极致 · 24g"], outer=CARD,
                    font=f(10), height=S(34))
    prof.pack(fill="x", pady=(0, S(12)))
    prof.set("平衡 · 16g")
    host.field_label(box, "目标短边")
    res = ChipRow(box, ["720", "1080"], outer=CARD, default="1080",
                  on_fill=meta["color"])
    res.pack(fill="x", pady=(0, S(12)))
    over = CheckBox(box, "覆盖已有输出", on=False,
                    outer=CARD, color=meta["color"])
    over.pack(fill="x", pady=(S(6), S(12)))
    run = host.run_button(parent, "运行放大", host.run_seedvr2, meta["color"])
    host.goto_wf(parent)

    def toggle(_=None):
        if adv.get():
            box.pack(fill="x", before=run)
        else:
            box.pack_forget()

    adv._cmd = toggle
    return {"wf": wf, "adv": adv, "prof": prof, "res": res, "over": over,
            "run": run}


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
