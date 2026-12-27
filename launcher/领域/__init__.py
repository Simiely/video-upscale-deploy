# -*- coding: utf-8 -*-
"""领域规则：只放纯数据与纯函数，不依赖 tkinter / subprocess / 运行时。"""

from 领域.档位 import (DEFAULT_PROFILE, PROFILE_DIRS, PROFILE_LABELS, PROFILES,
                    VRAM_SPLIT_GB, gpu_text, normalize_profile,
                    profile_for_vram, profile_label, profile_matches_gpu,
                    profile_of_cfg, resolve_profile,
                    split_workflow_profile_rel, workflow_profile_dest)

__all__ = [
    "DEFAULT_PROFILE", "PROFILE_DIRS", "PROFILE_LABELS", "PROFILES",
    "VRAM_SPLIT_GB", "gpu_text", "normalize_profile", "profile_for_vram",
    "profile_label", "profile_matches_gpu", "profile_of_cfg",
    "resolve_profile", "split_workflow_profile_rel", "workflow_profile_dest",
]