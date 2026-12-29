# -*- coding: utf-8 -*-
"""DeployController —— 部署清单的安装 / 下载 / 恢复任务。

界面仍在 `部署卡.py`；本控制器只跑进程与网络，进度通过回调回主线程。
依赖方向：controllers → 部署清单 / 部署下载 / 运行时；不 import tkinter / ui。
"""
import os
import subprocess
import time

import 部署清单 as dl
import 部署下载 as dw
import 预设同步 as ps
import 运行时 as rt
from 运行时 import strip_ansi

JOB_WORKFLOW_REMOTE = "workflows_remote"


class DeployController:
    def __init__(self, config, *, log, post, jobs, set_row, refresh, on_restored, closing,
                 on_workflows_synced=None):
        self.config = config
        self.log = log
        self.post = post                  # 投递回主线程，通常是 uiqueue.put
        self.jobs = jobs                  # JobRunner
        self.set_row = set_row            # (key, text) -> None，主线程写弹窗"大小"列
        self.refresh = refresh            # () -> None，主线程重跑探测并重建界面
        self.on_restored = on_restored    # () -> None，恢复完成后刷新清单 + 工作流下拉
        self.on_workflows_synced = on_workflows_synced
        self.closing = closing            # () -> bool

        self.running = False
        self.proc = None
        self._children = rt.ProcessRegistry()
        self._pct = -10
        self._last_log = 0
        self._mark = (0, 0)

    # ---------------------------------------------------------------- 公共入口
    def install(self, key, script):
        """一键安装：互斥 + 校验脚本存在 + 后台跑安装脚本。"""
        if self.running:
            self.log("[部署] 已有任务在跑，先等它结束", "warn")
            return
        script_path = os.path.join(self.config["deploy_root"], script)
        if not os.path.isfile(script_path):
            self.log("[部署] 找不到安装脚本：%s" % script_path, "err")
            return
        item = dl.by_key(key)
        if item and not self._disk_gate(item):
            return
        self.log("[部署] 开始：%s（%s）" % (key, os.path.basename(script_path)), "hi")
        self._start(self._run_install, key, script_path)

    def install_builtin(self, key):
        """内置安装器：不走 .ps1，便于复用 GitHub 镜像回退与 ffmpeg 能力校验。"""
        if self.running:
            self.log("[部署] 已有任务在跑，先等它结束", "warn")
            return
        item = dl.by_key(key)
        if not item:
            return
        name = item.get("installer")
        if name != "ffmpeg":
            self.log("[部署] 未知的内置安装器：%s" % name, "err")
            return
        if not self._disk_gate(item):
            return
        self._reset_progress()
        self.log("[部署] 开始安装 %s（内置安装器：GitHub 直连 + 镜像回退）" % item["name"], "hi")
        self._start(self._run_builtin, item)

    def restore(self, key):
        """从部署仓库拷内置资源（如工作流 json）。"""
        if self.running:
            self.log("[部署] 已有任务在跑，先等它结束", "warn")
            return
        item = dl.by_key(key)
        if not item:
            return
        self._start(self._run_restore, item)

    def download(self, key):
        """HF 镜像补单文件（P1）。"""
        if self.running:
            self.log("[部署] 已有任务在跑，先等它结束", "warn")
            return
        item = dl.by_key(key)
        if not item or not item.get("hf") or item.get("manual"):
            self.log("[部署] %s 需要手动下载或没有下载源，按清单说明放到目标目录" % key, "warn")
            return
        root = dw.resolve_deploy_root(self.config, item.get("root", "comfy_dir"))
        if not root:
            self.log("[部署] 目标根目录没配置，无法下载：%s" % item.get("root"), "err")
            return
        if not self._disk_gate(item):
            return
        self._reset_progress()
        self.log("[部署] 开始下载：%s ← %s（优先 ModelScope，分段并行）"
                 % (item["name"], item["hf"]), "hi")
        self._start(self._run_download, item, root)

    # ---------------------------------------------------------------- 清单与同步
    def inventory(self):
        """本机部署盘点。UI 只走控制器，不再直接 import 部署下载。"""
        return dw.deploy_inventory(self.config)

    def sync_workflows(self):
        """启动时静默同步内置工作流模板。返回 (新增, 更新, 说明)。"""
        return dw.auto_sync_workflows(self.config)

    def _remote_job_busy(self):
        checker = getattr(self.jobs, "is_busy", None)
        return bool(checker(JOB_WORKFLOW_REMOTE)) if checker else False

    def sync_workflows_remote(self, manual=False):
        """检查并拉取 GitHub 云端预设；失败自动回退本地内置，不阻塞主线程。"""
        if self.closing():
            return False
        if self._remote_job_busy():
            if manual:
                self.log("[工作流] 云端预设同步正在进行，请稍候", "dim")
            return False
        if manual:
            self.log("[工作流] 正在检查 GitHub 云端预设…", "dim")
        ok = self.jobs.submit(
            JOB_WORKFLOW_REMOTE,
            lambda: self._run_remote_sync(manual),
            on_done=self._remote_sync_done,
            on_error=self._remote_sync_error,
        )
        if not ok and manual:
            self.log("[工作流] 云端预设同步未能启动", "warn")
        return ok

    def _run_remote_sync(self, manual):
        """后台线程：云端清单同步；任何失败都回退本机内置补齐。"""
        try:
            added, updated, skipped, downloaded, msg = ps.sync_remote(
                self.config, proxy=dw.proxy_for("GitHub"))
            return {
                "ok": True, "manual": bool(manual), "added": added,
                "updated": updated, "skipped": skipped,
                "downloaded": downloaded, "msg": msg,
            }
        except Exception as exc:
            try:
                local_added, local_updated, local_msg = dw.auto_sync_workflows(self.config)
            except Exception as fallback_exc:
                local_added, local_updated = 0, 0
                local_msg = str(fallback_exc)
            return {
                "ok": False, "manual": bool(manual), "error": str(exc),
                "local_added": local_added, "local_updated": local_updated,
                "local_msg": local_msg,
            }

    def _remote_sync_done(self, res):
        """主线程：记录云端同步结果并刷新工作流摘要。"""
        manual = bool(res.get("manual"))
        if res.get("ok"):
            added, updated = res.get("added", 0), res.get("updated", 0)
            skipped, downloaded = res.get("skipped", 0), res.get("downloaded", 0)
            checked = added + updated + skipped
            if added or updated:
                self.log("[工作流] 云端预设已同步：新增 %d，更新 %d，下载 %d 份（检查 %d 份，跳过 %d 份）"
                         % (added, updated, downloaded, checked, skipped), "ok")
            elif manual:
                self.log("[工作流] 云端预设已是最新（检查 %d 份，跳过 %d 份）"
                         % (checked, skipped), "dim")
        else:
            self.log("[工作流] 云端预设同步失败，已回退本地内置：%s"
                     % res.get("error", ""), "warn" if manual else "dim")
            added, updated = res.get("local_added", 0), res.get("local_updated", 0)
            if added or updated:
                self.log("[工作流] 本地内置补同步：新增 %d，更新 %d"
                         % (added, updated), "dim")
        changed = bool(res.get("added") or res.get("updated")
                       or res.get("local_added") or res.get("local_updated"))
        if changed and self.on_workflows_synced is not None:
            self.on_workflows_synced()

    def _remote_sync_error(self, exc, _tb):
        self.log("[工作流] 云端预设同步异常，已保留本地预设：%s" % exc, "warn")

    # ---------------------------------------------------------------- 退出清理
    def busy(self):
        """部署是否仍在进行（安装/下载/恢复，或任一已登记子进程还活着）。"""
        if self.running:
            return True
        p = self.proc
        if p is not None and p.poll() is None:
            return True
        return bool(self._children.active())

    def shutdown(self):
        """退出路径：关闭登记表并杀掉全部已登记子进程树（含 curl / PowerShell）。"""
        self._children.shutdown()
        p = self.proc
        if p is not None and p.poll() is None:
            try:
                rt.kill_pid(p.pid)
            except Exception:
                pass      # 退出路径：保底清理失败不该阻止窗口关闭
        self.running = False

    def _start(self, fn, *args):
        self.running = True
        if not self.jobs.submit("deploy", lambda: fn(*args)):
            self.running = False
            self.log("[部署] 已有任务在跑，先等它结束", "warn")
            return False
        return True

    def _reset_progress(self):
        self._pct = -10
        self._last_log = 0
        self._mark = (time.time(), 0)

    def _disk_gate(self, item):
        """安装/下载前的磁盘预检（v1.4.0）。空间不够就拦下并说清差多少。"""
        ok, free, need, root = dw.disk_check(self.config, item)
        if need:
            self.log("[部署] %s 目标盘剩余 %s，需要约 %s"
                     % (root or "目标盘", rt.human_size(free), rt.human_size(need)), "dim")
        if not ok:
            self.log("[部署] 空间不足：%s 只剩 %s，%s 需要约 %s —— 先清理磁盘再试"
                     % (root or "目标盘", rt.human_size(free), item["name"],
                        rt.human_size(need)), "err")
        return ok

    # ---------------------------------------------------------------- 后台任务
    def _run_install(self, key, script_path):
        """后台线程：跑安装脚本，stdout/stderr 逐行清洗后流进统一日志窗。

        注意：必须用 `-Command` 包一层并显式设 UTF-8。`-File` 在没有控制台窗口时
        （CREATE_NO_WINDOW）按系统 OEM 代码页输出，中文会变乱码；这是项目里
        早已踩过的坑，安装脚本也不例外。
        """
        ps = script_path.replace("'", "''")
        if self.closing():
            self.running = False
            return
        cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
               "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
               "$env:PYTHONIOENCODING='utf-8';"
               "& '%s'; exit $LASTEXITCODE" % ps]
        try:
            proc = subprocess.Popen(
                cmd, cwd=self.config["deploy_root"],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
                creationflags=rt.NO_WINDOW)
            if not self._children.add(proc):
                self.log("[部署] 已取消：启动器正在退出", "warn")
                return
            self.proc = proc
            for line in proc.stdout:
                self.log("[部署] " + strip_ansi(line).rstrip(), "dim")
            proc.wait()
            if proc.returncode == 0:
                self.log("[部署] %s 完成" % key, "ok")
            else:
                self.log("[部署] %s 失败（退出码 %s）" % (key, proc.returncode), "err")
        except Exception as e:
            self.log("[部署] %s 启动失败：%s" % (key, e), "err")
        finally:
            self.proc = None
            self.running = False
            self.post(self.refresh)       # 后台线程不碰控件，回主线程刷新
            if key.startswith("node_"):
                self.log("[部署] 装了节点，必要时重启 ComfyUI 生效", "warn")

    def _run_builtin(self, item):
        """后台线程：运行时.install_ffmpeg（下载 → 解压 → 能力探测）。"""
        try:
            ok, msg = dw.install_ffmpeg(
                self.config,
                on_progress=lambda cur, tot, k=item["key"]: self.item_progress(
                    k, "安装", cur, tot),
                registry=self._children)
            self.log("[部署] %s：%s" % (item["name"], msg), "ok" if ok else "err")
        except Exception as exc:
            self.log("[部署] %s 安装异常：%s" % (item["name"], exc), "err")
        finally:
            self.running = False
            self.post(self.refresh)

    def _run_restore(self, item):
        """后台线程：把部署仓库里的内置资源铺到目标目录（幂等，已存在跳过）。"""
        try:
            self.log("[部署] 恢复 %s ← 部署仓库" % item["name"], "hi")
            copied, skipped, msg = dw.restore_workflows(self.config)
            if copied or skipped:
                self.log("[部署] %s：新复制 %d 个，已存在跳过 %d 个" % (msg, copied, skipped), "ok")
            else:
                self.log("[部署] 恢复失败：%s" % msg, "err")
        except Exception as exc:
            self.log("[部署] 恢复异常：%s" % exc, "err")
        finally:
            self.running = False
            self.post(self.on_restored)   # 铺完立刻刷新工作流下拉

    def _run_download(self, item, root):
        """后台线程：逐文件补下（断点续传），进度按 10% 打一行。"""
        try:
            files = list(item["check"])
            paths = dl.hf_paths_of(item)
            exps = dl.expects_of(item)
            shas = dl.sha256_of(item)
            for rel, hf_path, exp, sha in zip(files, paths, exps, shas):
                if self._children.closed:
                    self.log("[部署] 已取消：启动器正在退出", "warn")
                    return
                dest = os.path.join(root, rel.replace("/", os.sep))
                self.log("[部署] 下载 %s（%s）"
                         % (hf_path, rt.human_size(exp) if exp else "大小未知"), "dim")
                ok, size, msg = dw.hf_pull(
                    item["hf"], hf_path, dest, expect=exp, sha256=sha,
                    on_progress=lambda cur, tot, k=item["key"]: self.item_progress(
                        k, "下载", cur, tot),
                    registry=self._children)
                if not ok:
                    self.log("[部署] %s 失败：%s" % (hf_path, msg), "err")
                    return
                self.log("[部署] %s 完成（%s）" % (hf_path, msg), "ok")
            self.log("[部署] %s 下载完成" % item["name"], "ok")
            if item["key"].startswith("node_"):
                self.log("[部署] 装了节点，必要时重启 ComfyUI 生效", "warn")
        except Exception as e:
            self.log("[部署] 下载异常：%s" % e, "err")
        finally:
            self.running = False
            self.post(self.refresh)

    # ---------------------------------------------------------------- 进度
    def item_progress(self, key, verb, cur, total):
        """下载/安装进度（后台线程调）。

        两路输出：① 弹窗里该条目的「大小」列就地刷新（经 post 回主线程，绝不跨线程碰控件）；
        ② 日志每 10% 一行（20 GB 逐 MB 刷会淹掉日志窗）。
        """
        if not total:
            # 镜像没返回 Content-Length 时按"已下多少"显示，每 100 MB 记一行
            txt = "%s · 已下 %s" % (verb, rt.human_size(cur))
            self.post(lambda: self.set_row(key, txt))
            if cur - self._last_log >= 100 * 1024 * 1024:
                self._last_log = cur
                self.log("[部署] %s %s：已下 %s" % (key, verb, rt.human_size(cur)), "dim")
            return
        pct = min(100, int(cur * 100 / total))
        txt = "%s %d%% · %s / %s" % (verb, pct, rt.human_size(cur), rt.human_size(total))
        self.post(lambda: self.set_row(key, txt))
        now = time.time()
        prev_t, prev_b = self._mark
        self._mark = (now, cur)
        speed = ""
        if now - prev_t > 0:
            mbps = (cur - prev_b) / 1048576.0 / (now - prev_t)
            if mbps > 0.05:
                speed = "，%.1f MB/s" % mbps
        if pct >= 100 or pct - self._pct >= 10:
            self._pct = pct
            self.log("[部署] %s %s中 %d%%（%s / %s%s）"
                     % (key, verb, pct, rt.human_size(cur), rt.human_size(total), speed), "dim")
