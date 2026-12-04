# -*- coding: utf-8 -*-
"""视频方案启动器 · 与界面无关的运行时支撑（包）。

v1.7.0 拆分：原来是 1384 行的单文件（逻辑行 1051），超过 AGENTS「单文件逻辑行
超过 1000 就拆」的硬约定。按职责切成六个子模块：

  基础.py   子进程"不弹黑窗"标记 / 绕代理取 JSON / 输入校验 / 体积格式化
  日志.py   ANSI 清洗 / 进度与级别解析 / 崩溃落盘 / 日志落盘
  配置.py   启动自检 / common.ps1 对照 / 设置项读写与打开
  环境.py   子进程环境 / GPU 显存 / torch 自检
  进程.py   ComfyUI 进程发现与结束
  工作流.py API 图 / 素材替换 / UI→API 转换 / 目录扫描 / 画布桥接 / 内置清单

对外 API 不变：`import 运行时 as rt` 与 `from 运行时 import x` 照旧可用 ——
本文件把六个子模块的公开名字逐一再导出，调用点一个都不用改。
依赖单向：子模块只依赖 `运行时.基础` 或纯数据模块 `提示词` / `桥接资源`，
不 import 界面与业务代码。
"""

# 纯数据模块的符号仍经本包再导出（v1.5.0 起的约定，UI 侧调用点不用改）。
from 提示词 import (I2V_ALIGN, MM_FIELDS, MM_PROMPT_DEFAULT, MM_SOUND_FALLBACK,
                apply_prompt, build_i2v_prompt)
from 桥接资源 import (BRIDGE_INIT, BRIDGE_JS, WF_UI_SOURCES,
                      build_i2v_ui)

# ---- 基础
from 运行时.基础 import (NO_PROXY_OP, NO_WINDOW, check_input, http_json,
                     http_post_json, human_size, ps_quote)
# ---- 日志
from 运行时.日志 import (CRASH_LOG_NAME, LOG_FLUSH_EVERY, LogFile, NoopLog,
                     install_crash_log, log_level, progress_pct, prune_logs,
                     strip_ansi, tag_for, watch_tk_errors, write_crash)
# ---- 配置
from 运行时.配置 import (CONFIG_FIELDS, PS_VARS, STARTUP_PROBES,
                     config_drift_lines, config_items, field_kind, field_label,
                     open_path, probe_line, probe_path, ps_config_paths,
                     save_config, startup_lines)
# ---- 环境
from 运行时.环境 import comfy_env, gpu_by_nvidia_smi, probe_torch
# ---- 进程
from 运行时.进程 import (find_comfy_pids, find_main_py_pids, kill_pid, short_cmd,
                     stop_external)
# ---- 工作流
from 运行时.工作流 import (API_INPUTS, BRIDGE_NAME, FLASHVSR_API, WORKFLOWS,
                       api_dir, api_node_count, apply_defaults, apply_input, apply_input_image,
                       apply_keys, apply_output_dir, apply_patch, bridge_dir,
                       bridge_ready, cleanup_synced_api, API_FILE_INPUTS,
                       stage_video, has_subgraph, find_api_sibling, API_SAVE_CLS,
                       fetch_object_info, validate_prompt,
                       extract_first_frame, ffprobe_exe, install_bridge,
                       is_ui_graph, load_api, load_to_comfy, pick_api,
                       probe_audio, read_workflow, scan_workflows, ui_to_api,
                       workflows_dir)

__all__ = [
    # 提示词 / 桥接资源
    "I2V_ALIGN", "MM_FIELDS", "MM_PROMPT_DEFAULT", "MM_SOUND_FALLBACK",
    "apply_prompt", "build_i2v_prompt",
    "BRIDGE_INIT", "BRIDGE_JS", "WF_UI_SOURCES", "build_i2v_ui",
    # 基础
    "NO_PROXY_OP", "NO_WINDOW", "check_input", "http_json", "http_post_json",
    "human_size", "ps_quote",
    # 日志
    "CRASH_LOG_NAME", "LOG_FLUSH_EVERY", "LogFile", "NoopLog",
    "install_crash_log", "log_level", "progress_pct", "prune_logs",
    "strip_ansi", "tag_for", "watch_tk_errors", "write_crash",
    # 配置
    "CONFIG_FIELDS", "PS_VARS", "STARTUP_PROBES",
    "config_drift_lines", "config_items", "field_kind", "field_label",
    "open_path", "probe_line", "probe_path", "ps_config_paths",
    "save_config", "startup_lines",
    # 环境
    "comfy_env", "gpu_by_nvidia_smi", "probe_torch",
    # 进程
    "find_comfy_pids", "find_main_py_pids", "kill_pid", "short_cmd",
    "stop_external",
    # 工作流
    "API_INPUTS", "BRIDGE_NAME", "FLASHVSR_API", "WORKFLOWS",
    "api_dir", "api_node_count", "apply_defaults", "apply_input", "apply_input_image",
    "apply_keys", "apply_output_dir", "apply_patch", "bridge_dir", "bridge_ready",
    "cleanup_synced_api", "API_FILE_INPUTS", "stage_video",
    "has_subgraph", "find_api_sibling", "API_SAVE_CLS",
    "fetch_object_info", "validate_prompt",
    "extract_first_frame", "ffprobe_exe", "install_bridge",
    "is_ui_graph", "load_api", "load_to_comfy", "pick_api",
    "probe_audio", "read_workflow", "scan_workflows", "ui_to_api",
    "workflows_dir",
]
