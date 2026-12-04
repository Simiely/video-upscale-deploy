# -*- coding: utf-8 -*-
"""子进程环境、GPU 显存读取、torch / CUDA 自检。

都在后台线程里调用：nvidia-smi 与 import torch 都可能要几秒到十几秒。
"""
import os
import subprocess

from 运行时.基础 import NO_WINDOW


def comfy_env(cfg, base=None):
    """子进程环境：ffmpeg 目录前置到 PATH（不依赖注册表），并统一 UTF-8 文本 IO。"""
    env = dict(os.environ if base is None else base)
    ff = str(cfg.get("ffmpeg_dir", "") or "")
    if ff:
        env["PATH"] = ff + os.pathsep + env.get("PATH", "")
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def gpu_by_nvidia_smi():
    """ComfyUI 没起来时退而求其次，用 nvidia-smi 读显存。

    返回 (文本, 本机是否有 nvidia-smi)：可用=False 时调用方应停止每 5 秒再试 ——
    反复 spawn 子进程既浪费，也是杀软启发式扫描爱盯的行为。显存只是锦上添花，
    一切失败都静默降级（返回空文本）。
    """
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used,memory.total",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=8, creationflags=NO_WINDOW)
    except FileNotFoundError:
        return "", False
    except Exception:          # 超时 / 被杀：降级即可，不该影响探测循环
        return "", True
    if r.returncode != 0:      # 驱动异常时 stdout 是空的；显式判掉，不靠 IndexError 兜底
        return "", True
    try:
        used, total = r.stdout.strip().splitlines()[0].split(",")
        return "显存 %.1f/%.1fG" % (int(used) / 1024, int(total) / 1024), True
    except (IndexError, ValueError):     # 输出格式变了（换驱动/多卡）：当次拿不到而已
        return "", True


def probe_torch(cfg, timeout=30):
    """跑 ComfyUI 的 venv python 验证 torch 与 CUDA，返回 (ok, 版本, cuda 可用, 说明)。

    **只允许在后台线程调**：import torch 视环境要 3~15 秒，同步跑会把启动流程卡住。
    """
    py = str(cfg.get("comfy_py", "") or "")
    if not py or not os.path.isfile(py):
        return False, "", False, "未找到 ComfyUI Python：%s" % (py or "未配置")
    code = ("import torch;"
            "print(torch.__version__);"
            "print('1' if torch.cuda.is_available() else '0')")
    try:
        r = subprocess.run([py, "-c", code], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout,
                           creationflags=NO_WINDOW)
    except subprocess.TimeoutExpired:
        return False, "", False, "探测超时（%ds）：torch 导入过慢或 CUDA 初始化卡住" % timeout
    except Exception as exc:
        return False, "", False, "启动 Python 失败：%s" % exc
    out = [ln.strip() for ln in (r.stdout or "").splitlines() if ln.strip()]
    if r.returncode != 0 or len(out) < 2:
        tail = (r.stderr or "").strip().splitlines()
        return False, "", False, "python 返回 %s：%s" % (
            r.returncode, tail[-1] if tail else "无输出")
    return True, out[0], out[1] == "1", ""
