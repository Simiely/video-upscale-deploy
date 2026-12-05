# -*- coding: utf-8 -*-
"""界面冒烟（手动跑，不参与 unittest 自动发现）：真建 Tk、真建 App、留截图。

**为什么它在仓库里**：拆 mixin（v1.5.0 把部署卡搬去 `部署卡.py`）这类改动，
import 阶段完全看不出问题——方法搬过去了、宿主没接上，只有 App 实例化到那一步才炸。
本脚本就是那道闸：13 条断言 + 一张截图。

跑法（必须用带 tkinter 的解释器）：
    python launcher/tests/manual/smoke_ui.py

依赖：tkinter（必需）、Pillow（可选，仅截图用，没装就跳过）。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LAUNCHER = os.path.dirname(os.path.dirname(HERE))          # launcher/tests/manual → launcher


def _session_locked():
    """Windows 锁屏时 ImageGrab 只会抓到锁屏壁纸，和 UI 无关，直接跳过截图。"""
    if sys.platform != "win32":
        return False
    try:
        import subprocess
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq LogonUI.exe", "/NH"],
                             capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=5,
                             creationflags=0x08000000)
        return "LogonUI.exe" in (out.stdout or "")
    except Exception:
        return False

# ⚠️ 必须**强制覆盖**，不能用 setdefault：父进程可能是别的 PyInstaller 程序，
# 会把 TCL_LIBRARY 留在环境里指向它自己的 _tcl_data，报
# "version conflict for package Tcl: have 8.6.15, need exactly 8.6.12"。
if sys.platform == "win32":
    _base = sys.base_prefix
    os.environ["TCL_LIBRARY"] = os.path.join(_base, "tcl", "tcl8.6")
    os.environ["TK_LIBRARY"] = os.path.join(_base, "tcl", "tk8.6")

sys.path.insert(0, LAUNCHER)
os.chdir(LAUNCHER)

try:
    import tkinter as tk
except ImportError:
    sys.exit("本脚本需要带 tkinter 的 Python（当前解释器没有）。")

import 视频方案启动器 as v  # noqa: E402

fails = []


def check(cond, msg):
    print(("  PASS " if cond else "  FAIL ") + msg)
    if not cond:
        fails.append(msg)


def main():
    root = tk.Tk()
    app = v.App(root)
    for _ in range(6):
        root.update_idletasks()
        root.update()

    # 1) 部署卡搬成 mixin 后，宿主是否真的接上了
    check(hasattr(app, "_build_deploy_card"), "App 继承到 _build_deploy_card")
    check(hasattr(app, "_deploy_action") and hasattr(app, "_set_deploy_row"),
          "部署卡方法齐全（_deploy_action / _set_deploy_row）")
    check(isinstance(app, v.部署卡.部署卡), "App 实例是 部署卡 mixin 的实例")
    check(v.部署卡.CONFIG is v.CONFIG, "部署卡.CONFIG 与主程序是同一个字典")

    # 2) 部署卡真的刷出了 15 项
    rows = v.dw.deploy_inventory(v.CONFIG)
    check(len(rows) == 15, "清单 15 项（实际 %d）" % len(rows))
    print("        就绪 %d / 15" % sum(1 for r in rows if r[2] == "就绪"))
    sum_lab = getattr(app, "_deploy_sum", None)
    check(sum_lab is not None, "侧栏部署摘要控件存在")
    if sum_lab is not None:
        txt = sum_lab.cget("text")
        print("        摘要文案：%s" % txt)
        check(txt.startswith("就绪"), "摘要文案已填充")

    # 3) 日志漏斗没断：日志是「线程写队列 → 主线程 after(150) 取」两段式，
    #    单次 update 吃不到，要让事件循环真跑一会儿。
    app.log("[自检] 冒烟：这是一行测试日志", "dim")
    import time as _t
    for _ in range(20):
        root.update()
        _t.sleep(0.05)
    check("冒烟" in app.logtxt.get("1.0", "end-1c"), "日志能进日志区")

    # 4) 三张引擎表单都能建（拆 engine_forms 后宿主协议要接全）
    app._select_nav("seedvr2", scroll=False)
    root.update_idletasks()
    check(app.card_wf is not None and app._run_btn is not None
          and app.sv_res.value == "1080" and app._run_btn._text == "开始批量任务",
          "SeedVR2 表单：工作流 + 短边 1080 + 开始批量任务")

    app._select_nav("minimax", scroll=False)
    root.update_idletasks()
    check(app.mm_prompt is not None and app._mm_prompt_text() != "",
          "MiniMax 表单带默认提示词")
    app.mm_prompt.insert("end", " 冒烟提示词")
    app._select_nav("flashvsr", scroll=False)
    root.update_idletasks()
    check(app.card_wf is not None and app._run_btn is not None
          and app.fv_scale.value == "2x" and app._run_btn._text == "开始批量任务",
          "FlashVSR 表单：工作流 + 倍数 2x + 开始批量任务")
    check(hasattr(app, "btn_folder") and app.btn_folder._text == "工作流文件夹",
          "服务卡接上「工作流文件夹」")
    check(not hasattr(app, "wf_card") and not hasattr(app, "right_col"),
          "右栏工作流模块已移除（v1.8.1）")
    check(app.wf_nodes is not None, "工作流下拉下方状态行存在")
    app._select_nav("minimax", scroll=False)
    root.update_idletasks()
    check("冒烟提示词" in app._mm_prompt_text(), "切走再切回不丢提示词")
    check(app._run_btn is not None and "ComfyUI" in app._run_btn._text,
          "MiniMax 只留「打开 ComfyUI 网页」")
    app._select_nav("flashvsr", scroll=False)
    root.update_idletasks()

    # 5) 体积口径（1 GB = 10⁹）
    check(v.rt.human_size(20970379616) == "20.97 GB", "human_size 口径正确（20.97 GB）")

    root.update_idletasks()
    w, h = root.winfo_width(), root.winfo_height()
    # 截图前把指针移到窗口外：按钮 hover / 品牌 logo 提示都会改变像素，
    # 指针停在窗口内任何位置都可能触发 tooltip，最稳的是移到窗口右下角之外。
    try:
        root.event_generate("<Motion>", warp=True, x=w + 30, y=h + 30)
        for _ in range(6):
            root.update()
            _t.sleep(0.05)
    except Exception:
        pass

    # 抓图前把窗口提到最前：指针移出后别的窗口可能盖上来，截到浏览器就白比了
    try:
        root.deiconify()
        root.state("normal")
        root.lift()
        root.attributes("-topmost", True)
        root.update()
        _t.sleep(0.2)          # 等窗口动画结束，避免抓到过渡帧
    except Exception:
        pass

    print("        窗口 %dx%d" % (w, h))

    if _session_locked():
        print("        截图跳过：Windows 会话已锁定")
    else:
        try:
            import tempfile
            from PIL import ImageGrab
            x, y = root.winfo_rootx(), root.winfo_rooty()
            shot = os.path.join(tempfile.gettempdir(), "launcher-smoke.png")
            ImageGrab.grab(bbox=(x, y, x + w, y + h)).save(shot)
            print("        截图（屏幕抓取）：%s" % shot)
        except Exception as exc:              # 截图只是留证，装不上 Pillow 不算失败
            print("        截图跳过：%r" % (exc,))
        finally:
            try:
                root.attributes("-topmost", False)
            except Exception:
                pass

    root.destroy()
    print("\n结果：", "全部通过" if not fails else "有 %d 项失败" % len(fails))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
