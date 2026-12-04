# 问题：画布导出的子图实例（UUID 节点）无法推送

**TL;DR**：ComfyUI 新版画布把子图存成 `type` / `class_type` 为 UUID 的节点，`/object_info` 里没有它，UI→API 转换必失败。

- 问题：选 ComfyUI 里保存的 MiniMax 图推送，报"图里有本机 ComfyUI 认不了的节点（79dd8a95-…）——请在 ComfyUI 里展开后再存"
- 根因：子图是画布层概念，导出成 UI 图后只剩 UUID 引用；转换器只认真实节点类型，`/object_info` 也不可能列出 UUID
- 解决：推送前检测 UUID 节点，自动改用 `workflows/` 下**同名 API 版本**并提示换了哪份；找不到同名 API 版才保留原提示
- 预防：给用户的方案统一以 API 图入库；UI 原件（`SeedVR2-画布原件/`）只作画布参照，不参与部署、不加 `[API] ` 前缀
