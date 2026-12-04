# 问题：PyInstaller 单文件按父 PID 找窗口永远为空

**TL;DR**：onefile 是“引导进程 + 子进程”两段；窗口属于子进程，用 `Start-Process` 拿到的父 PID 枚举 `MainWindowHandle` 永远是 0。

- 问题：exe 冒烟脚本按 `$p.MainWindowHandle` 找窗口，超时后误判“没开窗”
- 根因：PyInstaller onefile 先把文件解到 `_MEIPASS`，再拉起真正跑 Tk 的子进程
- 解决：按窗口标题 `Get-Process | Where-Object { $_.MainWindowTitle -like '*ComfyUI*' }` 找，再 `SetForegroundWindow`
- 预防：打包后的 GUI 冒烟不要假设 PID 一一对应；优先按标题 / 窗口类名找
