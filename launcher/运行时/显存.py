# -*- coding: utf-8 -*-
"""显存档位兼容门面（v1.20.0 起规则迁到 `领域.档位`、探测迁到 `运行时.显存探测`）。

保留旧 import 面：`from 运行时.显存 import ...` 与 `运行时 as rt` 的显存 API 照旧可用。
`resolve_profile` 保持旧的 `detect=True` 默认行为（无显式配置时调用 nvidia-smi）；
新代码请直接使用 `领域.档位.resolve_profile` 并通过 `probe` 注入探测结果。
"""
from 领域.档位 import (DEFAULT_PROFILE, PROFILE_DIRS, PROFILE_LABELS, PROFILES,
                   VRAM_SPLIT_GB, gpu_text, normalize_profile,
                   profile_for_vram, profile_label, profile_matches_gpu,
                   profile_of_cfg, resolve_profile as _resolve_profile_pure,
                   split_workflow_profile_rel, workflow_profile_dest)
from 运行时.显存探测 import detect_vram_gb, parse_vram_mb_text


def resolve_profile(config_value, gpu_gb=None, detect=True):
    """兼容旧签名：`detect=True` 且配置未显式指定时，探测本机显存。"""
    return _resolve_profile_pure(
        config_value, gpu_gb, probe=detect_vram_gb if detect else None)


__all__ = [
    "DEFAULT_PROFILE", "PROFILE_DIRS", "PROFILE_LABELS", "PROFILES",
    "VRAM_SPLIT_GB", "detect_vram_gb", "gpu_text", "normalize_profile",
    "parse_vram_mb_text", "profile_for_vram", "profile_label",
    "profile_matches_gpu", "profile_of_cfg", "resolve_profile",
    "split_workflow_profile_rel", "workflow_profile_dest",
]