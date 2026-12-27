# -*- coding: utf-8 -*-
"""显存探测基础设施：调用 nvidia-smi 并解析总显存。

启动器只在后台线程里调用它（`JobRunner`），不阻塞首屏。
解析函数独立成纯函数，方便单测脚本覆盖多卡 / 脏输出 / 超时等情况。
"""
import subprocess

from 运行时.基础 import NO_WINDOW

PROBE_TIMEOUT_S = 5.0


def parse_vram_mb_text(text):
    """解析 `nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits`
    的输出（每行一个 MiB 数值，可带逗号额外列），返回最大单卡总显存 GB；无效返回 None。
    """
    vals = []
    for line in str(text or "").splitlines():
        try:
            mb = float(line.strip().split(",")[0])
        except (ValueError, IndexError):
            continue
        if mb > 0:
            vals.append(mb / 1024.0)
    return max(vals) if vals else None


def detect_vram_gb(timeout=PROBE_TIMEOUT_S):
    """用 nvidia-smi 读取本机最大单卡总显存（GB，GiB 口径）；失败返回 None。"""
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.total",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, creationflags=NO_WINDOW)
    except Exception:          # 没装驱动 / 超时 / 被杀：均降级为未知
        return None
    if r.returncode != 0:
        return None
    return parse_vram_mb_text(r.stdout or "")