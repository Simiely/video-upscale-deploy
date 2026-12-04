# -*- coding: utf-8 -*-
"""LogView —— 带批量排空、裁剪、着色与落盘旁路的日志文本框。

它只是 tk.Text 的子类：布局参数与原来的日志区完全一致，外部仍可当 Text 用
（`logtxt.get(...)` 之类不受影响）。日志后处理集中在这里：
  strip_ansi → sink.write（落盘）→ 入批 → on_line（进度解析）→ insert。
"""
import queue
import tkinter as tk

from ui.theme import (
    S, mono, CARD, CARD2, TXT, TXT2, GREEN, TEAL, AMBER, RED, MUTED,
)


class LogView(tk.Text):
    """日志区：默认保留 2000 行，每次最多排空 200 行。"""

    MAX_LINES = 2000
    BATCH = 200

    def __init__(self, parent, *, logq=None, sink=None, strip=None, tag_for=None,
                 on_line=None, max_lines=MAX_LINES, batch=BATCH):
        super().__init__(
            parent, bg=CARD, fg=TXT2, bd=0, highlightthickness=0, height=4,
            wrap="word", font=mono(9), state="disabled", padx=0, pady=S(8),
            selectbackground=CARD2, insertwidth=0, spacing1=1, spacing3=2,
        )
        self.logq = logq if logq is not None else queue.Queue()
        self.sink = sink
        self.strip = strip
        self.tag_for = tag_for
        self.on_line = on_line
        self.max_lines = max(1, int(max_lines))
        self.batch = max(1, int(batch))
        self._lines = 0
        for name, color in (("ok", GREEN), ("lw", TEAL), ("warn", AMBER),
                            ("err", RED), ("hi", TXT), ("dim", MUTED)):
            self.tag_configure(name, foreground=color)

    @property
    def line_count(self):
        return self._lines

    def write(self, msg, tag=None):
        """后台线程安全：只入队，不碰控件。"""
        self.logq.put((msg.rstrip("\n"), tag))

    def clear(self):
        self.configure(state="normal")
        self.delete("1.0", "end")
        self.configure(state="disabled")
        self._lines = 0

    def drain(self):
        """主线程排空一批；返回是否有新行。"""
        batch = []
        for _ in range(self.batch):
            try:
                line, tag = self.logq.get_nowait()
            except queue.Empty:
                break
            line = line.rstrip("\n")        # 兜底：调用方直接入队时也不让换行进落盘/进度解析
            if self.strip:
                line = self.strip(line)
            if self.sink:
                self.sink.write(line)       # 落盘旁路：与界面同一行，文件与界面逐行一致
            tag = tag or (self.tag_for(line) if self.tag_for else None) or ()
            batch.append((line, tag))
            if self.on_line:
                self.on_line(line)
        if not batch:
            return False

        self.configure(state="normal")
        for line, tag in batch:
            self.insert("end", line + "\n", tag)
        self._lines += len(batch)
        excess = self._lines - self.max_lines
        if excess > 0:
            self.delete("1.0", "%d.0" % (excess + 1))
            self._lines -= excess
        self.configure(state="disabled")
        return True

    def see_end(self):
        self.see("end")
