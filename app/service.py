import os
import subprocess
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
import webbrowser
from tkinter import messagebox

from .setting import (
    check_frpc_config,
    load_frpc_toml,
    get_frpc_exe_path,
    show_settings_window,
)
from .proxy import ProxyManager
from .log import LogManager
from .theme import (
    COLORS,
    FONT_BODY,
    FONT_BODY_BOLD,
    FONT_DISPLAY,
    FONT_FAMILY,
    FONT_SECTION,
    FONT_SMALL,
    FONT_SMALL_BOLD,
    FONT_TINY,
    FONT_TINY_BOLD,
    FONT_TITLE,
    TONES,
    apply_theme,
)
from .widgets import (
    Button,
    Card,
    IndeterminateBar,
    NavItem,
    Pill,
    ProgressBar,
    icon_label,
    icon_photo,
    reset_caches,
    rounded_photo,
    logo_photo,
    show_toast,
)
from .util import (
    FRPC_TOML_DISPLAY,
    FRPC_TOML_FILE,
    apply_window_icon,
    center_window,
    ensure_log_dir,
)
from .config_api import (
    check_frpc_service_status,
    get_remote_settings,
    get_remote_target_display,
    is_remote_mode,
    test_remote_connection,
)
from .version import (
    APP_NAME,
    get_release_time_display,
    get_version_detail_display,
    get_version_display,
)
from .updater import (
    RELEASES_PAGE,
    apply_update_and_restart,
    can_self_update,
    download_update,
    fetch_latest_release,
    get_current_version,
    get_update_file_path,
    is_newer_version,
    is_update_ready,
)

# 定期检测 frpc 进程 / 服务是否仍存活
PROCESS_MONITOR_INTERVAL_MS = 30_000
# 启动 / 停止操作超时（超时后提示失败并恢复 UI）
SERVICE_OP_TIMEOUT_MS = 10_000
SERVICE_OP_TIMEOUT_SEC = SERVICE_OP_TIMEOUT_MS / 1000

SIDEBAR_WIDTH = 236


class MainWindow:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("1060x700")
        self.root.minsize(1060, 690)
        apply_theme(self.root)
        self.root.configure(bg=COLORS["bg"])

        main_container = tk.Frame(root, bg=COLORS["bg"])
        main_container.pack(fill=tk.BOTH, expand=True)

        self.menu_frame = tk.Frame(main_container, width=SIDEBAR_WIDTH, bg=COLORS["sidebar"])
        self.menu_frame.pack(side=tk.LEFT, fill=tk.Y)
        self.menu_frame.pack_propagate(False)

        self.content_frame = tk.Frame(main_container, bg=COLORS["bg"])
        self.content_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # 初始化内容区域和进程对象（需要在 init_menu 之前初始化）
        self.current_page = None
        self.frpc_process = None  # FRPC 进程对象
        self._process_monitor_after_id = None
        self._last_known_running = None  # 进程监听缓存的运行状态
        self._service_op_after_id = None
        self._service_op_id = 0
        self._service_op_kind = None

        # 局域网远程管理状态
        self._remote_connected = False
        self._remote_connect_error = None
        self._remote_manual_disconnect = False
        self._remote_check_seq = 0
        self._overview_gen = 0

        # 页面控件引用
        self.status_label = None
        self.status_hint = None
        self.status_icon = None
        self.hero_pill = None
        self.progress_frame = None
        self.progress_bar = None
        self.progress_label = None
        self.start_button = None
        self.stop_button = None
        self._hero_buttons = None
        self._hero_imgs = []
        self._ov_labels = {}
        self._side_dot = None
        self._side_status_text = None
        self._side_server_text = None
        self._settings_nav_index = None

        # 版本更新状态
        self._update_state = "idle"  # idle/checking/up_to_date/available/downloading/downloaded/error
        self._update_message = "尚未检查更新"
        self._update_info = None
        self._update_percent = 0
        self._update_failed_stage = None  # check/download
        self._update_downloaded_path = None
        self._update_status_label = None
        self._update_button = None
        self._update_progress = None
        self._update_applying = False

        # 初始化菜单
        self.init_menu()

        # 初始化代理管理器
        self.proxy_manager = ProxyManager(
            self.root,
            self.content_frame,
            self.refresh_proxy_callback,
            toast_callback=self.toast,
        )

        # 初始化日志管理器
        self.log_manager = LogManager(self.root, self.content_frame)

        self.show_status_page()

        # 延迟检测已运行的进程（等待 UI 创建完成，在后台线程中执行避免阻塞）
        self.root.after(100, lambda: self.detect_existing_frpc_process_async())
        # 每 30 秒监听一次 frpc 进程，存在/退出时刷新 UI
        self.start_process_monitor()
        # 启动后延迟检查 GitHub 新版本，有新版本自动下载
        self.root.after(1200, self._auto_check_update)

        # 绑定窗口关闭事件，确保进程被清理
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

    # ------------------------------------------------------------------
    # 通用
    # ------------------------------------------------------------------
    def toast(self, message, kind="success"):
        """在窗口右下角显示轻量提示"""
        return show_toast(self.root, message, kind=kind)

    def refresh_proxy_callback(self):
        """代理刷新回调"""
        if hasattr(self, "proxy_manager"):
            self.proxy_manager.refresh_proxy_list()
        if self.current_page == "status":
            self._refresh_overview()

    def _build_page(self, title, subtitle):
        """构建页面骨架：标题区 + 返回页面内容容器"""
        page = tk.Frame(self.content_frame, bg=COLORS["bg"])
        page.pack(fill=tk.BOTH, expand=True, padx=28, pady=(22, 24))

        header = tk.Frame(page, bg=COLORS["bg"])
        header.pack(fill=tk.X)

        title_box = tk.Frame(header, bg=COLORS["bg"])
        title_box.pack(side=tk.LEFT)
        tk.Label(
            title_box,
            text=title,
            font=FONT_TITLE,
            bg=COLORS["bg"],
            fg=COLORS["text"],
            anchor="w",
        ).pack(anchor=tk.W)
        tk.Label(
            title_box,
            text=subtitle,
            font=FONT_SMALL,
            bg=COLORS["bg"],
            fg=COLORS["muted"],
            anchor="w",
        ).pack(anchor=tk.W, pady=(3, 0))

        actions = tk.Frame(header, bg=COLORS["bg"])
        actions.pack(side=tk.RIGHT, anchor=tk.E)
        return page, actions

    # ------------------------------------------------------------------
    # 侧边栏
    # ------------------------------------------------------------------
    def init_menu(self):
        """初始化左侧菜单"""
        brand = tk.Frame(self.menu_frame, bg=COLORS["sidebar"])
        brand.pack(fill=tk.X, padx=20, pady=(24, 18))

        logo = tk.Label(brand, image=logo_photo(42), bg=COLORS["sidebar"], bd=0)
        logo.image = logo_photo(42)
        logo.pack(side=tk.LEFT)

        brand_text = tk.Frame(brand, bg=COLORS["sidebar"])
        brand_text.pack(side=tk.LEFT, padx=(11, 0))
        tk.Label(
            brand_text,
            text="FRPC Desktop",
            font=(FONT_FAMILY, 13, "bold"),
            bg=COLORS["sidebar"],
            fg="#FFFFFF",
            anchor="w",
        ).pack(anchor=tk.W)
        tk.Label(
            brand_text,
            text="内网穿透控制台",
            font=FONT_TINY,
            bg=COLORS["sidebar"],
            fg=COLORS["sidebar_muted"],
            anchor="w",
        ).pack(anchor=tk.W, pady=(2, 0))

        tk.Frame(self.menu_frame, bg=COLORS["sidebar_border"], height=1).pack(
            fill=tk.X, padx=18, pady=(0, 16)
        )

        tk.Label(
            self.menu_frame,
            text="工作台",
            font=(FONT_FAMILY, 8, "bold"),
            bg=COLORS["sidebar"],
            fg=COLORS["sidebar_muted"],
            anchor="w",
        ).pack(fill=tk.X, padx=24, pady=(0, 8))

        menu_items = [
            ("服务总览", "activity", self.show_status_page),
            ("代理管理", "layers", self.show_proxy_page),
            ("运行日志", "terminal", self.show_log_page),
            ("设置", "sliders", self.show_settings_page),
        ]

        self.menu_buttons = []
        for text, icon, command in menu_items:
            btn = NavItem(self.menu_frame, text, icon, command)
            btn.pack(fill=tk.X, padx=10, pady=2)
            self.menu_buttons.append(btn)

        # 底部版本信息
        version_label = tk.Label(
            self.menu_frame,
            text=get_version_detail_display(),
            font=FONT_TINY,
            bg=COLORS["sidebar"],
            fg=COLORS["sidebar_muted"],
            justify=tk.CENTER,
        )
        version_label.pack(side=tk.BOTTOM, pady=(0, 16))

        # 底部状态卡片
        status_card = Card(
            self.menu_frame,
            bg="#121E34",
            page_bg=COLORS["sidebar"],
            border=COLORS["sidebar_border"],
            radius=12,
            padding=(14, 12),
            autosize=True,
        )
        status_card.pack(side=tk.BOTTOM, fill=tk.X, padx=14, pady=(0, 12))
        body = status_card.body

        top_row = tk.Frame(body, bg="#121E34")
        top_row.pack(fill=tk.X)
        self._side_dot = tk.Canvas(
            top_row, width=10, height=10, bg="#121E34", highlightthickness=0, bd=0
        )
        self._side_dot.pack(side=tk.LEFT)
        self._draw_dot(self._side_dot, TONES["muted"]["dot"])
        self._side_status_text = tk.Label(
            top_row,
            text="服务未启动",
            font=FONT_SMALL_BOLD,
            bg="#121E34",
            fg="#FFFFFF",
            anchor="w",
        )
        self._side_status_text.pack(side=tk.LEFT, padx=(8, 0))

        self._side_server_text = tk.Label(
            body,
            text="—",
            font=FONT_TINY,
            bg="#121E34",
            fg=COLORS["sidebar_muted"],
            anchor="w",
            justify=tk.LEFT,
        )
        self._side_server_text.pack(fill=tk.X, pady=(7, 0))

        self.update_proxy_menu_state()
        self.update_settings_menu_state()
        self._update_sidebar_server()

    @staticmethod
    def _draw_dot(canvas, color):
        if canvas is None:
            return
        canvas.delete("all")
        canvas.create_oval(1, 1, 9, 9, fill=color, outline=color)

    def _update_sidebar_status(self, title, tone):
        if self._side_status_text is not None:
            try:
                self._side_status_text.config(text=title)
            except tk.TclError:
                pass
        self._draw_dot(self._side_dot, TONES.get(tone, TONES["muted"])["dot"])

    def _update_sidebar_server(self):
        if self._side_server_text is None:
            return
        if is_remote_mode():
            text = f"远程 · {get_remote_target_display()}"
        else:
            config = load_frpc_toml() or {}
            addr = config.get("server_addr") or "未配置服务器"
            port = config.get("server_port") or ""
            text = f"{addr}:{port}" if port else str(addr)
        try:
            self._side_server_text.config(text=text)
        except tk.TclError:
            pass

    # ------------------------------------------------------------------
    # 页面切换
    # ------------------------------------------------------------------
    def clear_content(self):
        """清空右侧内容区域"""
        # 停止日志自动刷新
        if hasattr(self, "log_manager"):
            self.log_manager.stop_auto_refresh()
        # 停止代理页轮询
        if hasattr(self, "proxy_manager"):
            self.proxy_manager.on_page_hidden()

        for widget in self.content_frame.winfo_children():
            widget.destroy()

        self.status_label = None
        self.status_hint = None
        self.status_icon = None
        self.hero_pill = None
        self.progress_frame = None
        self.progress_bar = None
        self.progress_label = None
        self.start_button = None
        self.stop_button = None
        self._hero_buttons = None
        self._hero_imgs = []
        self._ov_labels = {}
        self.settings_quick_button = None
        self._update_status_label = None
        self._update_button = None
        self._update_progress = None

    def show_status_page(self):
        """显示服务总览页面"""
        self.clear_content()
        self.current_page = "status"
        self.update_menu_highlight(0)

        if is_remote_mode():
            page, actions = self._build_page(
                "服务总览", "远程管理内网设备上的 FRPC 服务（通过 webServer 管理接口）"
            )
        else:
            page, actions = self._build_page(
                "服务总览", "管理 FRPC 服务运行状态与基础连接信息"
            )
        version_pill = Pill(
            actions,
            text=get_version_display(),
            fg=COLORS["primary"],
            bg=COLORS["primary_soft"],
            surface=COLORS["bg"],
            font=FONT_SMALL_BOLD,
        )
        version_pill.pack(side=tk.RIGHT)

        body = tk.Frame(page, bg=COLORS["bg"])
        body.pack(fill=tk.BOTH, expand=True, pady=(18, 0))
        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=0, minsize=272)
        body.grid_rowconfigure(0, weight=1)

        left = tk.Frame(body, bg=COLORS["bg"])
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(0, weight=1)

        right = tk.Frame(body, bg=COLORS["bg"])
        right.grid(row=0, column=1, sticky="nsew")

        self._build_hero_card(left)
        self._build_overview_card(left)
        self._build_version_card(right)
        self._build_tips_card(right)
        self._build_actions_card(right)

        # 根据实际服务状态更新 UI
        self.update_status_ui()
        self._refresh_overview()
        self._update_sidebar_server()

    def _build_hero_card(self, parent):
        hero = Card(parent, padding=(24, 18))
        hero.grid(row=0, column=0, sticky="nsew")
        body = hero.body

        top = tk.Frame(body, bg=COLORS["surface"])
        top.pack(fill=tk.X)
        tk.Label(
            top,
            text="运行状态",
            font=FONT_SECTION,
            bg=COLORS["surface"],
            fg=COLORS["text_secondary"],
        ).pack(side=tk.LEFT)
        self.hero_pill = Pill(
            top,
            text="未启动",
            fg=TONES["muted"]["fg"],
            bg=TONES["muted"]["soft"],
            dot=TONES["muted"]["dot"],
            surface=COLORS["surface"],
        )
        self.hero_pill.pack(side=tk.RIGHT)

        # 中央状态区
        center = tk.Frame(body, bg=COLORS["surface"])
        center.pack(expand=True)

        self.status_icon = tk.Canvas(
            center, width=94, height=94, bg=COLORS["surface"], highlightthickness=0, bd=0
        )
        self.status_icon.pack()
        self._draw_hero_icon("muted")

        self.status_label = tk.Label(
            center,
            text="服务未启动",
            font=FONT_DISPLAY,
            bg=COLORS["surface"],
            fg=COLORS["text"],
        )
        self.status_label.pack(pady=(14, 0))

        self.status_hint = tk.Label(
            center,
            text="配置完成后即可启动服务，开始内网穿透。",
            font=FONT_SMALL,
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            wraplength=380,
            justify=tk.CENTER,
        )
        self.status_hint.pack(pady=(6, 0))

        # 加载状态（默认隐藏）
        self.progress_frame = tk.Frame(center, bg=COLORS["surface"])
        self.progress_label = tk.Label(
            self.progress_frame,
            text="处理中...",
            font=FONT_SMALL,
            bg=COLORS["surface"],
            fg=COLORS["muted"],
        )
        self.progress_label.pack()
        self.progress_bar = IndeterminateBar(
            self.progress_frame, surface=COLORS["surface"], width=220, height=6
        )
        self.progress_bar.pack(pady=(8, 0))

        # 操作按钮
        self._hero_buttons = tk.Frame(body, bg=COLORS["surface"])
        self._hero_buttons.pack(anchor=tk.CENTER, pady=(18, 6))
        self.start_button = Button(
            self._hero_buttons,
            text="启动服务",
            icon="play",
            style="primary",
            size="lg",
            width=152,
            surface=COLORS["surface"],
            command=self.start_frpc,
        )
        self.stop_button = Button(
            self._hero_buttons,
            text="停止服务",
            icon="stop",
            style="danger-soft",
            size="lg",
            width=152,
            surface=COLORS["surface"],
            command=self.stop_frpc,
        )
        # 启动 / 停止按钮默认只显示一个
        self._show_action_button("start")

    def _show_action_button(self, mode):
        """启动 / 停止按钮二选一显示，并同步可用状态。

        mode: "start" 显示启动按钮；"start_disabled" 显示禁用的启动按钮；
              "stop" 显示停止按钮；"stop_disabled" 显示禁用的停止按钮。
        """
        start = self.start_button
        stop = self.stop_button
        if start is None or stop is None:
            return
        # 文案随运行模式切换：本机为启动/停止服务，远程为连接/断开远程实例
        if is_remote_mode():
            start_text, start_icon = "连接远程", "globe"
            stop_text, stop_icon = "断开连接", "x"
        else:
            start_text, start_icon = "启动服务", "play"
            stop_text, stop_icon = "停止服务", "stop"
        try:
            start.config(text=start_text, icon=start_icon)
            stop.config(text=stop_text, icon=stop_icon)
            if mode in ("start", "start_disabled"):
                stop.pack_forget()
                start.config(state=tk.NORMAL if mode == "start" else tk.DISABLED)
                if not start.winfo_ismapped():
                    start.pack(side=tk.LEFT)
            else:
                start.pack_forget()
                stop.config(state=tk.NORMAL if mode == "stop" else tk.DISABLED)
                if not stop.winfo_ismapped():
                    stop.pack(side=tk.LEFT)
        except tk.TclError:
            pass

    def _draw_hero_icon(self, tone):
        if self.status_icon is None:
            return
        t = TONES.get(tone, TONES["muted"])
        try:
            if not self.status_icon.winfo_exists():
                return
        except tk.TclError:
            return
        self.status_icon.delete("all")
        self._hero_imgs = []
        circle = rounded_photo(94, 94, 47, fill=t["soft"])
        icon = icon_photo("power", 36, t["strong"], stroke=2.1)
        self.status_icon.create_image(0, 0, anchor="nw", image=circle)
        self.status_icon.create_image(47, 47, anchor="center", image=icon)
        self._hero_imgs.extend([circle, icon])

    def _build_overview_card(self, parent):
        card = Card(parent, autosize=True, padding=(18, 14))
        card.grid(row=1, column=0, sticky="ew", pady=(16, 0))
        body = card.body

        head = tk.Frame(body, bg=COLORS["surface"])
        head.pack(fill=tk.X, pady=(0, 10))
        tk.Label(
            head,
            text="连接概览",
            font=FONT_SECTION,
            bg=COLORS["surface"],
            fg=COLORS["text_secondary"],
        ).pack(side=tk.LEFT)
        tk.Label(
            head,
            text=FRPC_TOML_DISPLAY,
            font=FONT_TINY,
            bg=COLORS["surface"],
            fg=COLORS["muted"],
        ).pack(side=tk.RIGHT)

        grid = tk.Frame(body, bg=COLORS["surface"])
        grid.pack(fill=tk.X)
        grid.grid_columnconfigure(0, weight=1, uniform="ov")
        grid.grid_columnconfigure(1, weight=1, uniform="ov")

        specs = [
            ("server", "server", "服务器地址"),
            ("web", "shield", "管理面板"),
            ("proxies", "layers", "代理规则"),
            ("log", "terminal", "日志级别"),
        ]
        for idx, (key, icon, label) in enumerate(specs):
            tile = Card(
                grid,
                bg=COLORS["surface_alt"],
                page_bg=COLORS["surface"],
                border=None,
                radius=10,
                padding=(12, 10),
                autosize=True,
            )
            row = idx // 2
            col = idx % 2
            tile.grid(
                row=row,
                column=col,
                sticky="ew",
                padx=(0 if col == 0 else 5, 5 if col == 0 else 0),
                pady=(0 if row == 0 else 5, 5 if row == 0 else 0),
            )
            tbody = tile.body
            top = tk.Frame(tbody, bg=COLORS["surface_alt"])
            top.pack(fill=tk.X)
            icon_label(top, icon, 14, COLORS["primary"], bg=COLORS["surface_alt"]).pack(side=tk.LEFT)
            tk.Label(
                top,
                text=label,
                font=FONT_TINY,
                bg=COLORS["surface_alt"],
                fg=COLORS["muted"],
            ).pack(side=tk.LEFT, padx=(6, 0))
            value_label = tk.Label(
                tbody,
                text="—",
                font=FONT_BODY_BOLD,
                bg=COLORS["surface_alt"],
                fg=COLORS["text"],
                anchor="w",
            )
            value_label.pack(fill=tk.X, pady=(5, 0))
            value_label.bind(
                "<Configure>",
                lambda event, lbl=value_label: self._fit_ellipsis(lbl, event.width),
            )
            self._ov_labels[key] = value_label

    def _build_version_card(self, parent):
        card = Card(parent, autosize=True, padding=(18, 14))
        card.pack(fill=tk.X)
        body = card.body

        head = tk.Frame(body, bg=COLORS["surface"])
        head.pack(fill=tk.X)
        logo = tk.Label(head, image=logo_photo(38), bg=COLORS["surface"], bd=0)
        logo.image = logo_photo(38)
        logo.pack(side=tk.LEFT)
        name_box = tk.Frame(head, bg=COLORS["surface"])
        name_box.pack(side=tk.LEFT, padx=(10, 0))
        tk.Label(
            name_box,
            text="FRPC Desktop",
            font=(FONT_FAMILY, 11, "bold"),
            bg=COLORS["surface"],
            fg=COLORS["text"],
            anchor="w",
        ).pack(anchor=tk.W)
        tk.Label(
            name_box,
            text="内网穿透桌面客户端",
            font=FONT_TINY,
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            anchor="w",
        ).pack(anchor=tk.W, pady=(1, 0))

        tk.Frame(body, bg=COLORS["border"], height=1).pack(fill=tk.X, pady=(10, 8))

        info = tk.Frame(body, bg=COLORS["surface"])
        info.pack(fill=tk.X)
        info.grid_columnconfigure(1, weight=1)

        tk.Label(
            info, text="当前版本", font=FONT_SMALL, bg=COLORS["surface"], fg=COLORS["muted"]
        ).grid(row=0, column=0, sticky="w")
        Pill(
            info,
            text=get_version_display(),
            fg=COLORS["primary"],
            bg=COLORS["primary_soft"],
            surface=COLORS["surface"],
            font=FONT_TINY_BOLD,
            height=22,
            padx=9,
        ).grid(row=0, column=1, sticky="e")

        tk.Label(
            info, text="发布日期", font=FONT_SMALL, bg=COLORS["surface"], fg=COLORS["muted"]
        ).grid(row=1, column=0, sticky="w", pady=(6, 0))
        released_at = get_release_time_display()
        tk.Label(
            info,
            text=released_at if released_at else "开发运行",
            font=FONT_SMALL,
            bg=COLORS["surface"],
            fg=COLORS["text_secondary"],
            anchor="e",
        ).grid(row=1, column=1, sticky="e", pady=(6, 0))

        tk.Frame(body, bg=COLORS["border"], height=1).pack(fill=tk.X, pady=(10, 8))

        self._update_status_label = tk.Label(
            body,
            text="",
            font=FONT_TINY,
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            anchor="w",
            justify=tk.LEFT,
            wraplength=330,
        )
        self._update_status_label.pack(fill=tk.X)

        self._update_progress = ProgressBar(body, surface=COLORS["surface"], height=6)

        self._update_button = Button(
            body,
            text="检查更新",
            icon="refresh",
            style="soft",
            size="md",
            surface=COLORS["surface"],
            command=self._on_update_action,
        )
        self._update_button.pack(fill=tk.X, pady=(8, 0))
        self._render_update_ui()

    # ------------------------------------------------------------------
    # 版本检测与自动更新
    # ------------------------------------------------------------------
    def _auto_check_update(self):
        """启动后静默检查 GitHub 新版本，有更新则自动下载"""
        if self._update_state in ("checking", "downloading", "downloaded"):
            return
        self._check_update(manual=False)

    def _check_update(self, manual=False):
        """后台检查 GitHub Releases 最新版本"""
        if self._update_state in ("checking", "downloading"):
            return
        self._update_state = "checking"
        self._update_failed_stage = None
        self._update_percent = 0
        self._update_message = "正在检查 GitHub 新版本..."
        self._render_update_ui()
        current = get_current_version()

        def worker():
            release, error = fetch_latest_release()
            self._call_in_ui(
                lambda: self._on_update_checked(release, error, current, manual)
            )

        threading.Thread(target=worker, daemon=True).start()

    def _on_update_checked(self, release, error, current, manual=False):
        """检查更新完成后的 UI 回调"""
        if error:
            self._update_state = "error"
            self._update_failed_stage = "check"
            self._update_info = None
            self._update_message = f"检查更新失败：{error}"
            self._render_update_ui()
            if manual:
                self.toast("检查更新失败", "error")
            return

        latest = str((release or {}).get("version") or "")
        if not is_newer_version(latest, current):
            self._update_state = "up_to_date"
            self._update_failed_stage = None
            self._update_info = None
            self._update_message = f"当前已是最新版本（v{current}）"
            self._render_update_ui()
            if manual:
                self.toast("当前已是最新版本", "success")
            return

        self._update_info = release
        self._update_failed_stage = None
        if is_update_ready(release):
            self._on_update_downloaded(get_update_file_path(latest), None)
            return

        self._update_state = "available"
        self._update_message = f"发现新版本 v{latest}，正在自动下载..."
        self._render_update_ui()
        self.toast(f"发现新版本 v{latest}，正在后台下载", "info")
        self._start_update_download()

    def _start_update_download(self):
        """后台下载新版本安装包"""
        release = self._update_info
        if not release or self._update_state == "downloading":
            return
        version = str(release.get("version") or "")
        asset = release.get("asset") or {}
        if not asset.get("url"):
            self._update_state = "error"
            self._update_failed_stage = "download"
            self._update_message = "该版本未提供 Windows 安装包"
            self._render_update_ui()
            return

        self._update_state = "downloading"
        self._update_percent = 0
        self._update_message = f"正在下载 v{version} ... 0%"
        self._render_update_ui()
        last = {"percent": -1, "time": 0.0}

        def on_progress(downloaded, total):
            now = time.time()
            if total > 0:
                percent = min(100, int(downloaded * 100 / total))
                if percent == last["percent"]:
                    return
                if (
                    percent < 100
                    and percent - last["percent"] < 2
                    and now - last["time"] < 0.25
                ):
                    return
                last["percent"] = percent
                last["time"] = now
                mb = downloaded / (1024 * 1024)
                total_mb = total / (1024 * 1024)
                message = (
                    f"正在下载 v{version} ... {percent}%（{mb:.1f}/{total_mb:.1f} MB）"
                )
                self._call_in_ui(
                    lambda p=percent, m=message: self._on_update_progress(p, m)
                )
            else:
                if now - last["time"] < 0.4:
                    return
                last["time"] = now
                mb = downloaded / (1024 * 1024)
                message = f"正在下载 v{version} ... {mb:.1f} MB"
                self._call_in_ui(
                    lambda m=message: self._on_update_progress(None, m)
                )

        def worker():
            path, err = download_update(release, progress_callback=on_progress)
            self._call_in_ui(lambda: self._on_update_downloaded(path, err))

        threading.Thread(target=worker, daemon=True).start()

    def _on_update_progress(self, percent, message):
        """下载进度回调（UI 线程）"""
        if self._update_state != "downloading":
            return
        if percent is not None:
            self._update_percent = percent
        self._update_message = message
        label = self._update_status_label
        if label is not None:
            try:
                label.config(text=message)
            except tk.TclError:
                pass
        bar = self._update_progress
        if bar is not None and percent is not None:
            try:
                bar.set(percent)
            except tk.TclError:
                pass
        button = self._update_button
        if button is not None:
            try:
                button.config(
                    text=f"下载中 {percent}%" if percent is not None else "下载中..."
                )
            except tk.TclError:
                pass

    def _on_update_downloaded(self, path, error):
        """下载完成后的 UI 回调（UI 线程）"""
        if error:
            self._update_state = "error"
            self._update_failed_stage = "download"
            self._update_percent = 0
            self._update_message = f"更新下载失败：{error}"
            self._render_update_ui()
            self.toast("新版本下载失败", "error")
            return

        release = self._update_info or {}
        version = str(release.get("version") or "")
        self._update_downloaded_path = path
        self._update_state = "downloaded"
        self._update_failed_stage = None
        self._update_percent = 100
        if can_self_update():
            self._update_message = f"新版本 v{version} 已下载完成，点击下方按钮立即更新"
        else:
            self._update_message = (
                f"新版本 v{version} 已下载完成\n（开发模式不支持自动替换，请运行打包后的 exe）"
            )
        self._render_update_ui()
        self.toast(f"新版本 v{version} 已准备就绪", "success")

    def _on_update_action(self):
        """点击更新卡片按钮"""
        state = self._update_state
        if state in ("checking", "downloading"):
            return
        if state == "downloaded":
            if can_self_update():
                self._prompt_apply_update()
            else:
                url = (self._update_info or {}).get("html_url") or RELEASES_PAGE
                try:
                    webbrowser.open(url)
                except Exception:
                    pass
            return
        if state == "available":
            self._start_update_download()
            return
        if (
            state == "error"
            and self._update_failed_stage == "download"
            and self._update_info
        ):
            self._start_update_download()
            return
        self._check_update(manual=True)

    def _prompt_apply_update(self):
        """确认并应用已下载的更新包"""
        if self._update_applying:
            return
        path = self._update_downloaded_path
        release = self._update_info or {}
        version = str(release.get("version") or "")
        if not path or not os.path.exists(path):
            self._update_state = "available"
            self._render_update_ui()
            self._start_update_download()
            return

        prompt = f"新版本 v{version} 已下载完成。\n更新将重启应用"
        if self.is_service_running():
            prompt += "并停止当前运行的 FRPC 服务"
        prompt += "，是否立即更新？"
        if not messagebox.askyesno("更新应用", prompt):
            return

        self._update_applying = True
        ok, error = apply_update_and_restart(path)
        if not ok:
            self._update_applying = False
            self._update_message = f"无法自动更新：{error}"
            self._render_update_ui()
            messagebox.showerror("更新失败", error)
            return
        self.toast("正在替换程序并重启...", "info")
        self.root.after(150, self.on_closing)

    def _render_update_ui(self):
        """根据更新状态刷新版本卡片上的文字、进度条与按钮"""
        label = getattr(self, "_update_status_label", None)
        button = getattr(self, "_update_button", None)
        bar = getattr(self, "_update_progress", None)
        if label is None or button is None:
            return

        state = self._update_state
        message = self._update_message or "尚未检查更新"
        tone = {
            "idle": COLORS["muted"],
            "checking": COLORS["primary"],
            "up_to_date": COLORS["success"],
            "available": COLORS["primary"],
            "downloading": COLORS["primary"],
            "downloaded": COLORS["success"],
            "error": COLORS["warning"],
        }.get(state, COLORS["muted"])

        enabled = True
        if state == "checking":
            text, icon = "检查中...", "refresh"
            enabled = False
        elif state == "downloading":
            text, icon = f"下载中 {self._update_percent}%", "download"
            enabled = False
        elif state == "up_to_date":
            text, icon = "重新检查", "refresh"
        elif state == "available":
            text, icon = "开始下载", "download"
        elif state == "downloaded":
            if can_self_update():
                text, icon = "立即更新并重启", "zap"
            else:
                text, icon = "查看发布页", "globe"
        elif state == "error":
            if self._update_failed_stage == "download":
                text, icon = "重试下载", "download"
            else:
                text, icon = "重试检查", "refresh"
        else:
            text, icon = "检查更新", "refresh"

        try:
            label.config(text=message, fg=tone)
            if state == "downloading":
                if bar is not None:
                    if not bar.winfo_manager():
                        bar.pack(fill=tk.X, pady=(8, 0), before=button)
                    bar.set(self._update_percent)
            elif bar is not None and bar.winfo_manager():
                bar.pack_forget()
            button.config(
                text=text,
                icon=icon,
                state=tk.NORMAL if enabled else tk.DISABLED,
            )
        except tk.TclError:
            pass

    def _build_tips_card(self, parent):
        card = Card(parent, autosize=True, padding=(18, 12))
        card.pack(fill=tk.X, pady=(14, 0))
        body = card.body

        tk.Label(
            body,
            text="使用提示",
            font=FONT_SECTION,
            bg=COLORS["surface"],
            fg=COLORS["text_secondary"],
            anchor="w",
        ).pack(fill=tk.X, pady=(0, 6))

        if is_remote_mode():
            tips = [
                ("check", "局域网管理无需在本机运行 frpc.exe"),
                ("check", "代理修改会写入远程配置并热重载"),
                ("check", "连接异常时请检查目标 IP、端口与访问凭证"),
            ]
        else:
            tips = [
                ("check", "启动服务后即可管理代理规则"),
                ("check", "代理修改会热重载，无需重启服务"),
                ("check", "连接异常时可查看运行日志排查"),
            ]
        for icon, text in tips:
            row = tk.Frame(body, bg=COLORS["surface"])
            row.pack(fill=tk.X, pady=2)
            icon_label(row, icon, 14, COLORS["success_bright"], bg=COLORS["surface"]).pack(
                side=tk.LEFT, anchor="n", pady=(2, 0)
            )
            tk.Label(
                row,
                text=text,
                font=FONT_SMALL,
                bg=COLORS["surface"],
                fg=COLORS["text_secondary"],
                justify=tk.LEFT,
                wraplength=212,
                anchor="w",
            ).pack(side=tk.LEFT, padx=(7, 0), fill=tk.X)

    def _build_actions_card(self, parent):
        # 弹性留白：把快捷操作卡片压到右列底部
        tk.Frame(parent, bg=COLORS["bg"]).pack(fill=tk.BOTH, expand=True)
        card = Card(parent, autosize=True, padding=(18, 12))
        card.pack(fill=tk.X, pady=(14, 0))
        body = card.body

        tk.Label(
            body,
            text="快捷操作",
            font=FONT_SECTION,
            bg=COLORS["surface"],
            fg=COLORS["text_secondary"],
            anchor="w",
        ).pack(fill=tk.X, pady=(0, 6))

        Button(
            body,
            text="查看运行日志",
            icon="terminal",
            style="secondary",
            size="md",
            surface=COLORS["surface"],
            command=self.show_log_page,
        ).pack(fill=tk.X, pady=(0, 6))
        self.settings_quick_button = Button(
            body,
            text="打开配置设置",
            icon="sliders",
            style="secondary",
            size="md",
            surface=COLORS["surface"],
            command=self.show_settings_page,
        )
        self.settings_quick_button.pack(fill=tk.X)

    def _apply_overview_values(self, values):
        """把概览数值写入四宫格标签并做省略适配"""
        for key, value in values.items():
            label = self._ov_labels.get(key)
            if label is not None:
                try:
                    label._full_text = value
                    self._fit_ellipsis(label, label.winfo_width())
                except tk.TclError:
                    pass

    def _refresh_overview(self):
        """刷新连接概览卡片与侧栏服务器地址"""
        if not self._ov_labels:
            return
        if is_remote_mode():
            self._refresh_overview_remote()
            return

        config = load_frpc_toml() or {}
        server_addr = config.get("server_addr")
        server_port = config.get("server_port")
        server_text = (
            f"{server_addr}:{server_port}"
            if server_addr and server_port
            else (str(server_addr) if server_addr else "未配置")
        )
        web_addr = config.get("web_addr") or "127.0.0.1"
        web_port = config.get("web_port") or "7400"
        proxies = config.get("proxies") or []
        log_level = str(config.get("log_level") or "info").upper()

        self._apply_overview_values({
            "server": server_text,
            "web": f"{web_addr}:{web_port}",
            "proxies": f"{len(proxies)} 条规则",
            "log": log_level,
        })

    def _refresh_overview_remote(self):
        """远程模式：先显示连接目标，再在后台读取远程配置补齐服务端信息"""
        remote = get_remote_settings()
        target = f"{remote['host']}:{remote['port']}" if remote['host'] else "未配置"
        self._apply_overview_values({
            "server": "—",
            "web": target,
            "proxies": "—",
            "log": "—",
        })
        if not self._remote_connected:
            return
        self._overview_gen += 1
        generation = self._overview_gen

        def worker():
            config = load_frpc_toml() or {}
            self._call_in_ui(lambda: self._apply_remote_overview(generation, config))

        threading.Thread(target=worker, daemon=True).start()

    def _apply_remote_overview(self, generation, config):
        """后台读取远程配置后回填概览（UI 线程）"""
        if generation != self._overview_gen or not self._ov_labels:
            return
        if not config:
            # 读取失败时保留占位符，避免把不可达实例误显示为「未配置 / 0 条规则」
            return
        server_addr = config.get("server_addr")
        server_port = config.get("server_port")
        server_text = (
            f"{server_addr}:{server_port}"
            if server_addr and server_port
            else (str(server_addr) if server_addr else "未配置")
        )
        proxies = config.get("proxies") or []
        log_level = str(config.get("log_level") or "info").upper()
        self._apply_overview_values({
            "server": server_text,
            "proxies": f"{len(proxies)} 条规则",
            "log": log_level,
        })

    def _ellipsize(self, label, full, max_width):
        """按可用宽度截断文本并追加省略号"""
        if not full or max_width <= 0:
            return full
        try:
            font = getattr(label, "_measure_font", None)
            if font is None:
                font = tkfont.Font(font=label.cget("font"))
                label._measure_font = font
        except tk.TclError:
            return full
        if font.measure(full) <= max_width:
            return full
        ellipsis = "…"
        lo, hi = 0, len(full)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if font.measure(full[:mid] + ellipsis) <= max_width:
                lo = mid
            else:
                hi = mid - 1
        return full[:lo] + ellipsis if lo > 0 else ellipsis

    def _fit_ellipsis(self, label, width=None):
        """按标签当前宽度自适应显示完整文本或省略文本"""
        full = getattr(label, "_full_text", "")
        if not full:
            return
        try:
            if width is None or width <= 1:
                width = label.winfo_width()
            if width <= 1:
                return
            text = self._ellipsize(label, full, width - 2)
            if text != label.cget("text"):
                label.config(text=text)
        except tk.TclError:
            pass

    def _on_settings_saved(self):
        self._refresh_overview()
        self._update_sidebar_server()
        # 设置可能切换了运行模式或远程目标：重置状态并重新检测连接
        self._remote_connected = False
        self._remote_connect_error = None
        self._remote_manual_disconnect = False
        self._remote_check_seq += 1  # 使切换前的在途检测结果失效
        self._last_known_running = None
        if self.current_page == "proxy":
            self.show_status_page()
        elif self.current_page == "log":
            self.show_log_page()
        elif self.current_page == "status":
            self.update_status_ui()
        self.detect_existing_frpc_process_async()

    def show_proxy_page(self):
        """显示代理页面"""
        # 检查服务是否已启动 / 远程是否已连接
        if not self.is_service_running():
            if is_remote_mode():
                messagebox.showwarning("提示", "请先连接远程实例")
            else:
                messagebox.showwarning("提示", "请先启动 FRPC 服务")
            self.show_status_page()
            return

        self.clear_content()
        self.current_page = "proxy"
        self.update_menu_highlight(1)

        # 使用代理管理器显示代理页面
        self.proxy_manager.show_proxy_page()

    def show_log_page(self):
        """显示日志页面"""
        self.clear_content()
        self.current_page = "log"
        self.update_menu_highlight(2)
        self.log_manager.show_log_page()

    def show_settings_page(self):
        """显示设置窗口"""
        # 本机模式运行中不允许修改设置；远程模式随时可修改连接目标
        if not is_remote_mode() and self.is_service_running():
            messagebox.showwarning("提示", "请先停止 FRPC 服务才能打开设置")
            return

        show_settings_window(
            self.root,
            on_saved=self._on_settings_saved,
            toast_callback=self.toast,
        )
        page_index = {"status": 0, "proxy": 1, "log": 2}
        if self.current_page in page_index:
            self.update_menu_highlight(page_index[self.current_page])

    def update_menu_highlight(self, active_index):
        """更新菜单按钮高亮状态"""
        for i, btn in enumerate(self.menu_buttons):
            btn.set_active(i == active_index)

    # ------------------------------------------------------------------
    # 状态展示
    # ------------------------------------------------------------------
    def _set_status_view(self, title, hint, tone="muted"):
        """更新服务状态视图（总览页 + 侧栏）"""
        t = TONES.get(tone, TONES["muted"])
        if self.status_label is not None:
            try:
                self.status_label.config(text=title, fg=t["fg"])
            except tk.TclError:
                pass
        if self.status_hint is not None:
            try:
                self.status_hint.config(text=hint)
            except tk.TclError:
                pass
        if self.hero_pill is not None:
            try:
                self.hero_pill.set(text=title, fg=t["fg"], bg=t["soft"], dot=t["dot"])
            except tk.TclError:
                pass
        self._draw_hero_icon(tone)
        self._update_sidebar_status(title, tone)

    def is_service_running(self):
        """检查服务是否正在运行（远程模式返回与远程实例的连接状态）"""
        if is_remote_mode():
            return bool(self._remote_connected)

        # 如果进程对象存在且正在运行
        if self.frpc_process is not None:
            if self.frpc_process.poll() is None:
                return True
            self.frpc_process = None

        # 检查是否有其他 frpc 进程在运行（通过 API 检测）
        status_code = check_frpc_service_status()
        return status_code == 200

    def detect_existing_frpc_process_async(self):
        """异步检测是否已有 frpc 进程在运行 / 远程实例是否可达（在后台线程中执行）"""

        def check_thread():
            if is_remote_mode():
                self._start_remote_check("startup")
                return

            status_code = check_frpc_service_status()
            running = status_code == 200
            self._call_in_ui(
                lambda: self._apply_monitored_service_state(running, source="startup")
            )

        thread = threading.Thread(target=check_thread, daemon=True)
        thread.start()

    def _start_remote_check(self, source="monitor"):
        """后台检测远程实例可达性；带序号以忽略过期结果"""
        remote = get_remote_settings()
        self._remote_check_seq += 1
        seq = self._remote_check_seq

        def worker():
            result = test_remote_connection(
                remote['host'], remote['port'], remote['user'], remote['password']
            )
            self._call_in_ui(lambda: self._on_remote_check_result(seq, result, source))

        threading.Thread(target=worker, daemon=True).start()

    def _on_remote_check_result(self, seq, result, source):
        """仅接受最新一次检测的结果（UI 线程）"""
        if seq != self._remote_check_seq:
            return
        self._on_remote_monitor(result, source=source)

    def _on_remote_monitor(self, result, source="monitor"):
        """处理远程可达性检测结果（UI 线程）"""
        if self._is_operation_in_progress():
            return
        # 用户主动断开后，后台监听不再自动重连，等待手动点击「连接远程」
        if self._remote_manual_disconnect and source != "startup":
            return
        ok = bool(result.get("ok"))
        self._remote_connected = ok
        self._remote_connect_error = None if ok else result.get("message")
        self._apply_monitored_service_state(ok, source=f"remote_{source}")
        if ok and self.current_page == "status":
            self._refresh_overview()

    def _call_in_ui(self, callback):
        """从后台线程投递 UI 回调；窗口已销毁时静默忽略"""
        try:
            self.root.after(0, callback)
        except Exception:
            pass

    def _is_operation_in_progress(self):
        """启动/停止过程中跳过进程监听刷新，避免打断加载态"""
        progress = getattr(self, "progress_frame", None)
        if progress is None:
            return False
        try:
            return bool(progress.winfo_ismapped())
        except tk.TclError:
            return False

    def start_process_monitor(self):
        """启动 frpc 进程定期监听"""
        self.stop_process_monitor()
        self._process_monitor_after_id = self.root.after(
            PROCESS_MONITOR_INTERVAL_MS,
            self._process_monitor_tick,
        )

    def stop_process_monitor(self):
        """停止 frpc 进程定期监听"""
        after_id = self._process_monitor_after_id
        if not after_id:
            return
        try:
            self.root.after_cancel(after_id)
        except Exception:
            pass
        self._process_monitor_after_id = None

    def _process_monitor_tick(self):
        """每 30 秒检查一次 frpc 是否仍在运行，并同步 UI"""
        self._process_monitor_after_id = None
        self._process_monitor_after_id = self.root.after(
            PROCESS_MONITOR_INTERVAL_MS,
            self._process_monitor_tick,
        )

        if self._is_operation_in_progress():
            return

        if is_remote_mode():
            if self._remote_manual_disconnect:
                return
            self._start_remote_check("monitor")
            return

        if self.frpc_process is not None:
            if self.frpc_process.poll() is None:
                self._apply_monitored_service_state(True, source="owned")
                return
            self.frpc_process = None
            self._apply_monitored_service_state(False, source="owned_exit")
            return

        def check_api():
            running = check_frpc_service_status() == 200
            self._call_in_ui(
                lambda: self._apply_monitored_service_state(running, source="api")
            )

        threading.Thread(target=check_api, daemon=True).start()

    def _apply_monitored_service_state(self, running, source="monitor"):
        """根据监听到的运行状态刷新菜单与页面"""
        if self._is_operation_in_progress():
            return

        previous = self._last_known_running
        self._last_known_running = bool(running)

        self.update_proxy_menu_state()
        self.update_settings_menu_state()

        if previous is not None and previous == bool(running):
            return

        if self.current_page == "status":
            self.update_status_ui()
        elif not running and self.current_page == "proxy":
            self.show_status_page()

        if (
            running
            and source == "startup"
            and self.frpc_process is None
            and not is_remote_mode()
        ):
            self._update_ui_for_external_process()

    def _update_ui_for_external_process(self):
        """更新 UI 以显示外部启动的进程"""
        self._last_known_running = True
        if self.status_label is not None:
            self._set_status_view(
                "运行中（外部启动）",
                "检测到已有 FRPC 进程在运行，当前窗口不会接管该进程。",
                "warning",
            )
            self._show_action_button("stop_disabled")
        self.update_proxy_menu_state()
        self.update_settings_menu_state()

    def update_proxy_menu_state(self):
        """更新代理菜单按钮的启用/禁用状态"""
        if len(self.menu_buttons) > 1:
            proxy_button = self.menu_buttons[1]
            proxy_button.set_enabled(self.is_service_running())

    def update_settings_menu_state(self):
        """更新设置菜单按钮的启用/禁用状态（远程模式随时可修改连接配置）"""
        allow_settings = is_remote_mode() or not self.is_service_running()
        if len(self.menu_buttons) > 3:
            settings_button = self.menu_buttons[3]
            settings_button.set_enabled(allow_settings)
        quick_btn = getattr(self, "settings_quick_button", None)
        if quick_btn is not None:
            try:
                quick_btn.config(state=tk.NORMAL if allow_settings else tk.DISABLED)
            except tk.TclError:
                pass

    def update_status_ui(self):
        """根据实际服务状态更新状态页面的 UI"""
        if self.status_label is None:
            return

        if is_remote_mode():
            self._update_remote_status_ui()
            return

        if self.frpc_process is not None and self.frpc_process.poll() is None:
            self._set_status_view(
                "服务运行中", "FRPC 服务已启动，现在可以管理代理规则。", "success"
            )
            self._show_action_button("stop")
        elif self.is_service_running():
            self._set_status_view(
                "运行中（外部启动）",
                "检测到已有 FRPC 进程在运行，当前窗口不会接管该进程。",
                "warning",
            )
            self._show_action_button("stop_disabled")
        else:
            self._set_status_view(
                "服务未启动", "配置完成后即可启动服务，开始内网穿透。", "muted"
            )
            self._show_action_button("start")

    def _update_remote_status_ui(self):
        """远程管理模式下更新状态视图"""
        target = get_remote_target_display()
        if self._remote_connected:
            self._set_status_view(
                "远程已连接",
                f"已连接 {target}，可以管理远程实例的代理规则。",
                "success",
            )
            self._show_action_button("stop")
        elif self._remote_connect_error:
            self._set_status_view("连接失败", self._remote_connect_error, "danger")
            self._show_action_button("start")
        else:
            self._set_status_view(
                "远程未连接",
                f"点击「连接远程」建立与 {target} 的管理连接。",
                "muted",
            )
            self._show_action_button("start")

    def show_loading(self, message="处理中..."):
        """显示加载状态（加载期间以进度条替换操作按钮）"""
        if self.progress_frame is None:
            return
        self.progress_label.config(text=message)
        if self._hero_buttons is not None:
            self._hero_buttons.pack_forget()
        self.progress_frame.pack(pady=(16, 4))
        self.progress_bar.start()
        if self.start_button is not None:
            self.start_button.config(state=tk.DISABLED)
        if self.stop_button is not None:
            self.stop_button.config(state=tk.DISABLED)

    def hide_loading(self):
        """隐藏加载状态"""
        if self.progress_frame is None:
            return
        self.progress_bar.stop()
        self.progress_frame.pack_forget()
        if self._hero_buttons is not None:
            try:
                if not self._hero_buttons.winfo_ismapped():
                    self._hero_buttons.pack(anchor=tk.CENTER, pady=(18, 6))
            except tk.TclError:
                pass

    # ------------------------------------------------------------------
    # 服务启停逻辑
    # ------------------------------------------------------------------
    def _begin_service_op(self, kind):
        """开始一次启动/停止操作，并启动 10 秒超时计时"""
        self._cancel_service_op_timeout()
        self._service_op_id += 1
        op_id = self._service_op_id
        self._service_op_kind = kind
        self._service_op_after_id = self.root.after(
            SERVICE_OP_TIMEOUT_MS,
            lambda: self._on_service_op_timeout(op_id, kind),
        )
        return op_id

    def _cancel_service_op_timeout(self):
        """取消启动/停止超时计时"""
        after_id = self._service_op_after_id
        if not after_id:
            return
        try:
            self.root.after_cancel(after_id)
        except Exception:
            pass
        self._service_op_after_id = None

    def _finish_service_op(self, op_id):
        """结束操作；若 op_id 已失效（超时或被取代）则返回 False"""
        if op_id != self._service_op_id:
            return False
        self._cancel_service_op_timeout()
        self._service_op_id += 1
        self._service_op_kind = None
        return True

    def _invalidate_service_op(self):
        """使进行中的操作回调失效（用于超时）"""
        self._cancel_service_op_timeout()
        self._service_op_id += 1
        self._service_op_kind = None

    def _terminate_frpc_process(self, timeout=2):
        """尽力终止当前持有的 frpc 进程"""
        process = self.frpc_process
        self.frpc_process = None
        if process is None:
            return
        try:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=timeout)
        except Exception:
            pass

    def _restore_ui_after_op(self, running):
        """按实际运行状态恢复按钮与菜单"""
        self.hide_loading()
        self._last_known_running = bool(running)
        if self.current_page == "status":
            self.update_status_ui()
        self.update_proxy_menu_state()
        self.update_settings_menu_state()

    def _on_service_op_timeout(self, op_id, kind):
        """启动/停止超过 10 秒仍未完成"""
        if op_id != self._service_op_id:
            return
        self._service_op_after_id = None
        self._invalidate_service_op()

        if kind == "start":
            self._terminate_frpc_process()
            self._restore_ui_after_op(False)
            if self.current_page == "status" and self.status_label is not None:
                self._set_status_view(
                    "启动失败",
                    "启动超时，请检查配置、客户端路径和服务器连通性。",
                    "danger",
                )
            messagebox.showerror("错误", "启动 FRPC 服务失败：操作超时（超过 10 秒）")
            return

        if kind == "connect":
            self._remote_connected = False
            self._remote_connect_error = "连接超时，请检查目标 IP、端口与网络"
            self._restore_ui_after_op(False)
            messagebox.showerror("错误", "连接远程实例超时（超过 10 秒）")
            return

        # stop 超时：强制结束进程并恢复为已停止
        self._terminate_frpc_process(timeout=1)
        self._restore_ui_after_op(False)
        if self.current_page == "proxy":
            self.show_status_page()
        elif self.current_page == "status" and self.status_label is not None:
            self._set_status_view(
                "已停止",
                "停止超时，已尝试强制结束进程，请确认服务是否仍在运行。",
                "warning",
            )
        messagebox.showerror("错误", "停止 FRPC 服务失败：操作超时（超过 10 秒）")

    # ------------------------------------------------------------------
    # 远程连接管理（局域网管理）
    # ------------------------------------------------------------------
    def connect_remote(self):
        """连接局域网内其他设备的 frpc 管理面板"""
        remote = get_remote_settings()
        host = remote['host']
        if not host:
            if messagebox.askyesno(
                "未配置远程目标",
                "尚未配置局域网管理目标。\n是否打开设置填写目标 IP、端口与访问凭证？",
            ):
                self.show_settings_page()
            return

        target = f"{host}:{remote['port']}"
        self._remote_manual_disconnect = False
        self._remote_check_seq += 1  # 使旧的监听结果失效
        self.show_loading("正在连接远程实例...")
        if self.current_page == "status":
            self._set_status_view("正在连接", f"正在连接 {target} ...", "primary")
        op_id = self._begin_service_op("connect")

        def worker():
            result = test_remote_connection(
                host, remote['port'], remote['user'], remote['password']
            )
            self._call_in_ui(lambda r=result: self._on_remote_connect_done(r, op_id))

        threading.Thread(target=worker, daemon=True).start()

    def _on_remote_connect_done(self, result, op_id=None):
        """远程连接结果回调（UI 线程）"""
        if op_id is not None and not self._finish_service_op(op_id):
            return
        self.hide_loading()
        ok = bool(result.get("ok"))
        self._remote_connected = ok
        self._remote_connect_error = None if ok else result.get("message")
        self._last_known_running = ok
        if self.current_page == "status":
            self.update_status_ui()
        self.update_proxy_menu_state()
        self.update_settings_menu_state()
        if ok:
            if self.current_page == "status":
                self._refresh_overview()
            self.toast("已连接远程实例")
        else:
            messagebox.showerror("连接失败", result.get("message") or "无法连接远程实例")

    def disconnect_remote(self):
        """断开与远程实例的管理连接（不会停止远程 frpc 进程）"""
        self._remote_manual_disconnect = True
        self._remote_check_seq += 1  # 使在途监听结果失效
        self._remote_connected = False
        self._remote_connect_error = None
        self._last_known_running = False
        if self.current_page == "proxy":
            self.show_status_page()
        elif self.current_page == "status":
            self.update_status_ui()
        self.update_proxy_menu_state()
        self.update_settings_menu_state()
        self.toast("已断开远程连接（远程 frpc 仍在运行）", "info")

    def start_frpc(self):
        """启动 FRPC 服务（远程模式下改为连接远程实例）"""
        if is_remote_mode():
            self.connect_remote()
            return

        if not os.path.exists(FRPC_TOML_FILE):
            messagebox.showerror("错误", f"未找到 {FRPC_TOML_DISPLAY} 配置文件")
            return

        frpc_exe_path = get_frpc_exe_path()
        if not frpc_exe_path or not os.path.exists(frpc_exe_path):
            if messagebox.askyesno(
                "未找到客户端",
                "未找到 frpc.exe。\n是否打开设置，从 GitHub Releases 选择版本下载？",
            ):
                show_settings_window(
                    self.root,
                    on_saved=self._on_settings_saved,
                    toast_callback=self.toast,
                )
            return

        if self.frpc_process is not None:
            if self.frpc_process.poll() is None:
                messagebox.showwarning("提示", "FRPC 服务已在运行中")
                return
            self.frpc_process = None

        status_code = check_frpc_service_status()
        if status_code == 200:
            messagebox.showwarning("提示", "FRPC 服务已在运行中（可能是外部启动的）")
            self.update_status_ui()
            self.update_proxy_menu_state()
            self.update_settings_menu_state()
            return

        ensure_log_dir()

        self.show_loading("正在启动服务...")
        if self.current_page == "status":
            self._set_status_view("正在启动", "正在启动 FRPC 服务，请稍候...", "primary")
        op_id = self._begin_service_op("start")

        def start_thread():
            try:
                process = subprocess.Popen(
                    [frpc_exe_path, "-c", FRPC_TOML_FILE],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                )
                self.frpc_process = process

                deadline = time.time() + SERVICE_OP_TIMEOUT_SEC
                while time.time() < deadline:
                    if op_id != self._service_op_id:
                        return

                    if process.poll() is not None:
                        error_msg = "服务启动失败"
                        try:
                            _, stderr = process.communicate(timeout=1)
                            if stderr:
                                error_msg = stderr.decode("utf-8", errors="ignore")[:200]
                        except Exception:
                            pass
                        self._call_in_ui(lambda msg=error_msg: self._start_failed(msg, op_id))
                        return

                    if check_frpc_service_status() == 200:
                        self._call_in_ui(lambda: self._start_success(op_id))
                        return

                    time.sleep(0.3)

                self._call_in_ui(lambda: self._start_failed("操作超时（超过 10 秒）", op_id))

            except Exception as e:
                self._call_in_ui(lambda err=str(e): self._start_failed(err, op_id))

        thread = threading.Thread(target=start_thread, daemon=True)
        thread.start()

    def _start_success(self, op_id=None):
        """启动成功的回调"""
        if op_id is not None and not self._finish_service_op(op_id):
            return

        self.hide_loading()
        self._last_known_running = True
        self._set_status_view(
            "服务运行中", "FRPC 服务已启动，现在可以管理代理规则。", "success"
        )
        self._show_action_button("stop")

        self.update_proxy_menu_state()
        self.update_settings_menu_state()
        self.toast("FRPC 服务已启动")

    def _start_failed(self, error_msg, op_id=None):
        """启动失败的回调"""
        if op_id is not None and not self._finish_service_op(op_id):
            return

        self.hide_loading()
        self._terminate_frpc_process()
        self._last_known_running = False

        self._set_status_view(
            "启动失败", "请检查配置、客户端路径和服务器连通性。", "danger"
        )
        self._show_action_button("start")

        self.update_proxy_menu_state()
        self.update_settings_menu_state()
        messagebox.showerror("错误", f"启动 FRPC 服务失败：{error_msg}")

    def stop_frpc(self):
        """停止 FRPC 服务（远程模式下改为断开远程连接）"""
        if is_remote_mode():
            self.disconnect_remote()
            return

        if self.frpc_process is None:
            status_code = check_frpc_service_status()
            if status_code == 200:
                messagebox.showwarning(
                    "提示",
                    "FRPC 服务正在运行，但该进程不是由此程序启动的，无法通过此程序停止。\n请手动停止该进程。",
                )
            else:
                messagebox.showwarning("提示", "FRPC 服务未运行")
            return

        if self.frpc_process.poll() is not None:
            self.frpc_process = None
            self.update_status_ui()
            self.update_proxy_menu_state()
            self.update_settings_menu_state()
            return

        self.show_loading("正在停止服务...")
        if self.current_page == "status":
            self._set_status_view("正在停止", "正在停止 FRPC 服务，请稍候...", "primary")
        op_id = self._begin_service_op("stop")
        process = self.frpc_process

        def stop_thread():
            try:
                process.terminate()
                try:
                    process.wait(timeout=max(1.0, SERVICE_OP_TIMEOUT_SEC - 2))
                except subprocess.TimeoutExpired:
                    process.kill()
                    try:
                        process.wait(timeout=1.5)
                    except subprocess.TimeoutExpired:
                        self._call_in_ui(lambda: self._stop_failed("操作超时（超过 10 秒）", op_id))
                        return

                if op_id != self._service_op_id:
                    return

                if self.frpc_process is process:
                    self.frpc_process = None

                self._call_in_ui(lambda: self._stop_success(op_id))

            except Exception as e:
                if self.frpc_process is process:
                    self.frpc_process = None
                self._call_in_ui(lambda err=str(e): self._stop_failed(err, op_id))

        thread = threading.Thread(target=stop_thread, daemon=True)
        thread.start()

    def _stop_success(self, op_id=None):
        """停止成功的回调"""
        if op_id is not None and not self._finish_service_op(op_id):
            return

        self.hide_loading()
        self._last_known_running = False
        self._set_status_view("已停止", "服务已停止，可以修改设置或重新启动。", "muted")
        self._show_action_button("start")

        self.update_proxy_menu_state()
        self.update_settings_menu_state()

        if self.current_page == "proxy":
            self.show_status_page()

        self.toast("FRPC 服务已停止", "info")

    def _stop_failed(self, error_msg, op_id=None):
        """停止失败的回调"""
        if op_id is not None and not self._finish_service_op(op_id):
            return

        self.hide_loading()
        self._terminate_frpc_process(timeout=1)
        self._last_known_running = False

        self._set_status_view(
            "已停止", "停止过程出现异常，请确认进程是否仍在运行。", "warning"
        )
        self._show_action_button("start")

        self.update_proxy_menu_state()
        self.update_settings_menu_state()

        if self.current_page == "proxy":
            self.show_status_page()

        messagebox.showerror("错误", f"停止 FRPC 服务失败：{error_msg}")

    def on_closing(self):
        """窗口关闭时的处理"""
        self._cancel_service_op_timeout()
        self.stop_process_monitor()

        if hasattr(self, "log_manager"):
            self.log_manager.stop_auto_refresh()
        if hasattr(self, "proxy_manager"):
            self.proxy_manager.on_page_hidden()

        if self.frpc_process is not None and self.frpc_process.poll() is None:
            try:
                self.frpc_process.terminate()
                try:
                    self.frpc_process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    self.frpc_process.kill()
                    self.frpc_process.wait()
            except Exception:
                pass
            self.frpc_process = None

        self.root.destroy()


def show_main_window():
    """显示主窗口"""
    if not check_frpc_config():
        return False

    root = tk.Tk()
    root.withdraw()
    reset_caches()
    apply_window_icon(root)
    apply_theme(root)
    MainWindow(root)
    center_window(root, 1060, 700)
    root.deiconify()
    root.mainloop()
    return True


if __name__ == "__main__":
    show_main_window()
