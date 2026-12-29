#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 / 校验 workflows/preset-index.json（启动器云端预设同步清单）。

清单只收录可被 ComfyUI 画布直接打开的 UI 工作流（带 nodes 数组），
不收录 API 图、画布原件、弃用目录与索引文件本身；路径按字典序稳定输出。
"""
import argparse
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOWS = os.path.join(ROOT, "workflows")
INDEX_PATH = os.path.join(WORKFLOWS, "preset-index.json")
SKIP_DIRS = {"_弃用-工作流", "SeedVR2-画布原件"}


def is_ui_workflow(path):
    try:
        with open(path, encoding="utf-8-sig") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return False
    return isinstance(data, dict) and isinstance(data.get("nodes"), list)


def build_index():
    files = []
    for dirpath, dirnames, filenames in os.walk(WORKFLOWS):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fn in sorted(filenames):
            if not fn.lower().endswith(".json"):
                continue
            path = os.path.join(dirpath, fn)
            if not is_ui_workflow(path):
                continue
            rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
            with open(path, "rb") as fh:
                data = fh.read()
            files.append({
                "path": rel,
                "sha256": hashlib.sha256(data).hexdigest(),
                "size": len(data),
            })
    files.sort(key=lambda x: x["path"])
    return {"version": 1, "files": files}


def render(index):
    return json.dumps(index, ensure_ascii=False, indent=2) + "\n"


def main():
    ap = argparse.ArgumentParser(description="生成或校验 workflows/preset-index.json")
    ap.add_argument("--check", action="store_true", help="只检查现有清单是否最新")
    args = ap.parse_args()
    text = render(build_index())
    if args.check:
        try:
            with open(INDEX_PATH, encoding="utf-8") as fh:
                old = fh.read()
        except OSError as exc:
            print("读取失败：%s" % exc)
            return 1
        if old != text:
            print("preset-index.json 已过期，请运行 python tools/update_workflow_index.py")
            return 1
        print("preset-index.json 已是最新")
        return 0
    with open(INDEX_PATH, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    print("已写入 %s（%d 份 UI 预设）" % (INDEX_PATH, len(build_index()["files"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
