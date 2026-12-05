# -*- coding: utf-8 -*-
"""WorkflowController —— 工作流库：扫描 / 选择 / 读取 / 备注。

v1.8.0 起不再推送、不转换、不连 ComfyUI：启动器只负责把工作流整理好，
运行统一在 ComfyUI 左下角「工作流」里进行（可从这里打开文件夹直接拖入）。
依赖：运行时 / 标准库；不 import tkinter / ui。
"""
import os

import 运行时 as rt


class WorkflowController:
    def __init__(self, config, workflows, *, config_path, log):
        self.config = config
        self.workflows = workflows
        self.config_path = config_path
        self.log = log

        self.local = {}           # 本次加载过的本地 .json：文件名 → 图
        self.scanned = {}         # 工作流目录扫描结果：文件名 → 图（None = 还没读）
        self.alias = dict(config.get("wf_alias") or {})   # 原名 → 备注名
        self.loaded_api = None    # 当前选中的本地图
        self.active_id = None     # 当前选中的内置方案 id
        self.cur_src = None       # 当前选中的本地/扫描工作流原名

    # ---------------------------------------------------------------- 选择 / 扫描
    def names(self, engine=None):
        """下拉的显示名：内置方案 → 本次加载的 → 目录并入的，别名覆盖原名。

        engine 非空时按左侧导航过滤：内置方案看 wf["engine"]，扫描到的按文件名里的
        引擎关键字判断；用户手动「加载 .json」的始终保留（那是显式选择）。
        """
        if engine:
            out = [w["name"] for w in self.workflows if w.get("engine") == engine]
        else:
            out = [w["name"] for w in self.workflows]
        scanned = [n for n in self.scanned if n not in self.local]
        if engine:
            scanned = [n for n in scanned if self.engine_of(n) in (None, engine)]
        out += list(self.local) + scanned
        return [self.alias.get(n, n) for n in out]

    def engine_of(self, name):
        """按文件名猜引擎（MiniMax / FlashVSR / SeedVR2）；猜不出返回 None。"""
        low = str(name or "").lower()
        for eng in ("flashvsr", "seedvr2", "minimax"):
            if eng in low:
                return eng
        return None

    def alias_of(self, name):
        return self.alias.get(name, name)

    def clear_selection(self):
        """切换引擎后原选择不属于新清单时，把选中态一并清掉。"""
        self.loaded_api = None
        self.active_id = None
        self.cur_src = None

    def active_wf(self):
        return next((w for w in self.workflows if w["id"] == self.active_id), None)

    def current_display(self):
        """当前选中项在下拉里的显示名（切引擎重建卡片时用来恢复选中）。"""
        wf = self.active_wf()
        if wf:
            return self.alias_of(wf["name"])
        return self.alias_of(self.cur_src) if self.cur_src else ""

    def select(self, display):
        """下拉选中：返回 (kind, wf, 原名, 图, 节点数)。

        kind ∈ builtin / local / error / none；error 时节点数放错误文本。
        """
        orig = {v: k for k, v in self.alias.items()}.get(display, display)
        wf = next((w for w in self.workflows if w["name"] == orig), None)
        if wf:
            self.loaded_api = None
            self.active_id = wf["id"]
            self.cur_src = None
            return "builtin", wf, wf["name"], None, len(wf["steps"])
        data = self.local.get(orig)
        if data is None and orig in self.scanned:
            data = self.scanned[orig]
            if data is None:
                data, err = rt.read_workflow(os.path.join(rt.workflows_dir(self.config), orig))
                if err:
                    return "error", None, orig, None, err
                self.scanned[orig] = data
        if data is None:
            return "none", None, orig, None, 0
        n = self.use_local(orig, data)
        return "local", None, orig, data, n

    def use_local(self, name, data):
        """把一份本地图设为当前方案，返回节点数。"""
        n = rt.api_node_count(data)
        self.loaded_api = data
        self.active_id = None
        self.cur_src = name
        return n

    def load_path(self, path):
        """读取用户选择的 .json 并设为当前方案。返回 (name, data, nodes, err)。"""
        data, err = rt.read_workflow(path)
        if err:
            return None, None, 0, err
        name = os.path.basename(path)
        self.local[name] = data
        n = self.use_local(name, data)
        return name, data, n, ""

    def scan(self):
        """扫 ComfyUI 工作流目录，返回 (names, fresh, err)。"""
        names, err = rt.scan_workflows(self.config)
        if err:
            return [], 0, err
        self.scanned.update({n: None for n in names})
        fresh = sum(1 for n in names if n not in self.local)
        return names, fresh, ""

    def data_for(self, name):
        """取某个本地/扫描工作流的图（按需读盘）。返回 (data, err)。"""
        data = self.local.get(name)
        if data is None and name in self.scanned:
            data = self.scanned[name]
            if data is None:
                data, err = rt.read_workflow(os.path.join(rt.workflows_dir(self.config), name))
                if err:
                    return None, err
                self.scanned[name] = data
        return data, ""

    def set_alias(self, name, new):
        """写备注并落盘；失败返回错误文本。"""
        if new:
            self.alias[name] = new
        else:
            self.alias.pop(name, None)
        err = rt.save_config(self.config_path, {"wf_alias": self.alias})
        if not err:
            self.config["wf_alias"] = self.alias
        return err
