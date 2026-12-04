# 问题：从 Temp 根目录跑脚本会遮蔽标准库

**TL;DR**：Python 把脚本所在目录放在 `sys.path[0]`；`C:\Temp` 里遗留的 `bisect.py` 会顶掉标准库 `bisect`，连解释器启动和第三方导入都可能崩。

- 问题：性能基准脚本放在 `C:\Temp`，运行时导入标准库直接报错，和脚本逻辑无关
- 根因：`python C:\Temp\xxx.py` 的 `sys.path[0]` 是 `C:\Temp`，目录里的同名文件优先于标准库
- 解决：脚本移进独立子目录（`C:\Temp\vus-bench\`）再运行
- 预防：一次性脚本不放在 Temp 根 / 用户主目录；不用标准库名命名；必要时用 `python -P` 或 `PYTHONSAFEPATH=1` 禁用脚本目录
