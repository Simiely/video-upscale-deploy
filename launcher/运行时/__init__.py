# -*- coding: utf-8 -*-
"""视频方案启动器 · 与界面无关的运行时支撑（包）。

v1.7.0 拆分：原来是 1384 行的单文件（逻辑行 1051），超过 AGENTS「单文件逻辑行
超过 1000 就拆」的硬约定。按职责切成六个子模块：

  基础.py   子进程"不弹黑窗"标记 / 绕代理取 JSON / 输入校验 / 体积格式化
  日志.py   ANSI 清洗 / 进度与级别解析 / 崩溃落盘 / 日志落盘
  配置.py   启动自检 / common.ps1 对照 / 设置项读写与打开
  环境.py   子进程环境 / GPU 显存 / torch 自检
  进程.py   ComfyUI 进程发现与结束
  工作流.py 工作流读取 / 格式识别 / 目录扫描 / 内置清单
  显存探测.py nvidia-smi 总显存探测（纯解析 + 子进程）
  显存.py   显存档位兼容门面（规则在 领域.档位，探测在 运行时.显存探测）

对外 API 不变：`import 运行时 as rt` 与 `from 运行时 import x` 照旧可用 ——
本文件把子模块的公开名字逐一再导出，调用点一个都不用改。
依赖单向：子模块只依赖 `运行时.基础` 与更底层的 `领域`，
不 import 界面与业务代码。
"""

# ---- 基础
from 运行时.基础 import (NO_PROXY_OP, NO_WINDOW, http_json,
                     human_size)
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
# ---- 显存档位
from 运行时.显存 import (DEFAULT_PROFILE, PROFILE_LABELS, PROFILES,
                     detect_vram_gb, gpu_text, normalize_profile,
                     parse_vram_mb_text, profile_for_vram, profile_label,
                     profile_matches_gpu, profile_of_cfg, resolve_profile,
                     split_workflow_profile_rel, workflow_profile_dest)
# ---- 进程
from 运行时.进程 import (ProcessRegistry, find_comfy_pids, find_main_py_pids,
                     kill_pid, short_cmd, stop_external)
# ---- 工作流
from 运行时.工作流 import (api_node_count, is_ui_graph,
                       read_workflow, scan_workflows, workflow_display_dir,
                       workflow_library_dir, workflows_dir)

__all__ = [
    # 基础
    "NO_PROXY_OP", "NO_WINDOW", "http_json",
    "human_size",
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
    # 显存档位
    "DEFAULT_PROFILE", "PROFILE_LABELS", "PROFILES",
    "detect_vram_gb", "gpu_text", "normalize_profile", "parse_vram_mb_text",
    "profile_for_vram", "profile_label", "profile_matches_gpu",
    "profile_of_cfg", "resolve_profile",
    "split_workflow_profile_rel", "workflow_profile_dest",
    # 进程
    "ProcessRegistry", "find_comfy_pids", "find_main_py_pids", "kill_pid",
    "short_cmd", "stop_external",
    # 工作流
    "api_node_count", "is_ui_graph", "read_workflow", "scan_workflows",
    "workflow_display_dir", "workflow_library_dir", "workflows_dir",
]
