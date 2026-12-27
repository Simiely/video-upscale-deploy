# -*- coding: utf-8 -*-
"""显存档位（12G / 16G）的纯规则。

启动器只提供两档显存预设：
  · 12g —— RTX 4070 SUPER 12GB 等 12GB 显存显卡；内置 LTX-2.5 工作流使用
           0.5MP + conv 视频 VAE；
  · 16g —— RTX 4070 Ti SUPER 16GB 等 16GB 显存显卡；内置 LTX-2.5 工作流
           使用 0.9MP + bf16 视频 VAE。

本模块不 import subprocess / 运行时 / UI：探测由 `运行时.显存探测` 负责，
`resolve_profile` 通过 `probe` 回调注入探测结果，方便单测与契约测试。
"""
PROFILES = ("12g", "16g")
DEFAULT_PROFILE = "12g"
PROFILE_LABELS = {"12g": "12G", "16g": "16G"}
# 工作流子目录名（大小写不敏感）→ 档位
PROFILE_DIRS = {"12G": "12g", "16G": "16g"}
# 12GB 显卡（12288 MiB ≈ 12.0 GiB）与 16GB 显卡（16384 MiB ≈ 16.0 GiB）的分界
VRAM_SPLIT_GB = 14.0


def normalize_profile(value):
    """把各种写法归一成 "12g" / "16g"；识别不了返回空串。"""
    s = str(value or "").strip().lower().replace(" ", "")
    if s in ("12", "12g", "12gb"):
        return "12g"
    if s in ("16", "16g", "16gb"):
        return "16g"
    return ""


def profile_label(profile):
    """档位 → 界面显示文案（"12G" / "16G"）。"""
    return PROFILE_LABELS.get(normalize_profile(profile) or DEFAULT_PROFILE, "12G")


def profile_of_cfg(cfg):
    """读取配置里的显存档位；缺失/非法时回退 12g（不触发探测）。"""
    return normalize_profile((cfg or {}).get("vram_profile")) or DEFAULT_PROFILE


def profile_for_vram(gb):
    """总显存（GB）→ 档位；未知时回退默认档。"""
    try:
        val = float(gb)
    except (TypeError, ValueError):
        return DEFAULT_PROFILE
    if val <= 0:
        return DEFAULT_PROFILE
    return "12g" if val < VRAM_SPLIT_GB else "16g"


def resolve_profile(config_value, gpu_gb=None, *, probe=None):
    """决定本次运行的显存档位，返回 (档位, 来源)。

    来源：
      · "config"  —— 配置里显式写了 12g / 16g（用户选过，或从别的机器拷来的配置）；
      · "auto"    —— 配置是 auto/空，按显存（gpu_gb 或 probe() 的结果）自动识别；
      · "default" —— 识别不到显存，回退 12g。

    `probe` 由调用方注入；领域层自己不启动子进程。显式配置优先，不会调用 probe。
    """
    explicit = normalize_profile(config_value)
    if explicit:
        return explicit, "config"
    gb = gpu_gb
    if gb is None and probe is not None:
        gb = probe()
    if gb is None:
        return DEFAULT_PROFILE, "default"
    return profile_for_vram(gb), "auto"


def gpu_text(gb):
    """显存数字 → 「12.0G」；未知返回空串。"""
    try:
        val = float(gb)
    except (TypeError, ValueError):
        return ""
    return "%.1fG" % val if val > 0 else ""


def profile_matches_gpu(profile, gpu_gb):
    """配置档位是否与本机显存档一致；拿不到显存时视为一致（不打扰用户）。"""
    if gpu_gb is None:
        return True
    return profile_for_vram(gpu_gb) == normalize_profile(profile)


def split_workflow_profile_rel(rel):
    """拆出工作流路径中的档位目录，返回 (档位或空串, 去掉档位目录后的路径)。"""
    parts = str(rel or "").replace("\\", "/").split("/")
    prof = ""
    kept = []
    for part in parts:
        key = part.upper()
        if key in PROFILE_DIRS:
            prof = PROFILE_DIRS[key]
            continue
        kept.append(part)
    return prof, "/".join(p for p in kept if p)


def workflow_profile_dest(src_rel, active_profile):
    """源工作流相对路径 → (是否属于当前档位, 目标库内相对路径)。

    带 `12G/` 或 `16G/` 目录的内置工作流只在对应档位同步；目标路径剥掉档位目录，
    因此切换档位时同一位置会更新为对应预设，而不会在 ComfyUI 里同时出现两套。
    """
    prof, clean = split_workflow_profile_rel(src_rel)
    if prof and prof != normalize_profile(active_profile):
        return False, clean
    return True, clean