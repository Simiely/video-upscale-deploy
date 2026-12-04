# 问题：PrintWindow 抓 Tk 窗口全黑

**TL;DR**：`PrintWindow` 对 Tk 窗口经常只拿到黑帧；先试一次，检测全黑后降级 `ImageGrab` 并置前。

- 问题：exe 冒烟截图全黑，误判成“界面没渲染”
- 根因：Tk 的客户区绘制不走 `WM_PRINT`，`PrintWindow` 拿不到实际内容
- 解决：先 `PrintWindow`，采样判断全黑；全黑则 `SetForegroundWindow` + `ImageGrab.grab(bbox)`
- 预防：Windows GUI 截图不要只依赖 `PrintWindow`；保留降级路径，并在日志里打印实际用了哪种方式
