# -*- coding: utf-8 -*-
"""WorkflowController —— 工作流图的转换与推送。

界面仍在主程序：选择/加载/备注由 UI 层负责；本控制器只管 /object_info、
UI→API 转换缓存、预热与推送。依赖：运行时 / 标准库；不 import tkinter / ui。
"""
import copy
import os
import time

import 运行时 as rt


class WorkflowController:
    def __init__(self, config, workflows, *, config_path, log, jobs, comfy_alive):
        self.config = config
        self.workflows = workflows
        self.config_path = config_path
        self.log = log
        self.jobs = jobs
        self.comfy_alive = comfy_alive
        self.objinfo = None
        self.api_cache = {}       # 文件名 → API 图（转换要 /object_info，别反复转）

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


    def clear_cache(self):
        """「刷新」：ComfyUI 重启后插件可能变了，节点定义与转换结果都要重取。"""
        self.objinfo = None
        self.api_cache.clear()

    def object_info(self, quiet=False):
        """取 /object_info 节点定义（一次会话缓存一份；转换 UI 图的依据）。"""
        if self.objinfo is not None:
            return self.objinfo
        if not quiet:
            self.log("[工作流] 正在取节点定义（/object_info，几秒钟）…", "dim")
        self.objinfo = rt.http_json(self.config["comfy_url"] + "/object_info", timeout=30)
        if self.objinfo is None:
            self.log("[工作流] 拿不到节点定义 —— ComfyUI 没在运行，UI 图暂时转换不了", "warn")
        return self.objinfo

    def ready_api(self, data, key):
        """把当前选中的图备成可推送的 API 格式。

        API 图原样深拷贝；UI 格式先转换 —— 转换结果按 key 缓存，同一条工作流只转一回。
        返回 (图 or None, 原因)。
        """
        # 子图实例（class/type 是 UUID）转换不了；同名目录里若有 API 版本，直接换用它
        if rt.has_subgraph(data):
            p = rt.find_api_sibling(self.config, key)
            if p:
                api, err = rt.load_api(p)
                if not err:
                    self.log("[工作流] 「%s」含子图实例，已改用同名 API 版本：%s"
                             % (key, os.path.basename(p)), "warn")
                    return copy.deepcopy(api), ""
        if not rt.is_ui_graph(data):
            return copy.deepcopy(data), ""
        if key and key in self.api_cache:
            return copy.deepcopy(self.api_cache[key]), ""
        defs = self.object_info()
        if defs is None:
            return None, "拿不到节点定义（ComfyUI 没在运行？转换 UI 图需要它）"
        api, err = rt.ui_to_api(data, defs)
        if err:
            return None, err
        if key:
            self.api_cache[key] = api
        self.log("[工作流] UI 图已转成 API 格式（%d 节点）" % len(api), "dim")
        return copy.deepcopy(api), ""

    def api_for(self, loaded_api, wf, video, key, prompt):
        """备好这次要提交的图，返回 (图 or None, 说明 / 取不到的原因)。

        两条来源，都先把图里的素材换成界面上选的输入：
          * 用户「加载 .json」/ 目录并入的图优先（显式选择）；UI 格式先转换；
          * 否则用内置方案绑定的图，顺带按方案覆盖参数、按素材音轨挑有声/无音轨版。
        prompt 必须由主线程取好再传进来，后台线程不碰 Tk。
        """
        if loaded_api is not None:
            api, why = self.ready_api(loaded_api, key)
            if api is None:
                return None, why
        else:
            if wf is None:
                return None, "还没选方案；先在下拉里选一套，或点「加载 .json」"
            path, why = rt.pick_api(self.config, wf, video)
            if not path:
                return None, why
            api, err = rt.load_api(path)
            if err:
                return None, err
            k = rt.apply_patch(api, wf.get("patch"))
            if k:
                pairs = ["%s.%s=%s" % (cls, key, val)
                         for cls, over in (wf.get("patch") or {}).items()
                         for key, val in over.items()]
                self.log("[工作流] 按方案覆盖 %d 处参数（%s）" % (k, "、".join(pairs)), "dim")
        path_field = dict(rt.API_INPUTS)
        classes0 = {x.get("class_type") for x in api.values() if isinstance(x, dict)}
        needs_path = classes0 & set(path_field)
        needs_file = classes0 & set(rt.API_FILE_INPUTS)
        if not video and (needs_path or needs_file):
            # 图里要读素材，但界面没选：图内路径都在才允许沿用，否则推过去必炸
            # （VHS_LoadVideoPath 的 VALIDATE_INPUTS 会直接判 Invalid file path）
            embedded = []
            for x in api.values():
                if isinstance(x, dict) and x.get("class_type") in path_field:
                    p = (x.get("inputs") or {}).get(path_field[x["class_type"]])
                    if isinstance(p, str) and p.strip():
                        embedded.append(p.strip().strip('"'))
            bad = [p for p in embedded if not os.path.isfile(p)]
            if needs_file or not embedded or bad:
                hint = bad[0] if bad else (embedded[0] if embedded else "图里没填素材")
                return None, ("这张图要从素材读画面：先在素材框选一个视频再推送"
                              "（图内路径不可用：%s）" % hint)
            self.log("[工作流] 未选素材，沿用图内可用路径：%s" % embedded[0], "dim")
        file_name = None
        if video and any(isinstance(x, dict) and x.get("class_type") in rt.API_FILE_INPUTS
                         for x in api.values()):
            file_name, err = rt.stage_video(self.config, video)
            if err:
                return None, err
            self.log("[工作流] 素材已放进 ComfyUI input：%s" % file_name, "dim")
        n = rt.apply_input(api, video, file_name)
        n2, warn = rt.apply_input_image(api, video, self.config)   # v1.2.15：I2V 类方案取首帧
        if warn:
            # 图里要图却给不出图（没选素材 / ffmpeg 抽帧失败）：推过去必然 400，
            # 所以这里直接拦下，而不是带个不存在的占位图名去硬推。
            return None, warn
        info = self._object_info()
        if video and not n and not n2:
            classes = {x.get("class_type") for x in api.values() if isinstance(x, dict)}
            has_out = bool(classes & rt.API_SAVE_CLS)
            if not has_out and info:
                # 第三方输出节点（object_info 标 output_node，如 WBLongVideoUpscale
                # 自己把成品写进输出目录）同样算"有保存节点"
                has_out = any(((info.get(c) or {}).get("output_node") is True)
                              for c in classes)
            if not has_out:
                # 连保存节点都没有：多半是只存了半张图 / 片段，推了也看不到东西
                return None, "图里没有保存节点（SaveVideo 等），这份图可能是残缺片段"
            # 文生视频类（T2V）本来就没有素材节点，按图内设置直接推
            self.log("[工作流] 图里没有素材节点，按图内设置直接推送（文生视频类）", "dim")
        if wf is not None:
            # v1.2.21：内置方案才覆盖提示词；「加载 .json」进来的图保留原作者的提示词
            n3 = rt.apply_prompt(api, prompt, rt.MM_PROMPT_DEFAULT)
            if n3:
                self.log("[工作流] 提示词已按 MiniMax 官方 I2VA 结构写入", "dim")
        if info:
            k = rt.apply_defaults(api, info)
            if k:
                self.log("[工作流] 按节点定义补齐 %d 处缺失输入（旧图没带这个必填项）" % k,
                         "dim")
            issues = rt.validate_prompt(api, info)
            if issues:
                for it in issues[:4]:
                    self.log("[工作流] 校验：" + it, "warn")
                return None, "推送前校验没过：" + "；".join(issues[:2])
        return api, why

    def _object_info(self, ttl=120):
        """object_info 有几十万字符，按 URL 缓存 2 分钟，避免每次推送都拉一遍。"""
        now = time.time()
        c = getattr(self, "_oi_cache", None)
        if c and now - c[0] < ttl:
            return c[1]
        info = rt.fetch_object_info(self.config)
        self._oi_cache = (now, info)
        return info

    def preheat(self, name, data):
        """后台预热：把 UI 图提前转成 API 格式缓存起来，推送时就不用等。"""
        if not rt.is_ui_graph(data) or name in self.api_cache:
            return False
        return self.jobs.submit("wf_preheat-%s" % name,
                                lambda: self._preheat_worker(name, data, self.alias_of(name)))

    def _preheat_worker(self, name, data, alias):
        defs = self.object_info(quiet=True)
        if defs is None:
            return
        api, err = rt.ui_to_api(data, defs)
        if err:
            self.log("[工作流] %s 暂时推不了：%s" % (alias, err), "warn")
            return
        self.api_cache[name] = api
        self.log("[工作流] %s 已就绪（%d 节点，可直接推送）" % (alias, len(api)), "ok")

    def push(self, to_queue, wf, name, video, prompt, overrides=None, out_dir=""):
        """把当前方案推给 ComfyUI（网络与文件读取全部在后台）。

        overrides / out_dir 是引擎卡「高级」里的改写（scale / resolution / 输出子目录），
        为空表示完全跟随工作流 JSON。
        """
        if self.jobs.is_busy("wf_push"):
            self.log("[工作流] 上一次推送还没结束，请稍候", "warn")
            return False
        # 选中状态在主线程快照，避免推送途中用户换图导致推错
        loaded, key = self.loaded_api, self.cur_src
        ok = self.jobs.submit(
            "wf_push",
            lambda: self._push_worker(to_queue, wf, name, video, loaded, key, prompt,
                                      overrides, out_dir))
        if not ok:
            self.log("[工作流] 上一次推送还没结束，请稍候", "warn")
        return ok

    def _push_worker(self, to_queue, wf, name, video, loaded, key, prompt,
                     overrides=None, out_dir=""):
        try:
            if not self.comfy_alive():
                self.log("[工作流] ComfyUI 未运行，先启动服务再%s"
                         % ("入队" if to_queue else "推送"), "warn")
                return
            api, why = self.api_for(loaded, wf, video, key, prompt)
            if api is None:
                self.log("[工作流] 「%s」%s" % (name, why), "warn")
                return
            if why:
                self.log("[工作流] %s" % why, "dim")
            k = rt.apply_keys(api, overrides)
            if k:
                pairs = "、".join("%s=%s" % (kk, vv) for kk, vv in (overrides or {}).items())
                self.log("[工作流] 高级设置改写 %d 个节点（%s）" % (k, pairs), "dim")
            d = rt.apply_output_dir(api, out_dir)
            if d:
                self.log("[工作流] 输出子目录 → %s（%d 个保存节点）" % (out_dir, d), "dim")
            verb = "入队" if to_queue else "推送"
            err = rt.http_post_json(self.config["comfy_url"] + "/prompt",
                                    {"prompt": api, "client_id": "video-launcher"})
            if err is None:
                self.log("[工作流] 已%s「%s」→ ComfyUI" % (verb, name), "lw" if to_queue else "ok")
            else:
                self.log("[工作流] %s失败：%s" % (verb, err), "err")
        except Exception as e:
            self.log("[工作流] 推送异常：%r" % e, "err")

    def load_canvas(self, name, wf, data):
        """经桥接扩展把所选工作流载入 ComfyUI 画布（不执行）。"""
        return rt.load_to_comfy(self.config, name, wf["id"] if wf else None, data)
