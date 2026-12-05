# -*- coding: utf-8 -*-
"""工作流：读取 / 格式识别 / 目录扫描。

工作流本质是 ComfyUI 的数据格式约定，与界面无关。
v1.9.0 起启动器只负责把工作流目录递到用户手边；不推送、不转换、不连 ComfyUI，
运行统一在 ComfyUI 左下角「工作流」里进行。
"""
import json
import os


def read_workflow(path):
    """读一份工作流 json —— UI 格式 / API 格式都收（是哪种交给 is_ui_graph 判）。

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
    """数一份图里的节点数（UI 格式的 nodes 或 API 格式的顶层键）。"""
    if not isinstance(api, dict):
        return 0
    if isinstance(api.get("nodes"), list):
        return len(api["nodes"])
    inner = api.get("api")
    if isinstance(inner, dict) and isinstance(inner.get("nodes"), list):
        return len(inner["nodes"])
    return len(api)


# ================================================================ 工作流目录扫描
# ComfyUI 把网页里保存的工作流放在 <comfy_dir>/user/default/workflows/。
# 启动器启动时扫一遍，显示数量与"画布能不能打开"；路径可在 启动器配置.json 里
# 用 "comfy_workflows_dir" 覆盖。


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
