# -*- coding: utf-8 -*-
"""工作流库（v1.9.0 精简）：只扫描目录、判断格式、报告数量。

启动器不再推送、不再在本地运行 ComfyUI 工作流，所以这里没有"选中 / 加载 / 备注"。
运行统一在 ComfyUI 左下角「工作流」里进行。
"""
import os

import 运行时 as rt


class WorkflowController:
    def __init__(self, config):
        self.config = config
        self.scanned = []       # 上次扫描到的文件名（有序）

    def scan(self):
        """重扫工作流目录。返回 (文件名列表, 错误串)。"""
        names, err = rt.scan_workflows(self.config)
        if err:
            self.scanned = []
            return [], err
        self.scanned = names
        return names, ""

    def bad_names(self):
        """画布打不开的文件：解析失败，或者不是 UI 格式（nodes 数组）。"""
        d = rt.workflows_dir(self.config)
        bad = []
        for name in self.scanned:
            data, err = rt.read_workflow(os.path.join(d, name))
            if err or not rt.is_ui_graph(data):
                bad.append(name)
        return bad
