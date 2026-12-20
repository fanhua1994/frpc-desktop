import subprocess
import sys
import tkinter as tk
from tkinter import messagebox

from .setting import (
    load_frpc_toml,
    get_port_range,
    get_web_auth_from_json,
    get_config_from_json,
)
from .config_api import (
    get_proxy_status,
    is_remote_mode,
    read_frpc_toml_content,
    update_remote_config_with_proxies,
    write_config_file,
)
from .theme import (
    COLORS,
    TONES,
    FONT_BODY,
    FONT_BODY_BOLD,
    FONT_FAMILY,
    FONT_SECTION,
    FONT_SMALL,
    FONT_SMALL_BOLD,
    FONT_TINY,
    FONT_TINY_BOLD,
)
from .widgets import (
    Button,
    Card,
    ChipGroup,
    IconButton,
    Pill,
    RoundedEntry,
    ScrollFrame,
    ToggleSwitch,
    icon_badge,
    icon_label,
    show_toast,
)
from .util import (
    FRPC_TOML_FILE,
    LOG_FILE_TOML,
    apply_window_icon,
    ensure_config_dir,
    ensure_log_dir,
    validate_ip_address,
    validate_port,
)

# frpc 重载后短暂中间态，需延迟刷新
_PENDING_PROXY_STATUSES = frozenset({"wait start", "wait_start", "new"})

PROXY_TYPES = ("tcp", "udp", "http", "https", "tcpmux", "stcp", "sudp", "xtcp")

TYPE_STYLE = {
    "tcp": ("#EEF2FF", "#4338CA"),
    "udp": ("#ECFEFF", "#0E7490"),
    "http": ("#ECFDF5", "#047857"),
    "https": ("#F0FDF4", "#15803D"),
    "tcpmux": ("#FFF7ED", "#C2410C"),
    "stcp": ("#F5F3FF", "#6D28D9"),
    "sudp": ("#FDF2F8", "#BE185D"),
    "xtcp": ("#FEFCE8", "#A16207"),
}

TYPE_DESC = {
    "tcp": "通过服务器远程端口，映射本地 TCP 服务",
    "udp": "通过服务器远程端口，映射本地 UDP 服务",
    "http": "通过域名访问本地 HTTP 服务（子域名或自定义域名）",
    "https": "通过域名访问本地 HTTPS 服务（子域名或自定义域名）",
    "tcpmux": "基于 HTTP 多路复用的 TCP 端口复用",
    "stcp": "安全 TCP 点对点穿透，需要访问端配合",
    "sudp": "安全 UDP 点对点穿透，需要访问端配合",
    "xtcp": "点对点直连穿透，适合大流量场景",
}


def generate_frpc_toml_with_proxies(server_addr, server_port, token=None, web_addr="127.0.0.1", web_port=7400, log_level="info", web_user=None, web_password=None, proxies=None):
    """
    生成包含代理配置的完整 frpc.toml 文件
    """
    config_content = f'''serverAddr = "{server_addr}"
serverPort = {server_port}

# 认证配置
auth.method = "token"
'''

    if token:
        config_content += f'auth.token = "{token}"\n'
    else:
        config_content += '# auth.token = ""\n'

    config_content += f'''
# 监控
webServer.addr = "{web_addr}"
webServer.port = {web_port}
'''

    if web_user and web_password:
        config_content += f'webServer.user = "{web_user}"\n'
        config_content += f'webServer.password = "{web_password}"\n'

    config_content += f'''
# 日志配置
log.to = "{LOG_FILE_TOML}"
log.level = "{log_level}"
'''

    if proxies:
        for proxy in proxies:
            config_content += '\n[[proxies]]\n'
            config_content += f'name = "{proxy.get("name", "")}"\n'
            config_content += f'type = "{proxy.get("type", "")}"\n'

            enabled = proxy.get('enabled', True)
            config_content += f'enabled = {str(bool(enabled)).lower()}\n'

            if 'localIP' in proxy:
                config_content += f'localIP = "{proxy["localIP"]}"\n'
            if 'localPort' in proxy:
                config_content += f'localPort = {proxy["localPort"]}\n'
            if 'remotePort' in proxy:
                config_content += f'remotePort = {proxy["remotePort"]}\n'
            if 'subdomain' in proxy:
                config_content += f'subdomain = "{proxy["subdomain"]}"\n'
            if 'customDomains' in proxy and proxy['customDomains']:
                domains = proxy['customDomains']
                if isinstance(domains, list):
                    domains_str = ', '.join([f'"{d}"' for d in domains])
                    config_content += f'customDomains = [{domains_str}]\n'
                else:
                    config_content += f'customDomains = ["{domains}"]\n'
            if 'annotations' in proxy and proxy['annotations']:
                for key, value in proxy['annotations'].items():
                    config_content += f'annotations.{key} = "{value}"\n'

    ensure_config_dir()
    ensure_log_dir()
    with open(FRPC_TOML_FILE, 'w', encoding='utf-8') as f:
        f.write(config_content)

    return True


def _walk_widgets(widget):
    yield widget
    for child in widget.winfo_children():
        yield from _walk_widgets(child)


class ProxyManager:
    """代理管理界面"""

    # 表格列定义：(weight, minsize)
    COLUMNS = (
        (3, 96),    # 名称
        (0, 72),    # 类型
        (0, 90),    # 状态
        (3, 108),   # 本地地址
        (3, 112),   # 远程地址
        (0, 54),    # 开关
        (0, 68),    # 操作
    )

    def __init__(self, parent_window, content_frame, refresh_callback=None, toast_callback=None):
        self.parent_window = parent_window
        self.content_frame = content_frame
        self.refresh_callback = refresh_callback
        self.toast_callback = toast_callback
        self._status_refresh_after_id = None

        self.list_frame = None
        self.rows_container = None
        self.selected_name = None
        self._rows = {}
        self._row_data = {}
        self._render_sig = None
        self._stats_labels = {}
        self._hovered_name = None
        self._hover_sync_id = None

    # ------------------------------------------------------------------
    # 工具
    # ------------------------------------------------------------------
    def _notify(self, message, kind="success"):
        if self.toast_callback:
            self.toast_callback(message, kind)
        else:
            messagebox.showinfo("成功", message)

    def _page_alive(self):
        if self.rows_container is None:
            return False
        try:
            return bool(self.rows_container.winfo_exists())
        except tk.TclError:
            return False

    def on_page_hidden(self):
        """离开代理页时清理状态"""
        self._cancel_status_settle_refresh()
        self._cancel_hover_sync()
        self._hovered_name = None
        self.list_frame = None
        self.rows_container = None
        self.selected_name = None
        self._rows = {}
        self._row_data = {}
        self._render_sig = None
        self._stats_labels = {}

    def _configure_columns(self, frame):
        for idx, (weight, minsize) in enumerate(self.COLUMNS):
            frame.grid_columnconfigure(idx, weight=weight, minsize=minsize)

    def _format_local_addr(self, proxy):
        local_ip = proxy.get('localIP', '')
        local_port = proxy.get('localPort', '')
        if local_ip and local_port != '':
            return f"{local_ip}:{local_port}"
        return local_ip or ''

    def _format_remote_addr(self, proxy):
        if proxy.get('remotePort') not in (None, ''):
            return str(proxy['remotePort'])
        if proxy.get('subdomain'):
            return proxy['subdomain']
        custom_domains = proxy.get('customDomains')
        if custom_domains:
            if isinstance(custom_domains, list):
                return ','.join(str(d) for d in custom_domains)
            return str(custom_domains)
        return ''

    def _status_display(self, status_text):
        """将 frpc 原始状态映射为中文文案与色调"""
        raw = "" if status_text is None else str(status_text).strip()
        low = raw.lower()
        if low == "running":
            return "运行中", "success"
        if low in _PENDING_PROXY_STATUSES:
            return "启动中", "warning"
        if any(key in low for key in ("error", "failed", "closed")):
            return "异常", "danger"
        if not raw:
            return "未知", "muted"
        return raw, "primary"

    # ------------------------------------------------------------------
    # 页面构建
    # ------------------------------------------------------------------
    def show_proxy_page(self):
        """显示代理页面"""
        for widget in self.content_frame.winfo_children():
            widget.destroy()

        self._render_sig = None
        self.selected_name = None
        self._rows = {}
        self._row_data = {}

        page = tk.Frame(self.content_frame, bg=COLORS["bg"])
        page.pack(fill=tk.BOTH, expand=True, padx=28, pady=(22, 24))

        header = tk.Frame(page, bg=COLORS["bg"])
        header.pack(fill=tk.X)

        title_box = tk.Frame(header, bg=COLORS["bg"])
        title_box.pack(side=tk.LEFT)
        tk.Label(
            title_box,
            text="代理管理",
            font=(FONT_FAMILY, 17, "bold"),
            bg=COLORS["bg"],
            fg=COLORS["text"],
            anchor="w",
        ).pack(anchor=tk.W)
        tk.Label(
            title_box,
            text="管理内网服务的隧道与端口映射，修改后自动热重载",
            font=FONT_SMALL,
            bg=COLORS["bg"],
            fg=COLORS["muted"],
            anchor="w",
        ).pack(anchor=tk.W, pady=(3, 0))

        actions = tk.Frame(header, bg=COLORS["bg"])
        actions.pack(side=tk.RIGHT)
        Button(
            actions,
            text="新增代理",
            icon="plus",
            style="primary",
            size="md",
            surface=COLORS["bg"],
            command=self.add_proxy,
        ).pack(side=tk.RIGHT, padx=(8, 0))
        Button(
            actions,
            text="刷新",
            icon="refresh",
            style="secondary",
            size="md",
            surface=COLORS["bg"],
            command=self.refresh_proxy_list,
        ).pack(side=tk.RIGHT)

        # 统计卡片
        stats_row = tk.Frame(page, bg=COLORS["bg"])
        stats_row.pack(fill=tk.X, pady=(16, 0))
        stats_row.grid_columnconfigure(0, weight=1, uniform="stat")
        stats_row.grid_columnconfigure(1, weight=1, uniform="stat")
        stats_row.grid_columnconfigure(2, weight=1, uniform="stat")

        stat_specs = (
            ("total", "layers", "全部规则", COLORS["primary_soft"], COLORS["primary"]),
            ("running", "activity", "运行中", COLORS["success_soft"], COLORS["success"]),
            ("disabled", "power", "已禁用", "#EEF2F7", "#64748B"),
        )
        for idx, (key, icon, label, soft, strong) in enumerate(stat_specs):
            tile = Card(
                stats_row,
                padding=(14, 12),
                autosize=True,
                radius=12,
            )
            tile.grid(
                row=0,
                column=idx,
                sticky="ew",
                padx=(0 if idx == 0 else 6, 0 if idx == 2 else 6),
            )
            tbody = tile.body
            icon_badge(tbody, icon, soft, strong, surface=COLORS["surface"], size=38, icon_size=18, radius=11).pack(side=tk.LEFT)
            text_box = tk.Frame(tbody, bg=COLORS["surface"])
            text_box.pack(side=tk.LEFT, padx=(11, 0))
            value_label = tk.Label(
                text_box,
                text="0",
                font=(FONT_FAMILY, 15, "bold"),
                bg=COLORS["surface"],
                fg=COLORS["text"],
                anchor="w",
            )
            value_label.pack(anchor=tk.W)
            tk.Label(
                text_box,
                text=label,
                font=FONT_TINY,
                bg=COLORS["surface"],
                fg=COLORS["muted"],
                anchor="w",
            ).pack(anchor=tk.W)
            self._stats_labels[key] = value_label

        # 列表卡片
        list_card = Card(page, padding=(12, 10))
        list_card.pack(fill=tk.BOTH, expand=True, pady=(16, 0))
        self.list_frame = list_card.body

        table_header = tk.Frame(self.list_frame, bg=COLORS["surface"], height=32)
        table_header.pack(fill=tk.X, padx=(2, 10))
        table_header.pack_propagate(False)
        self._configure_columns(table_header)
        headers = ("名称", "类型", "状态", "本地地址", "远程地址", "启用", "操作")
        for idx, text in enumerate(headers):
            padx = (6, 4) if idx in (0, 5, 6) else (0, 4)
            anchor = "center" if idx == 6 else "w"
            tk.Label(
                table_header,
                text=text,
                font=FONT_TINY_BOLD,
                bg=COLORS["surface"],
                fg=COLORS["muted"],
                anchor=anchor,
            ).grid(row=0, column=idx, sticky="w" if anchor == "w" else "", padx=padx)

        tk.Frame(self.list_frame, bg="#EEF1F7", height=1).pack(fill=tk.X, padx=(2, 10))

        self._scroll = ScrollFrame(self.list_frame, bg=COLORS["surface"])
        self._scroll.pack(fill=tk.BOTH, expand=True, pady=(2, 0))
        self.rows_container = self._scroll.inner

        self.refresh_proxy_list()

    # ------------------------------------------------------------------
    # 列表渲染
    # ------------------------------------------------------------------
    def refresh_proxy_list(self, force=False):
        """刷新代理列表（配置文件 + 运行状态，禁用代理也会显示）"""
        if not self._page_alive():
            return

        config = load_frpc_toml() or {}
        config_proxies = config.get('proxies', []) or []

        status_by_name = {}
        status = get_proxy_status() or {}
        status_error = status.get('error') if isinstance(status, dict) else None
        if isinstance(status, dict) and not status_error:
            for proxy_type, proxy_list in status.items():
                if isinstance(proxy_list, list):
                    for proxy in proxy_list:
                        if isinstance(proxy, dict):
                            name = str(proxy.get('name', ''))
                            if name:
                                status_by_name[name] = proxy

        items = []
        for proxy in config_proxies:
            name = str(proxy.get('name', ''))
            if not name:
                continue
            ptype = str(proxy.get('type', '')).lower()
            enabled = bool(proxy.get('enabled', True))
            runtime = status_by_name.get(name)

            if not enabled:
                status_text, tone = "已禁用", "muted"
            elif runtime:
                status_text, tone = self._status_display(runtime.get('status', 'unknown'))
            elif status_error:
                status_text, tone = "异常", "danger"
            else:
                status_text, tone = "未知", "muted"

            if runtime:
                local_addr = runtime.get('local_addr') or self._format_local_addr(proxy)
                remote_addr = runtime.get('remote_addr') or self._format_remote_addr(proxy)
            else:
                local_addr = self._format_local_addr(proxy)
                remote_addr = self._format_remote_addr(proxy)

            items.append({
                "name": name,
                "type": ptype,
                "enabled": enabled,
                "status_text": status_text,
                "tone": tone,
                "local": local_addr or "—",
                "remote": remote_addr or "—",
            })

        self._update_stats(items)

        sig = (
            status_error,
            bool(config_proxies),  # 配置中是否存在条目（区分空状态）
            tuple(
                (i["name"], i["type"], i["enabled"], i["status_text"], i["tone"], i["local"], i["remote"])
                for i in items
            ),
        )
        if not force and sig == self._render_sig and self._rows:
            return
        self._render_sig = sig
        self._render_rows(items)

    def _update_stats(self, items):
        total = len(items)
        running = sum(1 for i in items if i["enabled"] and i["tone"] == "success")
        disabled = sum(1 for i in items if not i["enabled"])
        for key, value in (("total", total), ("running", running), ("disabled", disabled)):
            label = self._stats_labels.get(key)
            if label is not None:
                try:
                    label.config(text=str(value))
                except tk.TclError:
                    pass

    def _render_rows(self, items):
        self._cancel_hover_sync()
        self._hovered_name = None
        for widget in self.rows_container.winfo_children():
            widget.destroy()
        self._rows = {}
        self._row_data = {}

        names = {item["name"] for item in items}
        if self.selected_name not in names:
            self.selected_name = None

        if not items:
            self._build_empty_state()
            return

        for item in items:
            self._build_row(item)
        self._repaint_rows()
        self._scroll.canvas.yview_moveto(0)
        self._schedule_hover_sync()

    def _build_empty_state(self):
        holder = tk.Frame(self.rows_container, bg=COLORS["surface"])
        holder.pack(fill=tk.BOTH, expand=True, pady=(46, 40))

        badge = icon_badge(
            holder,
            "layers",
            COLORS["primary_soft"],
            COLORS["primary"],
            surface=COLORS["surface"],
            size=72,
            icon_size=32,
            radius=22,
        )
        badge.pack()
        tk.Label(
            holder,
            text="还没有代理规则",
            font=(FONT_FAMILY, 13, "bold"),
            bg=COLORS["surface"],
            fg=COLORS["text"],
        ).pack(pady=(16, 0))
        tk.Label(
            holder,
            text="添加第一条代理规则，把内网服务安全地映射到公网",
            font=FONT_SMALL,
            bg=COLORS["surface"],
            fg=COLORS["muted"],
        ).pack(pady=(6, 0))
        Button(
            holder,
            text="新增代理",
            icon="plus",
            style="primary",
            size="md",
            surface=COLORS["surface"],
            command=self.add_proxy,
        ).pack(pady=(18, 0))

    def _build_row(self, item):
        name = item["name"]
        surface = COLORS["surface"]
        wrapper = tk.Frame(self.rows_container, bg=surface)
        wrapper.pack(fill=tk.X)

        # 不能给 row 设置 height：其子控件用 grid 布局，行高由内容决定；
        # 一旦带 -height，悬停时 configure(bg=...) 会让 Tk 按该高度重新请求
        # 几何尺寸（28 ↔ 56 来回跳），导致整行与行间分割线上下闪动。
        row = tk.Frame(wrapper, bg=surface)
        row.pack(fill=tk.X, padx=(2, 6))
        row.grid_rowconfigure(0, weight=1)
        self._configure_columns(row)

        # 注意：wrapper 是行间分割线 Frame 的父窗口，必须保持底色不变。
        # 若把 wrapper 也纳入悬停重绘，Windows 下父窗口刷底色时会短暂盖住
        # 子窗口分割线（子窗口背景未变不会主动重绘），表现为行间线条闪动。
        bg_widgets = [row]

        name_label = tk.Label(
            row,
            text=name,
            font=FONT_BODY_BOLD,
            bg=surface,
            fg=COLORS["text"],
            anchor="w",
        )
        name_label.grid(row=0, column=0, sticky="w", padx=(6, 4))
        bg_widgets.append(name_label)

        type_bg, type_fg = TYPE_STYLE.get(item["type"], ("#EEF2F7", "#475569"))
        type_pill = Pill(
            row,
            text=item["type"].upper() or "—",
            fg=type_fg,
            bg=type_bg,
            surface=surface,
            height=22,
            font=FONT_TINY_BOLD,
            padx=8,
        )
        type_pill.grid(row=0, column=1, sticky="w", padx=(0, 4))
        bg_widgets.append(type_pill)

        tone = TONES.get(item["tone"], TONES["muted"])
        status_pill = Pill(
            row,
            text=item["status_text"],
            fg=tone["fg"],
            bg=tone["soft"],
            dot=tone["dot"],
            surface=surface,
            height=24,
            font=FONT_SMALL_BOLD,
            padx=9,
        )
        status_pill.grid(row=0, column=2, sticky="w", padx=(0, 4))
        bg_widgets.append(status_pill)

        local_label = tk.Label(
            row,
            text=item["local"],
            font=FONT_SMALL,
            bg=surface,
            fg=COLORS["text_secondary"],
            anchor="w",
        )
        local_label.grid(row=0, column=3, sticky="w", padx=(0, 4))
        bg_widgets.append(local_label)

        remote_label = tk.Label(
            row,
            text=item["remote"],
            font=FONT_SMALL,
            bg=surface,
            fg=COLORS["text"],
            anchor="w",
        )
        remote_label.grid(row=0, column=4, sticky="w", padx=(0, 4))
        bg_widgets.append(remote_label)

        toggle = ToggleSwitch(
            row,
            value=item["enabled"],
            surface=surface,
            command=lambda value, n=name: self._on_row_toggle(n, value),
        )
        toggle.grid(row=0, column=5, sticky="w")
        bg_widgets.append(toggle)

        action_box = tk.Frame(row, bg=surface)
        action_box.grid(row=0, column=6, sticky="w")
        bg_widgets.append(action_box)
        edit_btn = IconButton(
            action_box,
            icon="edit",
            size=28,
            icon_size=15,
            surface=surface,
            command=lambda n=name: self._edit_by_name(n),
        )
        edit_btn.pack(side=tk.LEFT, padx=(0, 2))
        delete_btn = IconButton(
            action_box,
            icon="trash",
            size=28,
            icon_size=15,
            style="danger",
            surface=surface,
            command=lambda n=name: self._delete_by_name(n),
        )
        delete_btn.pack(side=tk.LEFT)
        bg_widgets.extend([edit_btn, delete_btn])

        tk.Frame(wrapper, bg="#EEF1F7", height=1).pack(fill=tk.X, padx=(6, 8))

        record = {
            "wrapper": wrapper,
            "row": row,
            "bg_widgets": bg_widgets,
            "hover": False,
            "toggle": toggle,
        }
        self._rows[name] = record
        self._row_data[name] = item

        # 绑定交互事件
        for widget in _walk_widgets(wrapper):
            if isinstance(widget, tk.Frame) and widget.cget("bg") == "#EEF1F7":
                continue
            widget.bind("<Button-1>", lambda e, n=name: self._select(n), add="+")
            widget.bind("<Double-1>", lambda e, n=name: self._edit_by_name(n), add="+")
            widget.bind("<Button-3>", lambda e, n=name: self._on_row_context(n, e), add="+")
            widget.bind("<Enter>", self._schedule_hover_sync, add="+")
            widget.bind("<Leave>", self._schedule_hover_sync, add="+")

    def _paint_row(self, name, color):
        record = self._rows.get(name)
        if not record:
            return
        for widget in record["bg_widgets"]:
            try:
                if isinstance(widget, IconButton):
                    widget.set_surface(color)
                elif isinstance(widget, ToggleSwitch):
                    widget.set_bg(color)
                else:
                    widget.configure(bg=color)
            except tk.TclError:
                pass

    def _row_color(self, name):
        if name == self.selected_name:
            return COLORS["primary_soft"]
        if name == self._hovered_name:
            return "#F8FAFC"
        return COLORS["surface"]

    def _refresh_row(self, name):
        record = self._rows.get(name)
        if not record:
            return
        record["hover"] = (name == self._hovered_name)
        self._paint_row(name, self._row_color(name))

    def _repaint_rows(self):
        for name in self._rows:
            self._refresh_row(name)

    def _select(self, name):
        if name == self.selected_name or name not in self._rows:
            return
        previous = self.selected_name
        self.selected_name = name
        for target in (previous, name):
            if target:
                self._refresh_row(target)

    def _cancel_hover_sync(self):
        after_id = self._hover_sync_id
        self._hover_sync_id = None
        if not after_id:
            return
        try:
            self.parent_window.after_cancel(after_id)
        except Exception:
            pass

    def _schedule_hover_sync(self, _event=None):
        """合并连续的 Enter/Leave，统一按指针实际位置同步悬停行。

        原生 Tk 控件重绘背景时会额外派发 Enter/Leave 事件，
        若按事件逐个切换悬停行，高亮会在相邻行之间来回跳动产生抖动。
        """
        if self._hover_sync_id is not None:
            return
        try:
            self._hover_sync_id = self.parent_window.after_idle(self._sync_hover_from_pointer)
        except tk.TclError:
            self._hover_sync_id = None

    def _sync_hover_from_pointer(self):
        self._hover_sync_id = None
        if not self._page_alive():
            return
        try:
            x, y = self.parent_window.winfo_pointerxy()
            under = self.parent_window.winfo_containing(x, y)
        except tk.TclError:
            return
        hovered = None
        if under is not None:
            for name in list(self._rows.keys()):
                record = self._rows.get(name)
                if not record:
                    continue
                try:
                    wrapper = record["wrapper"]
                    if not wrapper.winfo_exists():
                        continue
                    left = wrapper.winfo_rootx()
                    top = wrapper.winfo_rooty()
                    if left <= x < left + wrapper.winfo_width() and top <= y < top + wrapper.winfo_height():
                        hovered = name
                        break
                except tk.TclError:
                    continue
        if hovered == self._hovered_name:
            return
        previous = self._hovered_name
        self._hovered_name = hovered
        for target in (previous, hovered):
            if target:
                self._refresh_row(target)

    # ------------------------------------------------------------------
    # 选中项操作
    # ------------------------------------------------------------------
    def _get_selected_proxy_name(self):
        if self.selected_name and self.selected_name in self._row_data:
            return self.selected_name
        return None

    def _edit_by_name(self, name):
        self._select(name)
        self.edit_proxy()

    def _delete_by_name(self, name):
        self._select(name)
        self.delete_proxy()

    def _on_row_toggle(self, name, new_value):
        self._select(name)
        self._apply_toggle(name, new_value)

    def _apply_toggle(self, proxy_name, enabled):
        """将指定代理设置为启用/禁用并热重载"""
        config = load_frpc_toml()
        if not config or not config.get('proxies'):
            self.refresh_proxy_list(force=True)
            messagebox.showerror("错误", self._config_error_text())
            return
        target = None
        for proxy in config['proxies']:
            if str(proxy.get('name', '')) == proxy_name:
                target = proxy
                break
        if not target:
            self.refresh_proxy_list(force=True)
            messagebox.showwarning("提示", f"未找到代理 '{proxy_name}'")
            return

        target['enabled'] = bool(enabled)
        action = '启用' if target['enabled'] else '禁用'
        try:
            result = self._write_config_with_proxies(config)
            self.refresh_proxy_list(force=True)
            if 'error' in result:
                if is_remote_mode():
                    error_msg = f"远程配置{action}失败: {result['error']}"
                else:
                    error_msg = f"本地配置已{action}，但同步到服务失败: {result['error']}\n请检查服务后点击刷新或再次切换。"
                messagebox.showerror("错误", error_msg)
            elif 'reload_error' in result:
                error_msg = f"代理已{action}，但重载失败:\n{result['reload_error']}"
                if result.get('reload_response'):
                    error_msg += f"\n\n详细信息: {result['reload_response']}"
                messagebox.showerror("重载失败", error_msg)
            else:
                if target['enabled']:
                    self._schedule_status_settle_refresh(proxy_name)
                self._notify(f"代理 '{proxy_name}' 已{action}")
        except Exception as e:
            self.refresh_proxy_list(force=True)
            messagebox.showerror("错误", f"{action}失败: {str(e)}")

    def toggle_proxy_enabled(self):
        """切换选中代理的启用状态：关闭后不穿透，配置数据保留"""
        proxy_name = self._get_selected_proxy_name()
        if not proxy_name:
            messagebox.showwarning("提示", "请先选择要切换开关的代理")
            return
        item = self._row_data.get(proxy_name) or {}
        self._apply_toggle(proxy_name, not bool(item.get("enabled", True)))

    def _config_error_text(self):
        """读取配置失败时的提示文案（按管理方式区分）"""
        if is_remote_mode():
            return "无法读取远程配置，请检查与远程实例的连接"
        return "无法读取配置文件"

    def _write_config_with_proxies(self, config):
        """将代理配置写回当前管理目标并触发热重载"""
        if is_remote_mode():
            # 远程模式：读取远端完整配置，仅替换 proxies 后写回并重载
            return update_remote_config_with_proxies(config.get('proxies', []))

        web_username, web_password = get_web_auth_from_json()
        if not web_username or not web_password:
            web_user_from_toml = config.get('web_user', '')
            web_password_from_toml = config.get('web_password', '')
            if web_user_from_toml and web_password_from_toml:
                web_username = web_user_from_toml
                web_password = web_password_from_toml

        generate_frpc_toml_with_proxies(
            config['server_addr'],
            int(config['server_port']),
            config.get('token'),
            config.get('web_addr', '127.0.0.1'),
            int(config.get('web_port', 7400)),
            config.get('log_level', 'info'),
            web_username if web_username else None,
            web_password if web_password else None,
            config.get('proxies', [])
        )

        new_content = read_frpc_toml_content()
        return write_config_file(new_content, auto_reload=True)

    # ------------------------------------------------------------------
    # 状态轮询
    # ------------------------------------------------------------------
    def _is_proxy_status_pending(self, proxy_name):
        status = get_proxy_status() or {}
        if not isinstance(status, dict) or status.get('error'):
            return False
        for proxy_list in status.values():
            if not isinstance(proxy_list, list):
                continue
            for proxy in proxy_list:
                if str(proxy.get('name', '')) != str(proxy_name):
                    continue
                return str(proxy.get('status', '')).strip().lower() in _PENDING_PROXY_STATUSES
        return True

    def _cancel_status_settle_refresh(self):
        after_id = getattr(self, '_status_refresh_after_id', None)
        if not after_id:
            return
        try:
            self.parent_window.after_cancel(after_id)
        except Exception:
            pass
        self._status_refresh_after_id = None

    def _schedule_status_settle_refresh(self, proxy_name, attempts=8, interval_ms=500):
        """启用/重载后状态常短暂为 wait start，延迟轮询直到稳定"""
        self._cancel_status_settle_refresh()

        def poll(remaining):
            self._status_refresh_after_id = None
            if not self._page_alive():
                return
            self.refresh_proxy_list()
            if remaining <= 1:
                return
            if self._is_proxy_status_pending(proxy_name):
                self._status_refresh_after_id = self.parent_window.after(
                    interval_ms,
                    lambda: poll(remaining - 1),
                )

        self._status_refresh_after_id = self.parent_window.after(
            interval_ms,
            lambda: poll(attempts),
        )

    # ------------------------------------------------------------------
    # 右键菜单 / 复制
    # ------------------------------------------------------------------
    def _on_row_context(self, name, event):
        self._select(name)
        item = self._row_data.get(name)
        if not item:
            return
        menu = tk.Menu(
            self.parent_window,
            tearoff=0,
            bg=COLORS["surface"],
            fg=COLORS["text"],
            activebackground=COLORS["primary_soft"],
            activeforeground=COLORS["primary"],
            font=FONT_SMALL,
            bd=0,
            relief="flat",
        )
        menu.add_command(label="编辑代理", command=self.edit_proxy)
        toggle_label = "禁用代理（保留配置）" if item.get("enabled") else "启用代理"
        menu.add_command(label=toggle_label, command=self.toggle_proxy_enabled)
        remote = item.get("remote")
        if remote and remote != "—":
            menu.add_separator()
            menu.add_command(
                label=f"复制远程地址：{remote}",
                command=lambda r=remote: self.copy_to_clipboard(r),
            )
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.parent_window.after(150, menu.destroy)

    def copy_to_clipboard(self, text):
        """复制文本到剪贴板"""
        if sys.platform == 'win32':
            try:
                subprocess.run(
                    ['clip'],
                    input=text.encode('utf-8'),
                    check=True,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                self._notify(f"已复制到剪贴板：{text}")
                return
            except Exception:
                pass
        try:
            self.parent_window.clipboard_clear()
            self.parent_window.clipboard_append(text)
            self.parent_window.update()
            self._notify(f"已复制到剪贴板：{text}")
        except Exception as e:
            messagebox.showerror("错误", f"复制失败: {str(e)}\n\n请手动复制: {text}")

    # ------------------------------------------------------------------
    # 新增 / 编辑 / 删除
    # ------------------------------------------------------------------
    def add_proxy(self):
        """新增代理"""
        self.show_proxy_edit_dialog()

    def edit_proxy(self, event=None):
        """编辑选中的代理"""
        proxy_name = self._get_selected_proxy_name()
        if not proxy_name:
            messagebox.showwarning("提示", "请先选择要编辑的代理")
            return

        config = load_frpc_toml()
        if not config:
            messagebox.showerror("错误", self._config_error_text())
            return

        proxy_data = None
        for proxy in config.get('proxies', []) or []:
            if str(proxy.get('name', '')) == proxy_name:
                proxy_data = proxy
                break
        if not proxy_data:
            messagebox.showwarning("提示", f"未在配置文件中找到代理 '{proxy_name}'")
            return
        self.show_proxy_edit_dialog(proxy_data)

    def delete_proxy(self):
        """删除选中的代理"""
        proxy_name = self._get_selected_proxy_name()
        if not proxy_name:
            messagebox.showwarning("提示", "请先选择要删除的代理")
            return

        remove_from = "远程配置" if is_remote_mode() else "frpc.toml"
        if not messagebox.askyesno("确认删除", f"确定要删除代理 '{proxy_name}' 吗？\n删除后配置将立即从{remove_from} 中移除。"):
            return

        config = load_frpc_toml()
        if not config:
            messagebox.showerror("错误", self._config_error_text())
            return
        if not config.get('proxies'):
            messagebox.showwarning("提示", "没有可删除的代理")
            return

        original_count = len(config['proxies'])
        config['proxies'] = [p for p in config['proxies'] if str(p.get('name', '')) != proxy_name]
        if len(config['proxies']) == original_count:
            messagebox.showwarning("提示", f"未找到代理 '{proxy_name}'")
            return

        try:
            result = self._write_config_with_proxies(config)
            if 'error' in result:
                messagebox.showerror("错误", f"删除代理失败: {result['error']}")
            elif 'reload_error' in result:
                error_msg = f"代理已删除，但重载失败:\n{result['reload_error']}"
                if result.get('reload_response'):
                    error_msg += f"\n\n详细信息: {result['reload_response']}"
                messagebox.showerror("重载失败", error_msg)
                self.refresh_proxy_list(force=True)
            else:
                self.selected_name = None
                self._notify(f"代理 '{proxy_name}' 已删除")
                self.refresh_proxy_list(force=True)
        except Exception as e:
            messagebox.showerror("错误", f"删除代理失败: {str(e)}")

    # ------------------------------------------------------------------
    # 代理编辑对话框
    # ------------------------------------------------------------------
    def show_proxy_edit_dialog(self, proxy_data=None):
        """显示新增/编辑代理对话框"""
        is_edit = proxy_data is not None
        dialog = tk.Toplevel(self.parent_window)
        dialog.title("编辑代理" if is_edit else "新增代理")
        dialog.configure(bg=COLORS["bg"])
        dialog.resizable(False, False)
        dialog.transient(self.parent_window)
        dialog.grab_set()
        dialog.withdraw()
        try:
            apply_window_icon(dialog)
        except Exception:
            pass

        DIALOG_W = 548
        surface = COLORS["surface"]
        outer = tk.Frame(dialog, bg=COLORS["bg"], padx=24, pady=16)
        outer.pack(fill=tk.BOTH, expand=True)

        # 标题
        tk.Label(
            outer,
            text="编辑代理" if is_edit else "新增代理",
            font=(FONT_FAMILY, 16, "bold"),
            bg=COLORS["bg"],
            fg=COLORS["text"],
            anchor="w",
        ).pack(fill=tk.X)
        tk.Label(
            outer,
            text="配置内网服务与公网入口之间的映射关系",
            font=FONT_SMALL,
            bg=COLORS["bg"],
            fg=COLORS["muted"],
            anchor="w",
        ).pack(fill=tk.X, pady=(3, 14))

        form_card = Card(outer, padding=(18, 14), autosize=True, radius=14)
        form_card.pack(fill=tk.X)
        body = form_card.body

        def make_label(parent, text):
            return tk.Label(
                parent,
                text=text,
                font=FONT_SMALL_BOLD,
                bg=surface,
                fg=COLORS["text_secondary"],
                anchor="w",
            )

        def add_field(parent, label, pady=(0, 10), hint=None):
            wrap = tk.Frame(parent, bg=surface)
            wrap.pack(fill=tk.X, pady=pady)
            make_label(wrap, label).pack(anchor=tk.W, pady=(0, 5))
            slot = tk.Frame(wrap, bg=surface)
            slot.pack(fill=tk.X)
            if hint:
                tk.Label(
                    wrap,
                    text=hint,
                    font=FONT_TINY,
                    bg=surface,
                    fg=COLORS["muted"],
                    anchor="w",
                ).pack(anchor=tk.W, pady=(4, 0))
            return slot

        # 全局开关：控制是否显示“子域名”选项
        enable_subdomain = get_config_from_json('enable_subdomain', False)

        # 名称
        name_slot = add_field(body, "代理名称")
        name_entry = RoundedEntry(
            name_slot,
            value=str(proxy_data.get('name', '')) if is_edit else "",
            width=460,
            surface=surface,
            placeholder="例如 webrtc、nas-web",
        )
        name_entry.pack(fill=tk.X)
        if is_edit:
            name_entry.set_state("disabled")

        # 代理类型
        type_wrap = tk.Frame(body, bg=surface)
        type_wrap.pack(fill=tk.X, pady=(0, 10))
        make_label(type_wrap, "代理类型").pack(anchor=tk.W, pady=(0, 5))
        initial_type = (proxy_data.get('type', 'tcp') if is_edit else 'tcp')
        if initial_type not in PROXY_TYPES:
            initial_type = 'tcp'
        type_desc_var = tk.StringVar(value=TYPE_DESC.get(initial_type, ""))
        type_chips = ChipGroup(
            type_wrap,
            PROXY_TYPES,
            value=initial_type,
            surface=surface,
            cols=4,
            height=34,
            gap=8,
        )
        type_chips.pack(fill=tk.X)
        tk.Label(
            type_wrap,
            textvariable=type_desc_var,
            font=FONT_TINY,
            bg=surface,
            fg=COLORS["muted"],
            anchor="w",
        ).pack(fill=tk.X, pady=(7, 0))

        # 本地地址
        local_row = tk.Frame(body, bg=surface)
        local_row.pack(fill=tk.X, pady=(0, 10))
        local_row.grid_columnconfigure(0, weight=1, uniform="local")
        local_row.grid_columnconfigure(1, weight=0, minsize=124)

        ip_col = tk.Frame(local_row, bg=surface)
        ip_col.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        make_label(ip_col, "本地 IP 地址").pack(anchor=tk.W, pady=(0, 5))
        local_ip_entry = RoundedEntry(
            ip_col,
            value=str(proxy_data.get('localIP', '')) if is_edit else "127.0.0.1",
            width=300,
            surface=surface,
        )
        local_ip_entry.pack(fill=tk.X)

        port_col = tk.Frame(local_row, bg=surface)
        port_col.grid(row=0, column=1, sticky="ew")
        make_label(port_col, "本地端口").pack(anchor=tk.W, pady=(0, 5))
        local_port_entry = RoundedEntry(
            port_col,
            value=str(proxy_data.get('localPort', '')) if is_edit else "",
            width=114,
            surface=surface,
            placeholder="8080",
        )
        local_port_entry.pack(fill=tk.X)

        # 动态字段容器
        dyn = tk.Frame(body, bg=surface)
        dyn.pack(fill=tk.X)
        dyn_entries = {}

        # 启用开关
        enabled_row = tk.Frame(body, bg=surface)
        enabled_row.pack(fill=tk.X, pady=(2, 0))
        enabled_text = tk.Frame(enabled_row, bg=surface)
        enabled_text.pack(side=tk.LEFT, fill=tk.X, expand=True)
        tk.Label(
            enabled_text,
            text="启用穿透",
            font=FONT_SMALL_BOLD,
            bg=surface,
            fg=COLORS["text"],
            anchor="w",
        ).pack(anchor=tk.W)
        tk.Label(
            enabled_text,
            text="关闭后保留配置，仅停止当前穿透",
            font=FONT_TINY,
            bg=surface,
            fg=COLORS["muted"],
            anchor="w",
        ).pack(anchor=tk.W, pady=(2, 0))
        enabled_toggle = ToggleSwitch(
            enabled_row,
            value=bool(proxy_data.get('enabled', True)) if is_edit else True,
            surface=surface,
        )
        enabled_toggle.pack(side=tk.RIGHT)

        def resize_dialog():
            outer.update_idletasks()
            need = form_card.body.winfo_reqheight() + 2 * 14
            form_card.configure(height=need)
            outer.update_idletasks()
            height = outer.winfo_reqheight() + 2
            x = (dialog.winfo_screenwidth() - DIALOG_W) // 2
            y = max(20, (dialog.winfo_screenheight() - height) // 2 - 12)
            dialog.geometry(f"{DIALOG_W}x{height}+{x}+{y}")

        def build_dynamic(ptype=None):
            ptype = ptype or type_chips.get()
            for widget in dyn.winfo_children():
                widget.destroy()
            dyn_entries.clear()

            if ptype in ('tcp', 'udp'):
                min_port, max_port = get_port_range()
                slot = add_field(dyn, "远程端口", pady=(0, 10))
                entry = RoundedEntry(
                    slot,
                    value=str(proxy_data['remotePort']) if (is_edit and 'remotePort' in proxy_data) else "",
                    width=460,
                    surface=surface,
                    placeholder=f"服务器公网端口（范围 {min_port}-{max_port}）",
                )
                entry.pack(fill=tk.X)
                dyn_entries['remote_port'] = entry
            elif ptype in ('http', 'https', 'tcpmux'):
                if enable_subdomain:
                    slot = add_field(dyn, "子域名", pady=(0, 10))
                    entry = RoundedEntry(
                        slot,
                        value=str(proxy_data.get('subdomain', '')) if is_edit else "",
                        width=460,
                        surface=surface,
                        placeholder="例如 demo（需服务器已配置子域名）",
                    )
                    entry.pack(fill=tk.X)
                    dyn_entries['subdomain'] = entry
                custom_value = ""
                if is_edit and 'customDomains' in proxy_data:
                    domains = proxy_data['customDomains']
                    if isinstance(domains, list):
                        custom_value = ','.join(str(d) for d in domains)
                    else:
                        custom_value = str(domains)
                label = "自定义域名（多个用英文逗号分隔）"
                slot = add_field(
                    dyn,
                    label,
                    pady=(0, 10),
                    hint="子域名与自定义域名至少填写一项",
                )
                entry = RoundedEntry(
                    slot,
                    value=custom_value,
                    width=460,
                    surface=surface,
                    placeholder="例如 demo.example.com",
                )
                entry.pack(fill=tk.X)
                dyn_entries['custom_domains'] = entry
            else:
                holder = tk.Frame(dyn, bg=surface)
                holder.pack(fill=tk.X, pady=(0, 10))
                icon_label(holder, "info", 14, COLORS["primary"], bg=surface).pack(side=tk.LEFT, anchor="n", pady=(1, 0))
                tk.Label(
                    holder,
                    text=TYPE_DESC.get(ptype, "该类型无需额外端口或域名配置。"),
                    font=FONT_TINY,
                    bg=surface,
                    fg=COLORS["muted"],
                    justify=tk.LEFT,
                    anchor="w",
                    wraplength=420,
                ).pack(side=tk.LEFT, padx=(7, 0))
            resize_dialog()

        def on_type_change(value):
            type_desc_var.set(TYPE_DESC.get(value, ""))
            build_dynamic(value)

        type_chips._command = on_type_change

        # 底部按钮
        footer = tk.Frame(outer, bg=COLORS["bg"])
        footer.pack(fill=tk.X, pady=(16, 0))
        tk.Label(
            footer,
            text="保存后将写入远程配置并热重载" if is_remote_mode() else "保存后将自动写入 frpc.toml 并热重载",
            font=FONT_TINY,
            bg=COLORS["bg"],
            fg=COLORS["muted"],
        ).pack(side=tk.LEFT)

        def save_proxy():
            if is_edit:
                name = str(proxy_data.get('name', '')).strip()
            else:
                name = name_entry.get().strip()
            ptype = type_chips.get()
            enabled = enabled_toggle.get()
            local_ip = local_ip_entry.get().strip()
            local_port = local_port_entry.get().strip()

            if not name:
                messagebox.showerror("错误", "请输入代理名称", parent=dialog)
                return
            if not ptype:
                messagebox.showerror("错误", "请选择代理类型", parent=dialog)
                return
            if not local_ip:
                messagebox.showerror("错误", "请输入本地 IP", parent=dialog)
                return
            if not validate_ip_address(local_ip):
                messagebox.showerror("错误", "本地 IP 格式不正确，请输入有效的 IPv4 地址", parent=dialog)
                return
            if not local_port:
                messagebox.showerror("错误", "请输入本地端口", parent=dialog)
                return
            is_valid, local_port_int = validate_port(local_port, 1, 65535)
            if not is_valid:
                messagebox.showerror("错误", "本地端口必须在 1-65535 之间", parent=dialog)
                return

            new_proxy = {
                'name': name,
                'type': ptype,
                'enabled': enabled,
                'localIP': local_ip,
                'localPort': local_port_int,
            }
            # 编辑时沿用原有代理的额外字段（如 stcp/xtcp 的 secretKey 等），
            # 再按当前表单覆盖/清理受管字段，避免远程管理写回时丢失未知配置
            if is_edit:
                merged_proxy = dict(proxy_data)
                if merged_proxy.get('annotations'):
                    new_proxy['annotations'] = merged_proxy.pop('annotations')
                merged_proxy.update(new_proxy)
                for stale_key in ('remotePort', 'subdomain', 'customDomains'):
                    merged_proxy.pop(stale_key, None)
                new_proxy = merged_proxy

            if ptype in ['tcp', 'udp']:
                remote_entry = dyn_entries.get('remote_port')
                remote_port = remote_entry.get().strip() if remote_entry is not None else ""
                if not remote_port:
                    messagebox.showerror("错误", "请输入远程端口", parent=dialog)
                    return
                min_port, max_port = get_port_range()
                is_valid, remote_port_int = validate_port(remote_port, min_port, max_port)
                if not is_valid:
                    messagebox.showerror(
                        "错误",
                        f"远程端口必须在 {min_port}-{max_port} 之间（服务器端口范围）",
                        parent=dialog,
                    )
                    return
                new_proxy['remotePort'] = remote_port_int

            elif ptype in ['http', 'https', 'tcpmux']:
                sub_entry = dyn_entries.get('subdomain')
                custom_entry = dyn_entries.get('custom_domains')
                custom_domains = custom_entry.get().strip() if custom_entry is not None else ""
                existing_subdomain = proxy_data.get('subdomain', '').strip() if is_edit else ""

                if enable_subdomain:
                    subdomain = sub_entry.get().strip() if sub_entry is not None else ""
                else:
                    subdomain = existing_subdomain if not custom_domains else ""

                if not subdomain and not custom_domains:
                    if enable_subdomain:
                        messagebox.showerror("错误", "请输入子域名或自定义域名（至少填写一个）", parent=dialog)
                    else:
                        messagebox.showerror("错误", "请输入自定义域名（至少填写一个）", parent=dialog)
                    return

                if subdomain:
                    new_proxy['subdomain'] = subdomain
                if custom_domains:
                    domains_list = [d.strip() for d in custom_domains.split(',') if d.strip()]
                    if domains_list:
                        new_proxy['customDomains'] = domains_list

            if is_edit and proxy_data.get('annotations'):
                new_proxy['annotations'] = proxy_data['annotations']

            config = load_frpc_toml()
            if not config:
                messagebox.showerror("错误", self._config_error_text(), parent=dialog)
                dialog.destroy()
                return

            if 'proxies' not in config:
                config['proxies'] = []

            if is_edit:
                old_name = str(proxy_data.get('name', ''))
                config['proxies'] = [p for p in config['proxies'] if str(p.get('name', '')) != old_name]

            if any(str(p.get('name', '')) == name for p in config['proxies']):
                messagebox.showerror("错误", f"代理名称 '{name}' 已存在", parent=dialog)
                return

            config['proxies'].append(new_proxy)

            try:
                result = self._write_config_with_proxies(config)
                if 'error' in result:
                    messagebox.showerror("错误", f"写入配置失败: {result['error']}", parent=dialog)
                elif 'reload_error' in result:
                    error_msg = f"配置已保存，但重载失败:\n{result['reload_error']}"
                    if result.get('reload_response'):
                        error_msg += f"\n\n详细信息: {result['reload_response']}"
                    messagebox.showerror("重载失败", error_msg, parent=dialog)
                    dialog.destroy()
                    self.selected_name = name
                    self.refresh_proxy_list(force=True)
                else:
                    action = "更新" if is_edit else "保存"
                    dialog.destroy()
                    self.selected_name = name
                    self.refresh_proxy_list(force=True)
                    self._notify(result.get('message', f'代理配置已{action}并重载'))
                    if enabled:
                        self._schedule_status_settle_refresh(name)
            except Exception as e:
                messagebox.showerror("错误", f"保存配置失败: {str(e)}", parent=dialog)

        Button(
            footer,
            text="保存",
            icon="check",
            style="primary",
            size="md",
            width=96,
            surface=COLORS["bg"],
            command=save_proxy,
        ).pack(side=tk.RIGHT)
        Button(
            footer,
            text="取消",
            style="secondary",
            size="md",
            width=86,
            surface=COLORS["bg"],
            command=dialog.destroy,
        ).pack(side=tk.RIGHT, padx=(0, 8))

        dialog.bind("<Escape>", lambda _e: dialog.destroy())

        build_dynamic(initial_type)
        resize_dialog()
        dialog.deiconify()
        dialog.lift()
        if not is_edit:
            dialog.after(60, name_entry.focus_set_entry)
        dialog.focus_set()
