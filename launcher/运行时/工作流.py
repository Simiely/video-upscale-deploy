# -*- coding: utf-8 -*-
"""工作流：API 图选取 / 素材替换 / UI→API 转换 / 目录扫描 / 画布桥接 / 内置清单。

工作流本质是 ComfyUI 的数据格式约定，与界面无关；界面层只拿现成的图与说明文本。
依赖 `运行时.基础` 与纯数据模块 `桥接资源`。
"""
import json
import os
import shutil
import subprocess

from 运行时.基础 import NO_WINDOW, http_json
from 桥接资源 import BRIDGE_INIT, BRIDGE_JS, WF_UI_SOURCES, build_i2v_ui

# ================================================================ 工作流 API 图
# 内置方案在界面上只是一份"节点说明"（steps / inN / outN），没有能提交给 ComfyUI 的图 ——
# 所以选中它点推送，老版本只能回一句「未含 API 图，请先加载 .json」。
# 这里把**确实有图的那几个方案**跟部署脚本目录里的图绑起来（相对 deploy_root 的路径），
# 并顺手把图里的素材换成界面上选的那份、按方案覆盖几个关键参数。
#
# 为什么必须"有声 / 无音轨"二选一：VHS_LoadVideoPath 的 audio 输出是**惰性取流**，
# 只有被下游引用时才去抽音轨（videohelpersuite/utils.py 的 get_audio）。源文件没有
# 音轨流时 ffmpeg 直接抛 "Output file does not contain any stream"，VHS 不做降级 ——
# 任务在**第一个节点**就 error，报错信息还很晦涩。依据：部署仓库 workflows/README.md。
#
# 载入节点的类名 / 字段名是 ComfyUI 生态的既有约定，不是本项目自造：
#   VHS_LoadVideoPath.video → 素材的**完整路径**
#   LoadVideo.file         → ComfyUI input 目录下的**文件名**（语义不同，别混用，
#                            所以这里只收"吃完整路径"的那两类；详见 DEVELOPMENT）
#   WBLongVideoUpscale.video → 同样吃完整路径（长视频自动分段节点，自己写成品）
API_INPUTS = (("VHS_LoadVideoPath", "video"), ("LoadVideoPath", "video"),
              ("WBLongVideoUpscale", "video"))
_API_INPUT_CLS = dict(API_INPUTS)
# 原生 LoadVideo 只认 ComfyUI input 下的**文件名**，推之前要把素材放进去
API_FILE_INPUTS = {"LoadVideo": "file"}
# 保存节点：没有它的图推过去也看不到结果（纯片段 / 中途存的半张图）。
# WBLongVideoUpscale 自己把成品写进输出目录，算输出节点；object_info 里
# 标了 output_node 的第三方节点由调用方另行识别（见 controllers/workflow.py）。
API_SAVE_CLS = frozenset({"SaveVideo", "SaveVideoFFMPEG", "SaveAnimatedWEBP",
                          "VHS_VideoCombine", "WBLongVideoUpscale"})


def api_dir(cfg):
    """部署脚本目录下的图库（没绑图的方案用它指路）。"""
    return os.path.normpath(
        os.path.join(str((cfg or {}).get("deploy_root", "") or ""), "workflows"))


def ffprobe_exe(cfg):
    """找 ffprobe：先看配置里的 ffmpeg 目录，再退回系统 PATH。"""
    p = os.path.join(str((cfg or {}).get("ffmpeg_dir", "") or ""), "ffprobe.exe")
    return p if os.path.exists(p) else shutil.which("ffprobe")


def probe_audio(cfg, video):
    """素材有没有音轨，返回 (是否有音轨, 依据文本)。

    判不出来一律按"有音轨"处理 —— 走有声版只是多抽一次音轨；反过来若源真有音轨却按
    无音轨版推，产物会**静默丢掉原声**，那是用户更难发现的错。
    """
    exe = ffprobe_exe(cfg)
    if not exe:
        return True, "没找到 ffprobe"
    if not os.path.isfile(video):
        return True, "素材不是单个文件（批量场景无从判断）"
    try:
        r = subprocess.run(
            [exe, "-v", "error", "-select_streams", "a", "-show_entries",
             "stream=codec_type", "-of", "csv=p=0", video],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
            errors="replace", timeout=30, check=False, creationflags=NO_WINDOW)
    except Exception as e:
        return True, "ffprobe 调用失败：%r" % e
    if r.returncode != 0:                   # 读不了这份素材（损坏/不是媒体）：不敢下结论
        return True, "ffprobe 返回 %d" % r.returncode
    has = "audio" in (r.stdout or "")
    return has, "ffprobe 判定%s音轨" % ("" if has else "无")


def pick_api(cfg, wf, video):
    """给内置方案挑一份 API 图，返回 (图的完整路径 or None, 说明文本)。

    wf["api"] 可以是单个相对路径；也可以是 {"audio": …, "silent": …} —— 按素材有无
    音轨二选一。挑不到时说明文本是一句能照着做的话（指出图库在哪）。
    """
    root = str((cfg or {}).get("deploy_root", "") or "")
    src = (wf or {}).get("api")
    if not src:
        return None, "该方案没有内置 API 图；可在 %s 里挑一份点「加载 .json」" % api_dir(cfg)
    if isinstance(src, str):
        return os.path.join(root, src), ""
    has, why = probe_audio(cfg, video)
    rel = src.get("audio" if has else "silent")
    return (os.path.join(root, rel) if rel else None,
            "%s → 用「%s」版" % (why, "有声" if has else "无音轨"))


def load_api(path):
    """读一份 API 图（每节点都带 class_type 的扁平表）。返回 (数据, 错误串)。"""
    if not path:
        return None, "没有指定 API 图"
    if not os.path.exists(path):
        return None, "API 图不存在：%s" % path
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception as e:
        return None, "API 图解析失败：%r" % e
    if not isinstance(data, dict) or not data:
        return None, "API 图内容不是节点表（应为 {节点id: {class_type, inputs}}）"
    return data, ""


def read_workflow(path):
    """读一份工作流 json —— UI 格式 / API 格式都收（是哪种交给 is_ui_graph 判）。

    load_api 收紧了校验（只认 API 扁平表），这里保持宽松：ComfyUI 网页里存的
    工作流都是 UI 格式，读进来先给下拉和详情用，推送前才转换。返回 (数据, 错误串)。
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


def apply_input(api, video, file_name=None):
    """把图里"载入视频"节点的素材换成 video。返回改动的节点数（0 = 图里没有这类节点）。

    file_name 是给原生 LoadVideo 用的（只认 input 目录下的文件名），由 stage_video 备好。
    """
    v = str(video or "").strip().strip('"')
    if not v:
        return 0
    n = 0
    for node in api.values():
        if not isinstance(node, dict):
            continue
        cls = node.get("class_type")
        if cls in _API_INPUT_CLS:
            node.setdefault("inputs", {})[_API_INPUT_CLS[cls]] = v
            n += 1
        elif cls in API_FILE_INPUTS:
            node.setdefault("inputs", {})[API_FILE_INPUTS[cls]] = (
                file_name or os.path.basename(v))
            n += 1
    return n


def apply_defaults(api, info):
    """给缺失的**必填**输入补 object_info 里的 default。返回补了多少处。

    服务端只认 API 图里实际给出的输入：必填项缺一个就 400（execution.py 的
    `required_input_missing`，不看 default）。手写或早期导出的图常漏项（实测：
    部署的 `[API] FlashVSR-长视频2x-自动分段.json` 缺 `keep_segments`，原样提交
    返回 400 details=keep_segments），这里按 object_info 的 default 补齐。
    连线类必填没有 default，补不了，交给 validate_prompt 报。
    """
    n = 0
    for node in api.values():
        if not isinstance(node, dict):
            continue
        spec = ((info or {}).get(node.get("class_type")) or {}).get("input") or {}
        got = node.setdefault("inputs", {})
        for name, defn in (spec.get("required") or {}).items():
            if name in got:
                continue
            opts = _spec_opts(defn)
            if "default" in opts:
                got[name] = opts["default"]
                n += 1
    return n


def stage_video(cfg, video):
    """把素材放进 ComfyUI/input（原生 LoadVideo 的取片语义）。返回 (文件名, 错误)。

    同盘优先硬链接（瞬间、不占额外空间），跨盘才复制；同名同大小视为已就位。
    """
    src = str(video or "").strip().strip('"')
    if not os.path.isfile(src):
        return None, "素材不存在：%s" % src
    indir = os.path.join(str((cfg or {}).get("comfy_dir", "") or ""), "input")
    name = os.path.basename(src)
    dst = os.path.join(indir, name)
    if os.path.abspath(src) == os.path.abspath(dst):
        return name, ""
    try:
        os.makedirs(indir, exist_ok=True)
        if os.path.exists(dst):
            if os.path.getsize(dst) == os.path.getsize(src):
                return name, ""
            os.remove(dst)
        try:
            os.link(src, dst)
        except OSError:
            shutil.copy2(src, dst)
    except Exception as e:
        return None, "放不进 ComfyUI input 目录：%r" % e
    return name, ""


def extract_first_frame(cfg, video):
    """用 ffmpeg 抽视频首帧，存进 ComfyUI 的 input 目录（LoadImage 的取图语义）。

    返回 (input 目录下的文件名, 错误串)。文件名固定，重复推送直接覆盖。
    """
    exe = os.path.join(str((cfg or {}).get("ffmpeg_dir", "") or ""), "ffmpeg.exe")
    indir = os.path.join(str((cfg or {}).get("comfy_dir", "") or ""), "input")
    if not os.path.isfile(str(video or "")):
        return None, "素材不存在：%s" % video
    if not os.path.isfile(exe):
        return None, "找不到 ffmpeg.exe（%s）" % exe
    try:
        os.makedirs(indir, exist_ok=True)
    except Exception as e:
        return None, "建不了 ComfyUI input 目录：%r" % e
    name = "launcher_first_frame.png"
    out = os.path.join(indir, name)
    try:
        r = subprocess.run(
            [exe, "-y", "-i", str(video), "-frames:v", "1", out],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            encoding="utf-8", errors="replace", timeout=60, check=False,
            creationflags=NO_WINDOW)
    except Exception as e:
        return None, "ffmpeg 调用失败：%r" % e
    if r.returncode != 0 or not os.path.isfile(out):
        return None, "抽首帧失败（rc=%d）：%s" % (r.returncode, (r.stderr or "")[-160:])
    return name, ""


def apply_input_image(api, video, cfg):
    """把图里 LoadImage 节点的图换成 video 的首帧。返回 (改动节点数, 提醒串)。

    MiniMax I2V 这类方案吃的是图片（input 目录语义），启动器的输入却是视频 ——
    约定：取所选视频的第一帧当首帧图。图里没有 LoadImage 时原样返回 (0, "")。
    """
    if not any(isinstance(nd, dict) and nd.get("class_type") == "LoadImage"
               for nd in api.values()):
        return 0, ""
    v = str(video or "").strip().strip('"')
    if not v:
        return 0, "图生视频需要先选素材（要取它的首帧当首帧图）"
    name, err = extract_first_frame(cfg, v)
    if err:
        return 0, err
    for nd in api.values():
        if isinstance(nd, dict) and nd.get("class_type") == "LoadImage":
            nd.setdefault("inputs", {})["image"] = name
    return 1, ""


def apply_patch(api, patch):
    """按节点类名覆盖参数（如 FlashVSRNode 的 scale）。返回改动的节点数。"""
    patch = patch or {}
    n = 0
    for node in api.values():
        over = patch.get(node.get("class_type")) if isinstance(node, dict) else None
        if over:
            node.setdefault("inputs", {}).update(over)
            n += 1
    return n


def apply_keys(api, overrides):
    """按**输入键名**覆盖参数（如所有带 scale 的节点）。返回改动节点数。

    只改真实存在的标量输入；值为 list 的是连线（[节点id, 槽位]），动它会断图。
    """
    overrides = overrides or {}
    n = 0
    for node in api.values():
        if not isinstance(node, dict):
            continue
        ins = node.get("inputs")
        if not isinstance(ins, dict):
            continue
        hit = {k: v for k, v in overrides.items()
               if k in ins and not isinstance(ins[k], list)}
        if hit:
            ins.update(hit)
            n += 1
    return n


def apply_output_dir(api, sub):
    """把保存节点的 filename_prefix 前缀换成 sub，保留原来的文件名部分。"""
    sub = (sub or "").strip().strip("/\\")
    if not sub:
        return 0
    n = 0
    for node in api.values():
        ins = node.get("inputs") if isinstance(node, dict) else None
        if not isinstance(ins, dict):
            continue
        p = ins.get("filename_prefix")
        if isinstance(p, str) and p:
            tail = p.replace("\\", "/").split("/")[-1]
            ins["filename_prefix"] = "%s/%s" % (sub, tail)
            n += 1
    return n


def fetch_object_info(cfg, timeout=15):
    """取 ComfyUI 的 /object_info（走 NO_PROXY，免得被系统代理 502）。失败返回 None。"""
    base = str((cfg or {}).get("comfy_url") or "http://127.0.0.1:8188").rstrip("/")
    return http_json(base + "/object_info", timeout=timeout)


def validate_prompt(api, info):
    """按 object_info 预检 API 图：缺插件 / 缺必填输入 / 断链。返回中文问题列表。

    目的：把 ComfyUI 的 400 提前变成一句能照着改的提示（例如「VHS_VideoCombine
    缺必填输入 images」——ui_to_api 残次品的典型症状）。
    """
    issues = []
    known = set(info or {})
    ids = {str(k) for k in api}
    for nid, node in api.items():
        if not isinstance(node, dict):
            continue
        cls = str(node.get("class_type") or "")
        if _is_uuid_type(cls):
            issues.append("节点 #%s 是子图实例（UUID），需要同名 API 版本" % nid)
            continue
        if known and cls not in known:
            issues.append("本机没有节点类型「%s」（插件未装或名字变了）" % cls)
            continue
        spec = ((info or {}).get(cls) or {}).get("input") or {}
        got = node.get("inputs") or {}
        for name, defn in (spec.get("required") or {}).items():
            v = got.get(name)
            if v is None:
                # V3 动态槽（COMFY_AUTOGROW_V3 等）没有逐槽定义：连线以
                # `values.a` 这种带点全名下发，服务端接受（见 _ui_node_inputs）。
                # 只看扁平键会把能跑的图误判成缺必填。
                t = _spec_type(defn)
                if (isinstance(t, str) and t.startswith("COMFY_AUTOGROW")
                        and any(str(k).startswith(name + ".") for k in got)):
                    continue
                issues.append("节点 #%s（%s）缺必填输入 %s" % (nid, cls, name))
            elif isinstance(v, list) and len(v) == 2 and str(v[0]) not in ids:
                issues.append("节点 #%s.%s 的连线指向不存在的节点 #%s" % (nid, name, v[0]))
            elif (cls in _API_INPUT_CLS and name == _API_INPUT_CLS[cls]
                  and isinstance(v, str) and v.strip()
                  and not os.path.isfile(v.strip().strip('"'))):
                issues.append("节点 #%s（%s）的素材文件不存在：%s" % (nid, cls, v))
    return issues


def _is_uuid_type(s):
    s = str(s or "")
    return len(s) == 36 and s.count("-") == 4


def has_subgraph(data):
    """图里有没有「子图实例」节点（ComfyUI 新版画布导出；class/type 是 UUID）。"""
    if is_ui_graph(data):
        return any(_is_uuid_type(n.get("type"))
                   for n in (data.get("nodes") or []) if isinstance(n, dict))
    return any(_is_uuid_type(n.get("class_type"))
               for n in data.values() if isinstance(n, dict))


def find_api_sibling(cfg, name):
    """在 workflows/ 里找同名、且是 API 格式的那份（子图画布推不了时的兜底）。"""
    base = os.path.basename(str(name or ""))
    if not base:
        return None
    root = api_dir(cfg)
    for dirpath, _dirs, files in os.walk(root):
        if base in files:
            p = os.path.join(dirpath, base)
            data, err = read_workflow(p)
            if not err and not is_ui_graph(data) and not has_subgraph(data):
                return p
    return None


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


# ================================================================ UI 图 → API 图
# 前端保存的工作流（user/default/workflows 下的那些）是"UI 格式"：nodes 数组 +
# links 连线表 + widgets_values 值数组；而 /prompt 只收"API 格式"（{节点id:
# {class_type, inputs}} 的扁平表，本机 ComfyUI 的 execution.validate_prompt 第一
# 个循环就要求每项带 class_type，UI 格式直接报 missing_node_type）。
# 所以「把 ComfyUI 里存的工作流并进启动器」的关键就是这步转换 —— 规则对齐前端
# 的 graphToPrompt：
#   * 连接输入的值 = [来源节点id, 输出槽号]（按 UI inputs 里的 link 找连线）；
#   * 小部件的值按 object_info 定义顺序（required 在前 optional 在后）从
#     widgets_values 里依序取用 —— 所以下发前必须拿到 /object_info 的节点定义；
#   * 名字带 seed 的 INT/FLOAT、以及定义里标 control_after_generate 的输入，
#     后面各多占一位"随机化选项"的值，取用时跳过；
#   * 旁路（mode=4）节点不进 API 图，它的输出由"同类型输入"直通顶替；
#     直通不了且下游接的是可选输入 → 该输入整个省略（真实案例：seedvr2 示例图
#     旁路的 TorchCompileSettings 没有任何输入连线，它的输出只喂可选槽）。
#   * Note / MarkdownNote 是画布便签，不是可执行节点，直接跳过。
#
# 值数组还有第三种形态：VHS 系列节点存成 {名字: 值} 的字典（老序列化），按名
# 映射即可，不用对位。
#
# 前端导出的节点 id 是数字，API 图的键是字符串化的 id —— 字符串化这一步别漏，
# 否则 ComfyUI 4.2+ 的 job 调度找不到节点。

_UI_NOTE_TYPES = ("Note", "MarkdownNote")
_WIDGET_TYPES = ("INT", "FLOAT", "STRING", "BOOLEAN", "COMBO")


def _spec_type(spec):
    """object_info 输入定义的类型名；COMBO 的选项列表形态返回 None（按部件算）。"""
    if isinstance(spec, list) and spec:
        return spec[0]
    return None


def _spec_opts(spec):
    """object_info 输入定义的选项字典（没有就空字典）。"""
    if isinstance(spec, list) and len(spec) > 1 and isinstance(spec[1], dict):
        return spec[1]
    return {}


def is_ui_graph(data):
    """这份图是 UI 格式吗？（nodes 数组 = UI 格式；否则当 API 扁平表用）"""
    if not isinstance(data, dict):
        return False
    if isinstance(data.get("nodes"), list):
        return True
    inner = data.get("api")
    return isinstance(inner, dict) and isinstance(inner.get("nodes"), list)


def _ui_resolver(nodes, links, defs):
    """造一个 resolve(节点id, 输出槽号) 函数：连线起点落地成 API 值。

    规则见 ui_to_api 的注释：旁路（mode=4）顺着同类型输入往前找、Reroute
    纯拐弯、静音（mode=2）报错。返回 (值, 错误串)；(None, "") 表示"旁路死头 +
    下游是可选输入，可整体省略"。
    """
    byid = {n.get("id"): n for n in nodes}

    def resolve(nid, slot, depth=0):
        if depth > 16:
            return None, "旁路直通链超过 16 层，图可能有问题"
        n = byid.get(nid)
        if n is None:
            return None, "连线指向不存在的节点 #%s" % nid
        if n.get("type") == "Reroute":
            # Reroute 是前端虚拟节点（object_info 里没有），纯粹把线拐个弯：
            # 唯一的输入连到哪，输出就是哪。
            for inp in n.get("inputs") or []:
                lid = inp.get("link")
                if lid is None:
                    continue
                lk = links.get(lid)
                if lk is not None:
                    return resolve(lk[1], lk[2], depth + 1)
            return None, ""
        m = n.get("mode", 0)
        if m == 0:
            return [str(nid), slot], ""
        if m == 4:
            outs = (defs.get(n.get("type")) or {}).get("output") or []
            want = outs[slot] if slot < len(outs) else None
            for inp in n.get("inputs") or []:
                lid = inp.get("link")
                if lid is None:
                    continue
                lk = links.get(lid)
                if lk is None:
                    continue
                if want is None or inp.get("type") in (want, "*") or want == "*":
                    return resolve(lk[1], lk[2], depth + 1)
            return None, ""          # 旁路死头：没有可直通的输入，交由调用方按可选省略
        return None, "节点「%s」被静音（mode=%s），它的下游没法推" % (
            n.get("title") or n.get("type"), m)

    return resolve


def _ui_input_value(name, spec, ui_in, wv, k, link_val):
    """定一个输入的最终值。返回 (是否处理, 值, 错误串, 新的值位游标 k)。

    False = 这是没连线的连接槽（可选的省略、必填的交给服务端报），游标原样传回。
    """
    t = _spec_type(spec)
    opts = _spec_opts(spec)
    conv = name in ui_in and "widget" in ui_in[name]
    widgety = ((not isinstance(t, str)) or t in _WIDGET_TYPES or conv)
    linked = name in ui_in and ui_in[name].get("link") is not None
    if widgety and not opts.get("forceInput"):
        # 部件类输入**一律占一位值**（哪怕被转成输入槽还连了线，
        # widgets_values 里也留着它的旧值，见 CreateVideo 的 fps）。
        slot = k
        k += 1
        if t in ("INT", "FLOAT") and (opts.get("control_after_generate")
                                      or "seed" in name.lower()):
            k += 1                # 前端给 seed 类输入追加"随机化选项"，多占一位
        if linked:
            val, err = link_val(ui_in[name]["link"])
        elif slot < len(wv):
            val, err = wv[slot], ""
        else:
            val, err = None, ""   # 值数组不够长：可选就省略
        return True, val, err, k
    if linked:                    # 连接槽（IMAGE/MODEL 这类，不占值位）
        val, err = link_val(ui_in[name]["link"])
        return True, val, err, k
    return False, None, "", k


def _ui_node_inputs(n, defs, links, resolve):
    """单个 UI 节点的 inputs 映射。返回 (inputs, 错误串)。

    值位规则见 ui_to_api 的注释：部件类输入按 object_info 定义序对位取值
    （连线了的也占位、只是值改从连线来）；连接槽不占值位；seed 类部件在
    前端多带一位"随机化选项"，取用时要跳过。
    """
    idef = defs[n["type"]].get("input") or {}
    req = idef.get("required") or {}
    opt = idef.get("optional") or {}
    ui_in = {i.get("name"): i for i in n.get("inputs") or []}
    wv = n.get("widgets_values")

    def link_val(lid):
        lk = links.get(lid)
        if lk is None:
            return None, "引用了找不到的连线 #%s" % lid
        return resolve(lk[1], lk[2])

    def linked_inputs():
        """把连了线的输入按 UI inputs 的 link 补成 [源节点, 槽]（连线优先于部件值）。"""
        out = {}
        for name, inp in ui_in.items():
            if inp.get("link") is None:
                continue
            val, err = link_val(inp["link"])
            if err:
                return None, "输入 %s %s" % (name, err)
            if val is not None:
                out[name] = val
        return out, ""

    if isinstance(wv, dict):
        # VHS 老序列化：widgets_values 是 {名字: 值}。值按名映射没错，但不能
        # 因此跳过连线 —— 这类老图的 image / video_info 全在 inputs[].link 上，
        # 漏掉就是 VHS_VideoCombine "缺必填输入 images"（服务端 400）。
        inputs = {k: v for k, v in wv.items() if k in req or k in opt}
        links_out, err = linked_inputs()
        if err:
            return None, err
        inputs.update(links_out)
        return inputs, ""

    wv = list(wv or [])
    inputs = {}
    k = 0
    for sect in (req, opt):
        for name, spec in sect.items():
            handled, val, err, k = _ui_input_value(name, spec, ui_in, wv, k, link_val)
            if not handled:
                continue
            if err:
                return None, "输入 %s %s" % (name, err)
            if val is not None:
                inputs[name] = val
    # V3 动态输入（Autogrow / MATCHTYPE）：这类槽在 object_info 里只有一个"模板"键
    # （values: COMFY_AUTOGROW_V3），真正下发时用的是模板摊平出来的键。实测
    # ComfyMathExpression：下发 **values.a** 才过校验，写成扁平的 a 会报
    # "Required input is missing / details: a"（服务端报的 details 是模板名，
    # 容易误导人去扁平化）。所以名字带点、定义里没有、又连了线的：
    # **照原样下发**，不做任何改写。
    for name, inp in ui_in.items():
        if name in req or name in opt or inp.get("link") is None:
            continue
        if "." not in name:
            continue
        val, err = link_val(inp["link"])
        if err:
            return None, "输入 %s %s" % (name, err)
        if val is not None:
            inputs[name] = val
    return inputs, ""


def ui_to_api(ui, defs):
    """UI 格式 → API 扁平表。返回 (图, 错误串)；转换不了时图为 None、错误串说明原因。

    defs = /object_info 的解析结果（class → 定义）。规则对齐前端 graphToPrompt：
      * 连接输入的值 = [来源节点id, 输出槽号]（按 UI inputs 里的 link 找连线）；
      * 小部件的值按定义顺序（required 在前 optional 在后）从 widgets_values
        里对位取用 —— 所以下发前必须拿到 /object_info 的节点定义；
      * 名字带 seed 的 INT/FLOAT、定义里标 control_after_generate 的输入，
        后面各多占一位"随机化选项"的值，取用时跳过；
      * 旁路（mode=4）节点不进 API 图，输出由"同类型输入"直通顶替；直通不了
        且下游接的是可选输入 → 该输入整个省略（真实案例：seedvr2 示例图里旁路的
        TorchCompileSettings 自己没有任何输入连线，输出只喂可选槽）；
      * Note / MarkdownNote 是画布便签、Reroute 是纯拐弯，都不进 API 图。
    子图节点（新前端的 definitions.subgraphs，类型是一串 UUID）暂不支持 ——
    要推请先在 ComfyUI 里把子图展开再保存。
    """
    if not isinstance(ui, dict) or not isinstance(ui.get("nodes"), list):
        return None, "不是 UI 格式的工作流（缺 nodes 数组）"
    if not isinstance(defs, dict) or not defs:
        return None, "没有节点定义（/object_info），转换无从谈起"
    nodes = ui["nodes"]
    links = {}
    for lk in ui.get("links") or []:
        if isinstance(lk, list) and len(lk) >= 5:
            links[lk[0]] = lk
    resolve = _ui_resolver(nodes, links, defs)
    api = {}
    for n in nodes:
        cls = n.get("type")
        if cls in _UI_NOTE_TYPES or cls == "Reroute":
            continue                  # 便签 / 拐弯节点：不可执行，也不占 API 图
        if not isinstance(cls, str) or cls not in defs:
            return None, ("图里有本机 ComfyUI 认不了的节点（%s）——要么插件没装，"
                          "要么是暂不支持的子图，请在 ComfyUI 里展开后再存" % cls)
        if n.get("mode", 0) != 0:
            continue                  # 旁路 / 静音节点都不进 API 图（静音的进了会被执行！）
        inputs, err = _ui_node_inputs(n, defs, links, resolve)
        if err:
            return None, "节点「%s」%s" % (n.get("title") or cls, err)
        api[str(n.get("id"))] = {"class_type": cls, "inputs": inputs,
                                 "_meta": {"title": n.get("title") or cls}}
    if not api:
        return None, "图里没有可执行节点（全是便签、旁路或静音？）"
    return api, ""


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


# ---------------- 桥接扩展（v1.2.17）：一键把工作流载入 ComfyUI 画布 ----------------
# 官方没有任何"远程载入画布"的接口（/prompt 是执行；URL 参数 ?workflow= 未实现；
# 前端 1.53.6 也打不开 API 格式图——已对本机安装逐一查证）。社区成熟做法就是装一个
# 极小的桥接扩展：后端挂两个只读路由，前端轮询取走请求后 app.loadGraphData()。
# 扩展源码常量在 桥接资源.py（纯数据模块；因原运行时单文件逻辑行预算拆出）。

BRIDGE_NAME = "video-launcher-bridge"


def bridge_dir(cfg):
    """桥接扩展的安装位置：comfy_dir/custom_nodes/video-launcher-bridge。"""
    return os.path.join(str((cfg or {}).get("comfy_dir", "") or ""),
                        "custom_nodes", BRIDGE_NAME)


def install_bridge(cfg):
    """把桥接扩展装进 ComfyUI 的 custom_nodes（幂等：内容一致就不动）。

    返回 (动作, 说明)：动作 ∈ {"ok", "updated", "fail"}；updated = 需要重启 ComfyUI 才生效。
    """
    root = bridge_dir(cfg)
    files = [("__init__.py", BRIDGE_INIT), (os.path.join("web", "js", "bridge.js"), BRIDGE_JS)]
    changed = []
    for rel, text in files:
        out = os.path.join(root, rel)
        try:
            with open(out, "r", encoding="utf-8") as fh:
                cur = fh.read()
        except OSError:
            cur = None
        if cur == text:
            continue
        try:
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with open(out, "w", encoding="utf-8") as fh:
                fh.write(text)
            changed.append(rel.replace("\\", "/"))
        except OSError as e:
            return "fail", f"桥接扩展写入失败 {rel}：{e!r}（检查 ComfyUI 目录权限）"
    if changed:
        return "updated", f"桥接扩展已安装/更新（{', '.join(changed)}）；重启 ComfyUI 一次后生效"
    return "ok", "桥接扩展已是最新（无需重启 ComfyUI）"


def bridge_ready(cfg):
    """桥是否已生效（扩展装好后要 ComfyUI 重启过才会挂上路由）。返回 (是否, 说明)。

    注意 http_json 任何失败（连接不上 / 404 / 不是 JSON）都返回 None，所以必须
    核对 ping 的应答内容，不能只看"没抛异常"。
    """
    base = str((cfg or {}).get("comfy_url", "") or "").rstrip("/")
    if not base:
        return False, "comfy_url 未配置"
    data = http_json(base + "/video_launcher/ping", timeout=2)
    if isinstance(data, dict) and data.get("ok") and data.get("name") == BRIDGE_NAME:
        return True, ""
    return False, ("桥还没生效（扩展已装好，但 ComfyUI 需重启一次才挂上路由；"
                   "ping 没通过）")


def cleanup_synced_api(cfg):
    """清掉 v1.2.16 误同步进 ComfyUI 工作流目录的 API 格式图（画布打不开，纯垃圾）。

    只动我们自己建的 video-launcher/ 子目录，且只在里面没有外来文件时整目录删除。
    返回 (是否清理, 说明)。
    """
    target = os.path.join(workflows_dir(cfg), "video-launcher")
    if not os.path.isdir(target):
        return False, ""
    try:
        entries = sorted(os.listdir(target))
    except OSError as e:
        return False, f"旧同步目录读不了，先留着：{e!r}"
    # 新旧名并集：v1.2.16 误同步用的是旧名，v1.2.18 起改用「引擎-效果-档位」新名，
    # 两个版本升级上来都要能清干净。
    ours = {"FlashVSR-12G-无音轨素材.json", "FlashVSR-12G-有声素材.json",
            "MiniMax-H3-I2V.json", "MiniMax-H3-T2V.json",
            "SeedVR2-12G-1080p.json", "SeedVR2-极致-2160.json",
            "FlashVSR-放大2x-无音轨素材.json", "FlashVSR-放大2x-有声素材.json",
            "MiniMax-H3-图生视频I2V.json", "MiniMax-H3-文生视频T2V.json",
            "SeedVR2-放大1080p-标准.json", "SeedVR2-放大2160p-4K极致.json"}
    if not set(entries) <= ours:
        return False, ""
    try:
        shutil.rmtree(target)
        return True, f"已清理 v1.2.16 误同步的 API 格式文件：{target}"
    except OSError as e:
        return False, f"旧同步目录删不掉，先留着：{e!r}"



def load_to_comfy(cfg, name, wf_id, data, open_browser=True):
    """把工作流经桥接扩展载入 ComfyUI 画布（只加载、不执行）。

    data 传已确认是 UI 格式的图（扫描 / 加载进来的本地件）；传 None 时按 wf_id 查
    WF_UI_SOURCES 找画布版 UI 原件。返回 (是否成功, 说明)。
    """
    ok, why = bridge_ready(cfg)
    if not ok:
        return False, f"「{name}」{why}"
    ui = data
    if ui is None:
        src = WF_UI_SOURCES.get(wf_id)
        if not src:
            return False, (f"「{name}」还没有画布版 UI 原件，暂不能加载到画布"
                           f"（可在 ComfyUI 里把它调好后另存一份，或直接推送执行）")
        full = os.path.join(workflows_dir(cfg), src)
        ui, err = read_workflow(full)
        if err:
            return False, f"「{name}」的画布版原件读不了：{err}"
        if not is_ui_graph(ui):
            return False, f"「{name}」的画布版原件不是 UI 格式：{full}"
        if wf_id == "mm_i2v" and not any(
                isinstance(nd, dict) and nd.get("type") == "LoadImage"
                for nd in (ui.get("nodes") or [])):
            # v1.2.21：专用画布原件（已经在画布上放好 LoadImage 并接进 first_frame）直接就用；
            # 只有还指着 T2V 通用画布时，才在运行期补一个 —— 补出来的图在画布上不好再调。
            ui, err = build_i2v_ui(ui)
            if err:
                return False, f"「{name}」画布版构造失败：{err}"
    payload = {"name": name, "workflow": ui}
    req = os.path.join(bridge_dir(cfg), "pending.json")
    try:
        os.makedirs(os.path.dirname(req), exist_ok=True)
        tmp = req + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False)
        os.replace(tmp, req)
    except OSError as e:
        return False, f"加载请求写不进桥接扩展：{e!r}"
    hint = ""
    if open_browser:
        try:
            os.startfile(str((cfg or {}).get("comfy_url", "") or "").rstrip("/") + "/")
        except OSError as e:
            hint = f"（浏览器没拉起来：{e!r}；请手动打开 ComfyUI 页面）"
    return True, (f"已发送「{name}」→ ComfyUI 画布（页面会在 1 秒内自动载入，"
                  f"只加载不执行）{hint}")


# ================================================================ 内置工作流清单
# 纯数据（界面上的展示字段 + 节点步骤），不含颜色等界面令牌 —— 所以留在这里，
# 而不是跟配色一起放在主文件里占地方。
#
# api   = 该方案对应的真实 API 图（相对 deploy_root 的路径）；没有就不写，界面会指路。
# patch = 推之前要覆盖的节点参数（按 class_type 定位）—— 同一份图按方案微调用的。
FLASHVSR_API = {                       # FlashVSR 两版图只差"有没有连音频线"
    "audio":  "workflows/FlashVSR/FlashVSR-放大2x-有声素材.json",
    "silent": "workflows/FlashVSR/FlashVSR-放大2x-无音轨素材.json",
}
WORKFLOWS = [
    {"id": "fv_2x", "engine": "flashvsr", "name": "FlashVSR · 通用 2x 放大",
     "desc": "通用超分，适合写实/日常视频，输出 2 倍分辨率。",
     "steps": [("LoadVideo", "input_dir"), ("FlashVSR 超分", "scale=2"),
               ("(可选) 帧插值", "fps×2"), ("SaveVideo", "output_dir")],
     "inN": "1 × LoadVideo", "outN": "1 × SaveVideo", "api": FLASHVSR_API},
    {"id": "fv_4x", "engine": "flashvsr", "name": "FlashVSR · 动画 4x 放大",
     "desc": "针对动画/二次元优化，输出 4 倍分辨率，细节更锐。",
     "steps": [("LoadVideo", "input_dir"), ("FlashVSR 超分", "scale=4"),
               ("CAS 锐化", "strength=0.4"), ("SaveVideo", "output_dir")],
     "inN": "1 × LoadVideo", "outN": "1 × SaveVideo",
     "api": FLASHVSR_API, "patch": {"FlashVSRNode": {"scale": 4}}},
    {"id": "sv_std", "engine": "seedvr2", "name": "SeedVR2 · 标准 1080p",
     "desc": "标准档，短边缩放到 1080，速度与质量平衡。",
     "api": "workflows/SeedVR2/SeedVR2-放大1080p-标准.json",
     "steps": [("LoadVideo", "input_dir"), ("SeedVR2 标准档", "tile=512"),
               ("Resize 短边", "1080"), ("SaveVideo", "output_dir")],
     "inN": "1 × LoadVideo", "outN": "1 × SaveVideo"},
    {"id": "sv_max", "engine": "seedvr2", "name": "SeedVR2 · 极致 2160",
     "desc": "极致档，短边冲 2160（4K），显存占用高、最慢。"
             "（SeedVR2 没有「保持原画」参数，短边必须给目标值，故用 2160。）",
     "api": "workflows/SeedVR2/SeedVR2-放大2160p-4K极致.json",
     "steps": [("LoadVideo", "input_dir"), ("SeedVR2 极致档", "tile=384"),
               ("FaceRestore", "on"), ("SaveVideo", "output_dir")],
     "inN": "1 × LoadVideo", "outN": "1 × SaveVideo"},
    {"id": "mm_t2v", "engine": "minimax", "name": "MiniMax H3 · 文生视频 T2V",
     "desc": "用提示词直接生成视频（Text-to-Video）。",
     "api": "workflows/MiniMax/MiniMax-H3-文生视频T2V.json",
     "steps": [("TextEncode", "prompt"), ("MiniMax H3", "T2V"),
               ("VAEDecode", ""), ("SaveVideo", "output_dir")],
     "inN": "0（纯文本）", "outN": "1 × SaveVideo"},
    {"id": "mm_i2v", "engine": "minimax", "name": "MiniMax H3 · 图生视频 I2V",
     "desc": "以首帧图片驱动生成视频（Image-to-Video）。",
     "api": "workflows/MiniMax/MiniMax-H3-图生视频I2V.json",
     "steps": [("LoadImage", "first_frame"), ("MiniMax H3", "I2V"),
               ("VAEDecode", ""), ("SaveVideo", "output_dir")],
     "inN": "1 × LoadImage", "outN": "1 × SaveVideo"},
]
