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
    # 构造返回时还没跑事件循环：显存探测必须是在后台线程里，不应阻塞首屏
    check(getattr(app, "_vram_probe_done", True) is False,
          "显存探测异步启动（构造返回时未同步等待 nvidia-smi）")
    for _ in range(6):
        root.update_idletasks()
        root.update()

    # 1) 部署卡搬成 mixin 后，宿主是否真的接上了
    check(hasattr(app, "_build_deploy_card"), "App 继承到 _build_deploy_card")
    check(hasattr(app, "_deploy_action") and hasattr(app, "_set_deploy_row"),
          "部署卡方法齐全（_deploy_action / _set_deploy_row）")
    check(isinstance(app, v.部署卡.部署卡), "App 实例是 部署卡 mixin 的实例")
    check(not hasattr(v.部署卡, "CONFIG"), "部署卡不依赖全局 CONFIG 注入")
    pbtns = getattr(app, "_profile_btns", {})
    check(set(pbtns) == {"12g", "16g"}, "顶栏显存档 12G / 16G 两个按钮存在")
    check(all(b.winfo_width() >= b._w0 for b in pbtns.values()),
          "显存档按钮实际宽 ≥ 需求宽（无文字裁切）")
    check(v.CONFIG.get("vram_profile") in ("12g", "16g"),
          "显存档位已解析：%s" % v.CONFIG.get("vram_profile"))

    # 2) 部署卡真的刷出了清单全部条目
    rows = app.deploy.inventory()
    total = len(v.部署卡.dl.DEPLOY_ITEMS)
    check(len(rows) == total, "清单 %d 项（实际 %d）" % (total, len(rows)))
    print("        就绪 %d / %d" % (sum(1 for r in rows if r[2] == "就绪"), total))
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

    # 显存探测回调应经后台线程回到主线程（本机有 nvidia-smi 时很快完成）
    deadline = _t.time() + 6
    while not app._vram_probe_done and _t.time() < deadline:
        root.update()
        _t.sleep(0.05)
    check(app._vram_probe_done, "后台显存探测结果已回到主线程")
    print("        显存探测：%s，档位 %s" % (app._gpu_total_gb, v.CONFIG.get("vram_profile")))

    # 4) 单页启动器：没有引擎 / 批量 / 工作流下拉，只剩四块卡
    check(not hasattr(app, "_select_nav"), "引擎导航已移除")
    check(not hasattr(app, "card_wf") and not hasattr(app, "_run_btn"),
          "引擎表单 / 批量按钮已移除")
    check(not hasattr(app, "mm_prompt"), "提示词编辑器已移除")

    app._refresh_workflows()
    root.update_idletasks()
    check("份" in app.wf_sum.cget("text"), "工作流摘要已填充：%s" % app.wf_sum.cget("text"))
    check(app.wf_path.cget("text").endswith(("workflows", "workflow-library")),
          "工作流目录路径正确")
    wf_btns = list(getattr(app, "wf_btns", None).winfo_children()) if getattr(app, "wf_btns", None) else []
    check(len(wf_btns) == 2 and all(w.winfo_width() >= w._w0 for w in wf_btns),
          "工作流卡两个按钮（打开 / 同步预设）无文字裁切")

    check(app._deploy_sum is not None and app._deploy_sum.cget("text").startswith("就绪"),
          "环境摘要已填充：%s" % (app._deploy_sum.cget("text") if app._deploy_sum else ""))

    btns = [w for w in app.btn_primary.master.winfo_children()]
    check(len(btns) == 3, "服务卡三个动作按钮（实际 %d）" % len(btns))
    check(all(w.winfo_width() >= w._w0 for w in btns),
          "服务卡按钮实际宽 ≥ 需求宽（无文字裁切）")

    # 4.1) 主页面输出目录条：路径显示 + 打开按钮可点 + 不出底边
    root.update_idletasks()
    check(getattr(app, "out_btn", None) is not None
          and app.out_btn.cget("text") == "打开输出目录",
          "主页面输出目录按钮存在")
    check(app.out_path.cget("text") == (v.CONFIG.get("output_dir") or "（未配置）"),
          "主页面输出目录路径与配置一致：%s" % app.out_path.cget("text"))
    check(app.out_btn.winfo_width() >= app.out_btn._w0,
          "输出目录按钮实际宽 ≥ 需求宽（无文字裁切）")
    from unittest import mock as _mock
    with _mock.patch.object(v.rt, "open_path", return_value=True) as _op, \
            _mock.patch.object(v.os.path, "isdir", return_value=True):
        app._open_output_dir()
    check(_op.call_args == _mock.call("dir", v.CONFIG.get("output_dir", "").strip()),
          "输出目录按钮调用系统打开目录")
    _btn_bottom = app.out_btn.winfo_rooty() + app.out_btn.winfo_height() - root.winfo_rooty()
    check(_btn_bottom <= root.winfo_height(),
          "输出目录按钮在窗口可视区内（底 %d ≤ 高 %d）" % (_btn_bottom, root.winfo_height()))

    app._open_settings_window()
    root.update_idletasks()
    check(app._settings_win is not None and app._settings_win.winfo_exists(),
          "设置弹窗能打开")
    check(hasattr(app, "settings") and len(app.settings._items) >= 5,
          "设置项已铺开")
    app._settings_win.destroy()
    app._settings_win = None

    app._open_deploy_window()
    root.update_idletasks()
    check(app._deploy_win is not None and app._deploy_win.winfo_exists(),
          "部署清单弹窗能打开")
    check(len(getattr(app, "_deploy_row_cells", {})) == total,
          "部署清单行全部渲染（%d 行）" % len(getattr(app, "_deploy_row_cells", {})))
    app._deploy_win.destroy()
    app._deploy_win = None

    check(app.update_link is not None and app.update_link.cget("text") == "检查更新",
          "顶栏在线更新入口存在")
    app._on_update_event("downloading", {"version": "9.9.9", "size": 13000000})
    root.update_idletasks()
    check(app._update_win is not None and app._update_win.winfo_exists(),
          "更新下载进度弹窗能打开")
    app._on_update_event("progress", {"downloaded": 6500000, "total": 13000000})
    root.update_idletasks()
    check("50%" in app._update_pct.cget("text"), "更新进度显示 50%")
    app._on_update_event("cancelled", {})
    root.update_idletasks()
    check(app._update_win is None, "更新弹窗能正常关闭")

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
