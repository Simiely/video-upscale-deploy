# -*- coding: utf-8 -*-
"""分层守卫：把重构后的依赖方向钉死。

这些规则不是"洁癖"，而是这次重构的验收条件：
  * ui/ 只做视图，不直接发 HTTP、起进程、读部署清单；
  * 运行时 不反向依赖 Tk；
  * state 保持纯数据，controllers 不碰 tkinter。

旧模块（部署卡 / 视频方案启动器）在迁移完成前仍允许 import tkinter 与业务模块；
ui/ 已按 base / containers / controls / data / dialogs 分层，禁止反向 import 门面。
"""
import ast
import os
import sys
import unittest

LAUNCHER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UI_DIR = os.path.join(LAUNCHER, "ui")
DOMAIN_DIR = os.path.join(LAUNCHER, "领域")
CONTROLLERS_DIR = os.path.join(LAUNCHER, "controllers")
STATE_FILE = os.path.join(LAUNCHER, "state.py")

sys.path.insert(0, LAUNCHER)

# UI 层禁止的 IO / 业务依赖（按顶层模块名匹配）
FORBIDDEN_IO = {"subprocess", "urllib", "http", "socket"}
FORBIDDEN_BIZ = {
    "运行时", "部署下载", "部署资源", "部署清单", "部署卡", "ui_kit",
    "视频方案启动器", "controllers", "services", "在线更新", "更新卡",
}


def _iter_py(root):
    for dirpath, _dirnames, filenames in os.walk(root):
        if "__pycache__" in dirpath:
            continue
        for name in filenames:
            if name.endswith(".py"):
                yield os.path.join(dirpath, name)


def _imports(path):
    """返回 [(模块名, 行号)]；相对 import 归一成绝对包名。"""
    with open(path, encoding="utf-8-sig") as fh:
        tree = ast.parse(fh.read(), filename=path)
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                out.append((alias.name, node.lineno))
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                # 本文件只检查 ui / controllers 内部相对 import，统一跳过：
                # 它们不可能跳出包去 import 业务模块。
                continue
            if node.module:
                out.append((node.module, node.lineno))
    return out


def _root(name):
    return name.split(".")[0]


class TestUILayer(unittest.TestCase):
    def test_ui不导入IO与业务(self):
        problems = []
        for path in _iter_py(UI_DIR):
            for name, line in _imports(path):
                if _root(name) in FORBIDDEN_IO or name in FORBIDDEN_BIZ or _root(name) in FORBIDDEN_BIZ:
                    problems.append("%s:%d import %s" % (
                        os.path.relpath(path, LAUNCHER), line, name))
        self.assertFalse(problems, "ui/ 出现越界依赖：\n" + "\n".join(problems))

    def test_ui_kit只做兼容转发(self):
        """令牌必须只有 ui.theme 一个源，ui_kit 不许再定义一份。"""
        path = os.path.join(LAUNCHER, "ui_kit.py")
        with open(path, encoding="utf-8-sig") as fh:
            src = fh.read()
        self.assertIn("from ui.theme import", src)
        for token in ("BG", "CARD", "CARD2", "BORDER", "HOVER", "TXT", "TXT2",
                      "BLUE", "PURP", "TEAL", "GREEN", "AMBER", "RED",
                      "DARKTX", "MUTED", "SCALE", "UIFONT", "MONOFONT"):
            self.assertNotRegex(
                src, r"(?m)^%s\s*=" % token,
                "ui_kit.py 不应再定义令牌 %s，应只从 ui.theme re-export" % token)

    def test_ui_kit重新导出与theme一致(self):
        import ui_kit
        from ui import theme
        self.assertIs(ui_kit.S, theme.S)
        self.assertIs(ui_kit.f, theme.f)
        self.assertIs(ui_kit.mono, theme.mono)
        self.assertEqual(ui_kit.BG, theme.THEME.bg)
        self.assertEqual(ui_kit.CARD, theme.THEME.card)
        self.assertEqual(ui_kit.TXT2, theme.THEME.text2)

    def test_ui_kit是纯转发门面(self):
        """控件已按职责拆到 ui/ 下：ui_kit 只许有 import，不许再有类/函数定义。"""
        path = os.path.join(LAUNCHER, "ui_kit.py")
        with open(path, encoding="utf-8-sig") as fh:
            tree = ast.parse(fh.read(), filename=path)
        defs = [n.name for n in tree.body
                if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))]
        self.assertFalse(defs, "ui_kit.py 不应再定义 %s，请放到 ui/ 对应模块再 re-export"
                         % ", ".join(defs))

    def test_ui_kit兼容导出齐全(self):
        """旧 import 面必须保持可用（主程序与部署卡仍从 ui_kit 取）。"""
        import ui_kit
        for name in ("S", "f", "BG", "CARD", "CARD2", "BORDER", "TXT", "TXT2",
                     "BLUE", "PURP", "TEAL", "GREEN", "AMBER", "DARKTX", "MUTED",
                     "Panel", "RoundedFrame", "RButton",
                     "ProgressBar", "ScrollFrame", "LogView",
                     "SettingsList", "ask_text",
                     "enable_dpi_awareness", "init_scaling"):
            self.assertTrue(hasattr(ui_kit, name), "ui_kit 缺少兼容导出：%s" % name)


@unittest.skipUnless(os.path.isdir(DOMAIN_DIR), "领域/ 尚未创建")
class TestDomainLayer(unittest.TestCase):
    def test_领域只放纯规则不依赖IO与运行时(self):
        """领域层只允许纯数据 / 纯函数：不许探测、不许碰 tkinter / 业务 / 运行时。"""
        banned = {"tkinter", "ui", "ui_kit", "controllers", "services",
                  "运行时", "部署下载", "部署资源", "部署清单", "部署卡",
                  "视频方案启动器", "subprocess", "urllib", "http", "socket"}
        problems = []
        for path in _iter_py(DOMAIN_DIR):
            for name, line in _imports(path):
                if _root(name) in banned:
                    problems.append("%s:%d import %s" % (
                        os.path.relpath(path, LAUNCHER), line, name))
        self.assertFalse(problems, "领域/ 出现越界依赖：\n" + "\n".join(problems))


class TestRuntimeLayer(unittest.TestCase):
    def test_运行时不反向依赖UI(self):
        root = os.path.join(LAUNCHER, "运行时")
        banned = {"tkinter", "ui_kit", "ui", "视频方案启动器", "部署卡"}
        problems = []
        for path in _iter_py(root):
            problems += ["%s:%d import %s" % (os.path.relpath(path, LAUNCHER), line, name)
                         for name, line in _imports(path) if _root(name) in banned]
        self.assertFalse(problems, "运行时/ 出现反向依赖：\n" + "\n".join(problems))


@unittest.skipUnless(os.path.exists(STATE_FILE), "state.py 尚未创建")
class TestStateLayer(unittest.TestCase):
    def test_state不依赖UI与业务(self):
        banned = {"tkinter", "ui", "ui_kit", "controllers", "services",
                  "运行时", "视频方案启动器", "subprocess", "urllib", "http", "socket"}
        problems = ["state.py:%d import %s" % (line, name)
                    for name, line in _imports(STATE_FILE) if _root(name) in banned]
        self.assertFalse(problems, "state.py 必须保持纯数据：\n" + "\n".join(problems))


@unittest.skipUnless(os.path.isdir(CONTROLLERS_DIR), "controllers/ 尚未创建")
class TestControllerLayer(unittest.TestCase):
    def test_controllers不导入tkinter与ui(self):
        banned = {"tkinter", "ui", "ui_kit", "视频方案启动器"}
        problems = []
        for path in _iter_py(CONTROLLERS_DIR):
            for name, line in _imports(path):
                if _root(name) in banned:
                    problems.append("%s:%d import %s" % (
                        os.path.relpath(path, LAUNCHER), line, name))
        self.assertFalse(problems, "controllers/ 不得依赖视图层：\n" + "\n".join(problems))


class TestUpdateCoreBoundary(unittest.TestCase):
    def test_在线更新不依赖界面与业务(self):
        path = os.path.join(LAUNCHER, "在线更新.py")
        banned = {"tkinter", "ui", "ui_kit", "controllers", "视频方案启动器",
                  "部署卡", "部署下载", "部署资源", "运行时"}
        bad = ["import %s" % name for name, _line in _imports(path)
               if _root(name) in banned]
        self.assertFalse(bad, "在线更新.py 必须保持纯逻辑：" + ", ".join(bad))


class TestDeployCardBoundary(unittest.TestCase):
    def test_部署卡不直接依赖部署下载且无全局CONFIG(self):
        path = os.path.join(LAUNCHER, "部署卡.py")
        imports = [name for name, _line in _imports(path)]
        self.assertNotIn("部署下载", [_root(n) for n in imports],
                         "部署卡不得绕过 DeployController 直接调部署下载")
        with open(path, encoding="utf-8-sig") as fh:
            tree = ast.parse(fh.read(), filename=path)
        assigns = [t.id for node in tree.body if isinstance(node, ast.Assign)
                   for t in node.targets if isinstance(t, ast.Name)]
        self.assertNotIn("CONFIG", assigns, "部署卡不得再靠模块级 CONFIG 注入配置")


if __name__ == "__main__":
    unittest.main()
