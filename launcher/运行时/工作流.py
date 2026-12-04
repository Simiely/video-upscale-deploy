# -*- coding: utf-8 -*-
"""工作流：读取 / 格式识别 / 目录扫描 / 内置清单。

工作流本质是 ComfyUI 的数据格式约定，与界面无关；界面层只拿现成的图与说明文本。
v1.8.0 起不再推送、不转换、不连 ComfyUI：启动器只负责把工作流整理好，
运行统一在 ComfyUI 左下角「工作流」里进行。
"""
import json
import os


def read_workflow(path):
    """读一份工作流 json —— UI 格式 / API 格式都收（是哪种交给 is_ui_graph 判）。

    ComfyUI 网页里存的工作流都是 UI 格式（带 nodes 数组），能在画布里直接打开；
    API 图（{节点id: {class_type, inputs}}）画布打不开，只用于展示节点数。
    返回 (数据, 错误串)。
    """
    if not path or not os.path.exists(path):
        return None, "工作流文件不存在：%s" % path
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception as e:
        return None, "工作流解析失败：%r" % e
    if not isinstance(data, dict) or not data:
        return None, "工作流内容不是 JSON 对象"
    return data, ""


def is_ui_graph(data):
    """这份图是 UI 格式吗？（nodes 数组 = UI 格式；否则当 API 扁平表用）"""
    if not isinstance(data, dict):
        return False
    if isinstance(data.get("nodes"), list):
        return True
    inner = data.get("api")
    return isinstance(inner, dict) and isinstance(inner.get("nodes"), list)


def api_node_count(api):
    """数一份图里的节点数。

    两种写法都要认：API 格式（{节点id: {class_type…}}，节点数＝顶层键数）以及
    前端导出的"UI 格式"（带 nodes 数组，也可能裹在 api.nodes 里）。
    """
    if not isinstance(api, dict):
        return 0
    if isinstance(api.get("nodes"), list):
        return len(api["nodes"])
    inner = api.get("api")
    if isinstance(inner, dict) and isinstance(inner.get("nodes"), list):
        return len(inner["nodes"])
    return len(api)


# ================================================================ 工作流目录扫描
# ComfyUI 自己把网页里保存的工作流放在 <comfy_dir>/user/default/workflows/。
# 启动器每次启动扫一遍这个目录，目录里的 .json 全部进下拉 —— 用户在 ComfyUI
# 里存了新图，重启启动器（或点刷新）就能看到，不用再手动「加载 .json」。
# 路径可在 启动器配置.json 里加 "comfy_workflows_dir" 覆盖（不进设置界面，
# 免得左栏高度又得动）。


def workflows_dir(cfg):
    """ComfyUI 存工作流的目录：配置可覆盖，默认从 comfy_dir 派生。"""
    over = str((cfg or {}).get("comfy_workflows_dir", "") or "").strip()
    if over:
        return over
    return os.path.join(str((cfg or {}).get("comfy_dir", "") or ""),
                        "user", "default", "workflows")


def scan_workflows(cfg):
    """扫工作流目录。返回 (文件名列表有序, 错误串)；目录不在不算错，返回空表。"""
    d = workflows_dir(cfg)
    if not os.path.isdir(d):
        return [], "工作流目录不存在：%s" % d
    try:
        names = sorted(f for f in os.listdir(d)
                       if f.lower().endswith(".json")
                       and os.path.isfile(os.path.join(d, f)))
    except Exception as e:
        return [], "工作流目录读不了：%r" % e
    return names, ""


# ================================================================ 内置工作流清单
# 纯数据（界面上的展示字段 + 节点步骤），不含颜色等界面令牌 —— 所以留在这里，
# 而不是跟配色一起放在主文件里占地方。运行统一在 ComfyUI 左下角「工作流」里进行。
WORKFLOWS = [
    {"id": "fv_2x", "engine": "flashvsr", "name": "FlashVSR · 通用 2x 放大",
     "desc": "通用超分，适合写实/日常视频，输出 2 倍分辨率。",
     "steps": [("LoadVideo", "input_dir"), ("FlashVSR 超分", "scale=2"),
               ("(可选) 帧插值", "fps×2"), ("SaveVideo", "output_dir")],
     "inN": "1 × LoadVideo", "outN": "1 × SaveVideo"},
    {"id": "fv_4x", "engine": "flashvsr", "name": "FlashVSR · 动画 4x 放大",
     "desc": "针对动画/二次元优化，输出 4 倍分辨率，细节更锐。",
     "steps": [("LoadVideo", "input_dir"), ("FlashVSR 超分", "scale=4"),
               ("CAS 锐化", "strength=0.4"), ("SaveVideo", "output_dir")],
     "inN": "1 × LoadVideo", "outN": "1 × SaveVideo"},
    {"id": "sv_std", "engine": "seedvr2", "name": "SeedVR2 · 标准 1080p",
     "desc": "标准档，短边缩放到 1080，速度与质量平衡。",
     "steps": [("LoadVideo", "input_dir"), ("SeedVR2 标准档", "tile=512"),
               ("Resize 短边", "1080"), ("SaveVideo", "output_dir")],
     "inN": "1 × LoadVideo", "outN": "1 × SaveVideo"},
    {"id": "sv_max", "engine": "seedvr2", "name": "SeedVR2 · 极致 2160",
     "desc": "极致档，短边冲 2160（4K），显存占用高、最慢。"
             "（SeedVR2 没有「保持原画」参数，短边必须给目标值，故用 2160。）",
     "steps": [("LoadVideo", "input_dir"), ("SeedVR2 极致档", "tile=384"),
               ("FaceRestore", "on"), ("SaveVideo", "output_dir")],
     "inN": "1 × LoadVideo", "outN": "1 × SaveVideo"},
    {"id": "mm_t2v", "engine": "minimax", "name": "MiniMax H3 · 文生视频 T2V",
     "desc": "用提示词直接生成视频（Text-to-Video）。",
     "steps": [("TextEncode", "prompt"), ("MiniMax H3", "T2V"),
               ("VAEDecode", ""), ("SaveVideo", "output_dir")],
     "inN": "0（纯文本）", "outN": "1 × SaveVideo"},
    {"id": "mm_i2v", "engine": "minimax", "name": "MiniMax H3 · 图生视频 I2V",
     "desc": "以首帧图片驱动生成视频（Image-to-Video）。",
     "steps": [("LoadImage", "first_frame"), ("MiniMax H3", "I2V"),
               ("VAEDecode", ""), ("SaveVideo", "output_dir")],
     "inN": "1 × LoadImage", "outN": "1 × SaveVideo"},
]
