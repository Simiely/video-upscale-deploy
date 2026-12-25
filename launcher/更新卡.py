# -*- coding: utf-8 -*-
"""更新卡 —— 顶栏「检查更新」入口、确认/进度弹窗与退出替换流程。

界面只在主线程碰控件；检查/下载在 UpdateController 里跑。
依赖方向：主程序 → 更新卡 → ui_kit / 在线更新 / 运行时（不反向依赖主程序）。
"""
import tkinter as tk
from tkinter import messagebox

import 运行时 as rt
import ui_kit
from ui.dialogs import center_on_parent
from ui_kit import S, f, BG, CARD2, TXT, TXT2, BLUE, MUTED


def _size_text(n):
    return "0 B" if not n or n <= 0 else rt.human_size(n)


class 更新卡:  # pylint: disable=no-member
    """App 的在线更新 mixin：只做界面与退出编排，业务全部走 self.update。

    self.log / self.root / self.update / self.jobs / self.service 等由主程序 App 提供，
    pylint 看不到 mixin 拼装关系，类级关闭 no-member（与部署卡一致）。
    """

    def _init_update(self):
        self.update_link = None
        self._update_win = None
        self._update_bar = None
        self._update_pct = None
        self._update_title = None
        self._update_cancel_btn = None

    # ---------------------------------------------------------------- 顶栏
    def _build_update_link(self, parent):
        self.update_link = ui_kit.LinkButton(
            parent, text="检查更新", command=self._on_update_link, bg=BG,
            fg=TXT2, font=f(9))
        self.update_link.pack(side="left", padx=(0, S(10)))

    def _set_update_link(self, text, color=TXT2):
        if self.update_link is None:
            return
        self.update_link.configure(state="normal")
        self.update_link.set_text(text)
        self.update_link.set_fg(color, hover=color)

    def _on_update_link(self):
        if self.update.has_update():
            self._confirm_update()
        else:
            self.update.check(manual=True)

    # ---------------------------------------------------------------- 事件
    def _on_update_event(self, kind, payload=None):
        handler = getattr(self, "_update_ev_" + str(kind), None)
        if handler is not None:
            handler(payload or {})

    def _update_ev_checking(self, payload):
        if payload.get("manual"):
            self._set_update_link("检查中…", TXT2)
            self.update_link.configure(state="disabled")

    def _update_ev_available(self, payload):
        self._set_update_link("发现新版本 v%s" % payload.get("version", ""), BLUE)
        if payload.get("manual"):
            self._confirm_update()

    def _update_ev_latest(self, payload):
        self._set_update_link("检查更新", TXT2)
        if payload.get("manual"):
            messagebox.showinfo("检查更新", "已是最新版本 v%s。" % payload.get("version", ""),
                                parent=self.root)

    def _update_ev_manual_required(self, payload):
        self._set_update_link("检查更新", TXT2)
        if payload.get("manual"):
            messagebox.showwarning("需要手动下载", payload.get("message", ""), parent=self.root)

    def _update_ev_unsupported(self, payload):
        self._set_update_link("检查更新", TXT2)
        if payload.get("manual"):
            messagebox.showinfo("在线更新", payload.get("message", ""), parent=self.root)

    def _update_ev_busy(self, payload):
        if payload.get("manual"):
            self.log("[更新] 正在检查或下载更新，请稍候", "dim")

    def _update_ev_error(self, payload):
        self._close_update_dialog()
        if self.update.has_update():
            self._set_update_link("发现新版本 v%s" % self.update.info.get("version", ""), BLUE)
        else:
            self._set_update_link("检查更新", TXT2)
        if payload.get("manual"):
            messagebox.showerror("在线更新失败", payload.get("message", "未知错误"),
                                 parent=self.root)

    def _update_ev_downloading(self, payload):
        self._open_update_dialog(payload)

    def _update_ev_progress(self, payload):
        self._update_progress(payload)

    def _update_ev_ready(self, payload):
        self._close_update_dialog()
        self._apply_update_and_exit(payload.get("staging", ""), payload.get("version", ""))

    def _update_ev_cancelled(self, _payload):
        self._close_update_dialog()
        self._reset_update_link_after_cancel()

    def _reset_update_link_after_cancel(self):
        if self.update.has_update():
            self._set_update_link("发现新版本 v%s" % self.update.info.get("version", ""), BLUE)
        else:
            self._set_update_link("检查更新", TXT2)

    # ---------------------------------------------------------------- 确认与进度
    def _confirm_update(self):
        info = self.update.info or {}
        if not info:
            return
        notes = (info.get("notes") or "").strip()
        if len(notes) > 600:
            notes = notes[:600] + "…"
        msg = ("当前版本：v%s\n最新版本：v%s\n更新包大小：%s\n"
               % (self.update.app_version, info.get("version", ""),
                  _size_text(info.get("size", 0))))
        if notes:
            msg += "\n更新说明：\n%s\n" % notes
        msg += ("\n下载完成后会自动重启启动器完成替换；本程序启动的 ComfyUI 服务会一并关闭。\n"
                "是否现在更新？")
        if not messagebox.askyesno("发现新版本", msg, parent=self.root):
            self.log("[更新] 已暂缓更新 v%s" % info.get("version", ""), "dim")
            return
        self.update.start_download()

    def _open_update_dialog(self, payload):
        if self._update_win is not None and self._update_win.winfo_exists():
            return
        win = tk.Toplevel(self.root)
        win.title("在线更新")
        win.configure(bg=BG)
        win.resizable(False, False)
        w, h = S(430), S(190)
        win.geometry("%dx%d" % (w, h))
        win.transient(self.root)
        win.protocol("WM_DELETE_WINDOW", self._cancel_update)
        self._update_win = win

        body = tk.Frame(win, bg=BG)
        body.pack(fill="both", expand=True, padx=S(18), pady=S(16))
        title = tk.Label(body, text="正在下载 v%s" % payload.get("version", ""),
                         bg=BG, fg=TXT, font=f(10, True), anchor="w")
        title.pack(fill="x")
        pct = tk.Label(body, text="0%% · 0 B / %s" % _size_text(payload.get("size", 0)),
                       bg=BG, fg=TXT2, font=f(8), anchor="w")
        pct.pack(fill="x", pady=(S(6), S(6)))
        bar = ui_kit.ProgressBar(body, outer=BG, track=CARD2, bar=BLUE)
        bar.pack(fill="x")
        tk.Label(body, text="下载完成后会自动重启并替换启动器。", bg=BG, fg=MUTED,
                 font=f(8), anchor="w").pack(fill="x", pady=(S(10), 0))
        cancel = ui_kit.RButton(body, text="取消下载", command=self._cancel_update,
                                fill=CARD2, fg=TXT, outer=BG, font=f(9), pady=5)
        cancel.pack(anchor="e", pady=(S(10), 0))
        self._update_bar = bar
        self._update_pct = pct
        self._update_title = title
        self._update_cancel_btn = cancel
        center_on_parent(win, self.root)

    def _update_progress(self, payload):
        if self._update_win is None or not self._update_win.winfo_exists():
            return
        cur = int(payload.get("downloaded") or 0)
        total = int(payload.get("total") or 0)
        pct = max(0, min(100, int(cur * 100 / total))) if total else 0
        if self._update_bar is not None:
            self._update_bar.set(pct)
        if self._update_pct is not None:
            text = "%d%% · %s / %s" % (pct, _size_text(cur), _size_text(total))
            self._update_pct.configure(text=text)

    def _cancel_update(self):
        if self.update.busy():
            self.update.cancel()
            if self._update_cancel_btn is not None:
                self._update_cancel_btn.set_state("disabled")
                self._update_cancel_btn.set_text("正在取消…")
            self.log("[更新] 正在取消下载…", "dim")
        else:
            self._close_update_dialog()

    def _close_update_dialog(self):
        win, self._update_win = self._update_win, None
        self._update_bar = self._update_pct = None
        self._update_title = self._update_cancel_btn = None
        if win is not None:
            try:
                if win.winfo_exists():
                    win.destroy()
            except Exception:
                pass

    # ---------------------------------------------------------------- 退出替换
    def _apply_update_and_exit(self, staging, version):
        try:
            self.update.launch_apply(staging, version)
        except Exception as exc:
            self.log("[更新] 启动替换脚本失败：%s" % exc, "err")
            messagebox.showerror("在线更新失败",
                                 "无法启动更新：%s\n当前仍在使用 v%s。" % (exc, self.update.app_version),
                                 parent=self.root)
            self._set_update_link("检查更新", TXT2)
            return
        self._closing = True
        self.log("[更新] 替换脚本已启动，正在退出并重启到 v%s…" % version, "hi")
        try:
            self.logtxt.drain()
        except Exception:
            pass
        self.jobs.shutdown()
        self.service.shutdown(True)
        if self.deploy.busy():
            self.deploy.shutdown()
        self.update.shutdown()
        self.logfile.close()
        self.root.destroy()