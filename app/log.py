import os
import re
import tkinter as tk
from tkinter import messagebox, ttk

from .config_api import is_remote_mode
from .theme import (
    COLORS,
    FONT_BODY,
    FONT_FAMILY,
    FONT_MONO_MD,
    FONT_MONO_SM,
    FONT_SMALL,
    FONT_TINY,
)
from .util import LOG_FILE, LOG_FILE_TOML, ensure_log_dir
from .widgets import Button, Card, Pill, Segmented, ToggleSwitch

_LINE_RE = re.compile(r'^(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}(?:\.\d+)?)\s+\[([A-Za-z]+)\]\s*(.*)$')
_PATH_RE = re.compile(r'^(\[[^\]]+\])\s*(.*)$')

_FILTER_LEVELS = {0: None, 1: "I", 2: "W", 3: "E"}
_MAX_READ_BYTES = 300 * 1024


class LogManager:
    """日志管理器"""

    def __init__(self, root, content_frame):
        self.root = root
        self.content_frame = content_frame
        self.log_text = None
        self.auto_refresh_id = None
        self.log_file = LOG_FILE
        self._filter_level = None
        self._auto_scroll = True
        self._last_render_key = None
        self._count_label = None
        self._seg = None
        self._auto_toggle = None
        self._flash_label = None
        self._remote_mode = False
        ensure_log_dir()

    # ------------------------------------------------------------------
    def show_log_page(self):
        """显示日志页面"""
        self.clear_log_page()
        self._remote_mode = is_remote_mode()

        page = tk.Frame(self.content_frame, bg=COLORS["bg"])
        page.pack(fill=tk.BOTH, expand=True, padx=28, pady=(22, 24))

        header = tk.Frame(page, bg=COLORS["bg"])
        header.pack(fill=tk.X)

        title_box = tk.Frame(header, bg=COLORS["bg"])
        title_box.pack(side=tk.LEFT)
        tk.Label(
            title_box,
            text="运行日志",
            font=(FONT_FAMILY, 17, "bold"),
            bg=COLORS["bg"],
            fg=COLORS["text"],
            anchor="w",
        ).pack(anchor=tk.W)
        tk.Label(
            title_box,
            text=(
                "局域网管理模式：运行日志保存在远程设备本地"
                if self._remote_mode
                else f"实时查看 {LOG_FILE_TOML} 的运行输出"
            ),
            font=FONT_SMALL,
            bg=COLORS["bg"],
            fg=COLORS["muted"],
            anchor="w",
        ).pack(anchor=tk.W, pady=(3, 0))

        actions = tk.Frame(header, bg=COLORS["bg"])
        actions.pack(side=tk.RIGHT)
        Button(
            actions,
            text="刷新",
            icon="refresh",
            style="primary",
            size="md",
            surface=COLORS["bg"],
            command=lambda: self._render(force=True),
        ).pack(side=tk.RIGHT, padx=(8, 0))
        if not self._remote_mode:
            Button(
                actions,
                text="清空",
                icon="trash",
                style="secondary",
                size="md",
                surface=COLORS["bg"],
                command=self.clear_log,
            ).pack(side=tk.RIGHT)

        # 工具栏：级别筛选 + 自动滚动 + 行数（远程模式不读取本地日志，隐藏工具栏）
        if not self._remote_mode:
            toolbar = tk.Frame(page, bg=COLORS["bg"])
            toolbar.pack(fill=tk.X, pady=(16, 0))

            self._seg = Segmented(
                toolbar,
                ["全部", "信息", "警告", "错误"],
                index=0,
                surface=COLORS["bg"],
                command=self._on_filter_change,
                height=34,
                min_item=72,
            )
            self._seg.pack(side=tk.LEFT)

            self._count_label = tk.Label(
                toolbar,
                text="共 0 行",
                font=FONT_SMALL,
                bg=COLORS["bg"],
                fg=COLORS["muted"],
            )
            self._count_label.pack(side=tk.RIGHT)

            tk.Label(
                toolbar,
                text="自动滚动",
                font=FONT_SMALL,
                bg=COLORS["bg"],
                fg=COLORS["text_secondary"],
            ).pack(side=tk.RIGHT, padx=(0, 8))

            self._auto_toggle = ToggleSwitch(
                toolbar,
                value=True,
                surface=COLORS["bg"],
                command=self._on_auto_scroll_change,
            )
            self._auto_toggle.pack(side=tk.RIGHT, padx=(0, 18))

        # 控制台卡片
        console = Card(
            page,
            bg=COLORS["console_bg"],
            border=COLORS["console_border"],
            radius=14,
            padding=(10, 8),
        )
        console.pack(fill=tk.BOTH, expand=True, pady=(12, 0))
        body = console.body

        # 终端标题栏
        top_bar = tk.Frame(body, bg=COLORS["console_bg"])
        top_bar.pack(fill=tk.X, padx=(6, 6), pady=(2, 8))

        dots = tk.Canvas(
            top_bar, width=44, height=14, bg=COLORS["console_bg"], highlightthickness=0, bd=0
        )
        dots.pack(side=tk.LEFT)
        for i, color in enumerate(("#F87171", "#FBBF24", "#34D399")):
            x = 6 + i * 13
            dots.create_oval(x - 4, 3, x + 4, 11, fill=color, outline=color)

        tk.Label(
            top_bar,
            text="frpc.log",
            font=FONT_MONO_SM,
            bg=COLORS["console_bg"],
            fg=COLORS["console_text"],
        ).pack(side=tk.LEFT, padx=(8, 0))

        tk.Label(
            top_bar,
            text="远程模式" if self._remote_mode else "自动刷新 · 每 2 秒",
            font=FONT_TINY,
            bg=COLORS["console_bg"],
            fg=COLORS["console_muted"],
        ).pack(side=tk.RIGHT)

        text_wrap = tk.Frame(body, bg=COLORS["console_bg"])
        text_wrap.pack(fill=tk.BOTH, expand=True)

        self.log_text = tk.Text(
            text_wrap,
            wrap=tk.WORD,
            font=FONT_MONO_MD,
            bg=COLORS["console_bg"],
            fg=COLORS["console_text"],
            insertbackground=COLORS["console_text"],
            selectbackground="#1E3A8A",
            selectforeground="#FFFFFF",
            relief=tk.FLAT,
            borderwidth=0,
            highlightthickness=0,
            padx=8,
            pady=6,
            spacing1=2,
            spacing3=2,
            state=tk.DISABLED,
        )
        scrollbar = ttk.Scrollbar(
            text_wrap,
            orient=tk.VERTICAL,
            command=self.log_text.yview,
            style="Dark.Vertical.TScrollbar",
        )
        self.log_text.configure(yscrollcommand=scrollbar.set)
        self.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y, padx=(4, 0))

        # 语法着色
        self.log_text.tag_configure("ts", foreground="#64748B")
        self.log_text.tag_configure("path", foreground="#7C8AA5")
        self.log_text.tag_configure("msg", foreground="#CBD5E1")
        self.log_text.tag_configure("I", foreground="#60A5FA")
        self.log_text.tag_configure("W", foreground="#FBBF24")
        self.log_text.tag_configure("E", foreground="#F87171")
        self.log_text.tag_configure("D", foreground="#A78BFA")
        self.log_text.tag_configure("T", foreground="#94A3B8")
        self.log_text.tag_configure("empty", foreground="#64748B")

        self._last_render_key = None
        self._render(force=True)
        self.log_text.after(80, self._scroll_to_end_if_needed)
        self.start_auto_refresh()

    # ------------------------------------------------------------------
    def clear_log_page(self):
        """清空日志页面"""
        self.stop_auto_refresh()
        for widget in self.content_frame.winfo_children():
            widget.destroy()
        self.log_text = None
        self._count_label = None
        self._seg = None
        self._auto_toggle = None
        self._last_render_key = None

    def _on_filter_change(self, index):
        self._filter_level = _FILTER_LEVELS.get(index)
        self._render(force=True)

    def _on_auto_scroll_change(self, value):
        self._auto_scroll = bool(value)
        if self._auto_scroll and self.log_text is not None:
            self.log_text.see(tk.END)

    def _scroll_to_end_if_needed(self):
        if self._auto_scroll and self.log_text is not None:
            try:
                self.log_text.see(tk.END)
            except tk.TclError:
                pass

    def _read_log_content(self):
        if not os.path.exists(self.log_file):
            return None
        with open(self.log_file, 'r', encoding='utf-8', errors='ignore') as f:
            try:
                size = os.path.getsize(self.log_file)
                if size > _MAX_READ_BYTES:
                    f.seek(size - _MAX_READ_BYTES)
                    data = f.read()
                    # 丢弃不完整的第一行
                    first_nl = data.find('\n')
                    if first_nl != -1:
                        data = data[first_nl + 1:]
                    return data
            except OSError:
                pass
            return f.read()

    def _render(self, force=False):
        """渲染日志内容（仅在内容/筛选变化时重绘）"""
        if self.log_text is None:
            return

        if self._remote_mode:
            notice = (
                "当前为「局域网管理」模式\n"
                "运行日志保存在远程设备的本地磁盘（frpc.log），无法通过管理接口读取。\n"
                "请在远程设备上查看日志，或在「设置 → 连接方式」中切换为「本机运行」。"
            )
            key = ("remote", notice)
            if not force and key == self._last_render_key:
                return
            self._last_render_key = key
            self._write_lines([], notice)
            return

        try:
            content = self._read_log_content()
        except Exception as e:
            content = None
            read_error = str(e)
        else:
            read_error = None

        if content is None:
            missing_text = f"日志文件不存在：{LOG_FILE_TOML}\n请确保 FRPC 服务已启动并配置了日志输出。"
            if read_error:
                missing_text = f"读取日志文件失败：{read_error}"
            key = ("missing", missing_text, self._filter_level)
            if not force and key == self._last_render_key:
                return
            self._last_render_key = key
            self._write_lines([], missing_text)
            return

        key = (self._filter_level, content)
        if not force and key == self._last_render_key:
            return
        self._last_render_key = key

        raw_lines = content.splitlines()
        parsed = []
        for raw in raw_lines:
            match = _LINE_RE.match(raw)
            if match:
                ts, level, rest = match.group(1), match.group(2).upper()[:1], match.group(3)
                if self._filter_level and level != self._filter_level:
                    continue
                parsed.append((ts, level, rest))
            elif not self._filter_level:
                parsed.append((None, None, raw))

        self._write_lines(parsed)

    def _write_lines(self, parsed, placeholder=None):
        try:
            prev_view = None
            if not self._auto_scroll:
                try:
                    prev_view = self.log_text.yview()[0]
                except tk.TclError:
                    prev_view = None
            self.log_text.config(state=tk.NORMAL)
            self.log_text.delete("1.0", tk.END)

            if placeholder is not None:
                self.log_text.insert(tk.END, placeholder + "\n", ("empty",))
                shown = 0
            elif not parsed:
                self.log_text.insert(tk.END, "暂无匹配的日志内容\n", ("empty",))
                shown = 0
            else:
                for ts, level, rest in parsed:
                    if ts is not None:
                        self.log_text.insert(tk.END, ts + " ", ("ts",))
                        self.log_text.insert(tk.END, f"[{level}] ", (level,))
                        path_match = _PATH_RE.match(rest)
                        if path_match:
                            self.log_text.insert(tk.END, path_match.group(1) + " ", ("path",))
                            self.log_text.insert(tk.END, path_match.group(2) + "\n", ("msg",))
                        else:
                            self.log_text.insert(tk.END, rest + "\n", ("msg",))
                    else:
                        self.log_text.insert(tk.END, rest + "\n", ("msg",))
                shown = len(parsed)
            self.log_text.config(state=tk.DISABLED)
            self._update_count(shown, placeholder is not None)
            if self._auto_scroll:
                self.log_text.see(tk.END)
                self.log_text.after_idle(self._scroll_to_end_if_needed)
            elif prev_view is not None:
                self.log_text.yview_moveto(prev_view)
        except tk.TclError:
            pass

    def _update_count(self, shown, missing=False):
        if self._count_label is None:
            return
        try:
            self._count_label.config(text="—" if missing else f"共 {shown} 行")
        except tk.TclError:
            pass

    def clear_log(self):
        """清空日志文件"""
        if self._remote_mode:
            messagebox.showwarning("提示", "局域网管理模式下无法清空远程设备上的日志文件")
            return
        if not messagebox.askyesno("确认", "确定要清空日志文件吗？此操作不可恢复。"):
            return
        try:
            ensure_log_dir()
            if os.path.exists(self.log_file):
                with open(self.log_file, 'w', encoding='utf-8') as f:
                    f.write('')
            self._render(force=True)
            messagebox.showinfo("成功", "日志文件已清空")
        except Exception as e:
            messagebox.showerror("错误", f"清空日志文件失败：{str(e)}")

    # ------------------------------------------------------------------
    def start_auto_refresh(self):
        """启动自动刷新"""
        if self.log_text is None:
            return
        self._tick()

    def _tick(self):
        if self.log_text is None or self._remote_mode:
            return
        self._render(force=False)
        try:
            self.auto_refresh_id = self.root.after(2000, self._tick)
        except tk.TclError:
            self.auto_refresh_id = None

    def stop_auto_refresh(self):
        """停止自动刷新"""
        if self.auto_refresh_id:
            try:
                self.root.after_cancel(self.auto_refresh_id)
            except Exception:
                pass
            self.auto_refresh_id = None
