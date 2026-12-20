import os
import json
import threading
import tkinter as tk
from tkinter import messagebox, ttk, filedialog

try:
    import tomllib
except ImportError:
    import tomli as tomllib

from .config_api import (
    MANAGE_MODE_LOCAL,
    MANAGE_MODE_REMOTE,
    fetch_config_content,
    get_remote_settings,
    is_remote_mode,
    test_remote_connection,
)
from .downloader import detect_windows_arch, download_frpc, fetch_releases
from .theme import (
    COLORS,
    FONT_BODY,
    FONT_FAMILY,
    FONT_SECTION,
    FONT_SMALL,
    FONT_SMALL_BOLD,
    FONT_TINY,
    FONT_TINY_BOLD,
    TONES,
    apply_theme,
)
from .widgets import (
    Button,
    Card,
    Pill,
    ProgressBar,
    RoundedEntry,
    Segmented,
    ToggleSwitch,
    icon_label,
    logo_photo,
    reset_caches,
)
from .util import (
    FRPC_CONFIG_JSON,
    FRPC_TOML_DISPLAY,
    FRPC_TOML_FILE,
    LOG_FILE_TOML,
    apply_window_icon,
    ensure_config_dir,
    ensure_log_dir,
    migrate_legacy_config_files,
    migrate_log_path_in_frpc_toml,
    validate_ip_address,
    validate_remote_host,
    validate_server_address,
    validate_port,
    center_window,
)


def check_frpc_config():
    """检测配置是否可用：本机模式需存在 frpc.toml，远程模式需已填写目标地址"""
    migrate_legacy_config_files()
    if is_remote_mode():
        remote = get_remote_settings()
        return bool(remote['host'] and remote['port'])
    return os.path.exists(FRPC_TOML_FILE)


def get_frpc_exe_path():
    """获取保存的 frpc.exe 路径（从 frpc_config.json 读取）"""
    return get_config_from_json('frpc_exe_path', '')


def save_frpc_exe_path(path):
    """保存 frpc.exe 路径"""
    config_file = FRPC_CONFIG_JSON
    ensure_config_dir()
    config = {}
    if os.path.exists(config_file):
        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)
        except:
            pass
    
    config['frpc_exe_path'] = path
    
    with open(config_file, 'w', encoding='utf-8') as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def get_port_range():
    """获取保存的端口范围配置（从 frpc_config.json 读取）"""
    min_port = get_config_from_json('port_range_min', 1)
    max_port = get_config_from_json('port_range_max', 65535)
    return min_port, max_port


def save_port_range(min_port, max_port):
    """保存端口范围配置"""
    config_file = FRPC_CONFIG_JSON
    ensure_config_dir()
    config = {}
    if os.path.exists(config_file):
        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)
        except:
            pass
    
    config['port_range_min'] = min_port
    config['port_range_max'] = max_port
    
    with open(config_file, 'w', encoding='utf-8') as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def save_web_auth(username, password):
    """保存 Web 服务认证信息到 frpc_config.json"""
    config_file = FRPC_CONFIG_JSON
    ensure_config_dir()
    config = {}
    if os.path.exists(config_file):
        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)
        except:
            pass
    
    config['web_username'] = username if username else ''
    config['web_password'] = password if password else ''
    
    with open(config_file, 'w', encoding='utf-8') as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def get_web_auth_from_json():
    """从 frpc_config.json 获取 Web 服务认证信息"""
    config_file = FRPC_CONFIG_JSON
    if os.path.exists(config_file):
        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)
                username = config.get('web_username', '')
                password = config.get('web_password', '')
                if username and password:
                    return username, password
        except:
            pass
    return '', ''


def save_all_config_to_json(
    server_addr=None,
    server_port=None,
    token=None,
    web_addr=None,
    web_port=None,
    web_username=None,
    web_password=None,
    log_level=None,
    frpc_exe_path=None,
    port_range_min=None,
    port_range_max=None,
    enable_subdomain=None,
    manage_mode=None,
    remote_host=None,
    remote_port=None,
    remote_user=None,
    remote_password=None,
):
    """保存所有配置到 frpc_config.json"""
    config_file = FRPC_CONFIG_JSON
    ensure_config_dir()
    config = {}
    if os.path.exists(config_file):
        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)
        except:
            pass
    
    # 只更新提供的配置项
    if server_addr is not None:
        config['server_addr'] = server_addr
    if server_port is not None:
        config['server_port'] = server_port
    if token is not None:
        config['token'] = token
    if web_addr is not None:
        config['web_addr'] = web_addr
    if web_port is not None:
        config['web_port'] = web_port
    if web_username is not None:
        config['web_username'] = web_username
    if web_password is not None:
        config['web_password'] = web_password
    if log_level is not None:
        config['log_level'] = log_level
    if frpc_exe_path is not None:
        config['frpc_exe_path'] = frpc_exe_path
    if port_range_min is not None:
        config['port_range_min'] = port_range_min
    if port_range_max is not None:
        config['port_range_max'] = port_range_max
    if enable_subdomain is not None:
        config['enable_subdomain'] = enable_subdomain
    if manage_mode is not None:
        config['manage_mode'] = MANAGE_MODE_REMOTE if manage_mode == MANAGE_MODE_REMOTE else MANAGE_MODE_LOCAL
    if remote_host is not None:
        config['remote_host'] = remote_host
    if remote_port is not None:
        config['remote_port'] = remote_port
    if remote_user is not None:
        config['remote_user'] = remote_user
    if remote_password is not None:
        config['remote_password'] = remote_password

    with open(config_file, 'w', encoding='utf-8') as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def get_config_from_json(key, default=None):
    """从 frpc_config.json 获取指定配置项"""
    config_file = FRPC_CONFIG_JSON
    if os.path.exists(config_file):
        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)
                return config.get(key, default)
        except:
            pass
    return default


def get_web_auth():
    """从 frpc.toml 获取 Web 服务认证信息"""
    config = load_frpc_toml()
    if config:
        username = config.get('web_user', '')
        password = config.get('web_password', '')
        return username, password
    return '', ''


def _normalize_proxy(raw_proxy):
    """将 TOML 解析出的代理条目转换为应用内部格式（保留未知字段以便远程写回）"""
    if not isinstance(raw_proxy, dict):
        return None

    proxy = {str(k): v for k, v in raw_proxy.items()}
    # 缺省视为启用，保证旧配置也能正确显示开关状态
    proxy['enabled'] = bool(raw_proxy.get('enabled', True))
    if 'localPort' in raw_proxy:
        try:
            proxy['localPort'] = int(raw_proxy['localPort'])
        except (TypeError, ValueError):
            pass
    if 'remotePort' in raw_proxy:
        try:
            proxy['remotePort'] = int(raw_proxy['remotePort'])
        except (TypeError, ValueError):
            pass
    if 'customDomains' in raw_proxy:
        domains = raw_proxy['customDomains']
        if isinstance(domains, (list, tuple)):
            proxy['customDomains'] = list(domains)
        else:
            proxy['customDomains'] = [domains]
    annotations = raw_proxy.get('annotations')
    if isinstance(annotations, dict) and annotations:
        proxy['annotations'] = {str(k): str(v) for k, v in annotations.items()}
    if proxy.get('name') and proxy.get('type'):
        return proxy
    return None


def _build_config_dict(data):
    """将 tomllib 解析出的字典转换为应用内部配置结构"""
    if not isinstance(data, dict):
        return None

    config = {}
    if data.get('serverAddr') is not None:
        config['server_addr'] = str(data['serverAddr'])
    if data.get('serverPort') is not None:
        config['server_port'] = str(data['serverPort'])

    auth = data.get('auth')
    if isinstance(auth, dict) and auth.get('token'):
        config['token'] = auth['token']

    web_server = data.get('webServer')
    if isinstance(web_server, dict):
        if web_server.get('addr') is not None:
            config['web_addr'] = str(web_server['addr'])
        if web_server.get('port') is not None:
            config['web_port'] = str(web_server['port'])
        if web_server.get('user'):
            config['web_user'] = web_server['user']
        if web_server.get('password'):
            config['web_password'] = web_server['password']

    log_config = data.get('log')
    if isinstance(log_config, dict):
        if log_config.get('to'):
            config['log_to'] = log_config['to']
        if log_config.get('level'):
            config['log_level'] = log_config['level']

    proxies = []
    for raw_proxy in data.get('proxies', []) or []:
        proxy = _normalize_proxy(raw_proxy)
        if proxy:
            proxies.append(proxy)

    if proxies:
        config['proxies'] = proxies

    return config


def parse_frpc_toml_content(content):
    """解析 TOML 文本为应用内部配置结构，失败返回 None"""
    if not content:
        return None
    try:
        data = tomllib.loads(content)
    except Exception:
        return None
    return _build_config_dict(data)


def load_local_frpc_toml():
    """仅加载本地 configs/frpc.toml（不访问远程管理接口）"""
    if not os.path.exists(FRPC_TOML_FILE):
        return None

    try:
        with open(FRPC_TOML_FILE, 'rb') as f:
            data = tomllib.load(f)
    except Exception:
        return None
    return _build_config_dict(data)


def load_frpc_toml():
    """加载并解析 frpc.toml：本机模式读取本地文件，远程模式从管理接口读取"""
    if is_remote_mode():
        content, _error = fetch_config_content()
        if not content:
            return None
        return parse_frpc_toml_content(content)
    return load_local_frpc_toml()


def generate_frpc_toml(server_addr, server_port, token=None, web_addr="127.0.0.1", web_port=7400, log_level="info", web_user=None, web_password=None):
    """
    根据用户输入生成 frpc.toml 基础配置文件
    只生成基础配置，保留现有的代理配置
    
    参数:
        server_addr: 服务器地址
        server_port: 服务器端口
        token: 认证 token（可选）
        web_addr: Web 服务地址
        web_port: Web 服务端口
        log_level: 日志级别
        web_user: Web 服务用户名（可选）
        web_password: Web 服务密码（可选）
    """
    # 读取现有配置文件，提取代理配置部分
    existing_proxies_content = ""
    if os.path.exists(FRPC_TOML_FILE):
        try:
            with open(FRPC_TOML_FILE, 'r', encoding='utf-8') as f:
                existing_content = f.read()
            
            # 查找第一个 [[proxies]] 的位置
            proxy_start = existing_content.find('[[proxies]]')
            if proxy_start != -1:
                # 保留代理配置部分
                existing_proxies_content = '\n' + existing_content[proxy_start:].strip()
        except:
            pass
    
    # 生成基础配置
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
    
    # 添加 Web 服务用户名和密码（如果提供）
    if web_user and web_password:
        config_content += f'webServer.user = "{web_user}"\n'
        config_content += f'webServer.password = "{web_password}"\n'
    
    config_content += f'''
# 日志配置
log.to = "{LOG_FILE_TOML}"
log.level = "{log_level}"
'''
    
    # 追加现有的代理配置
    if existing_proxies_content:
        config_content += existing_proxies_content
    
    ensure_config_dir()
    ensure_log_dir()
    with open(FRPC_TOML_FILE, 'w', encoding='utf-8') as f:
        f.write(config_content)
    
    return True


def _add_field_label(parent, text):
    return tk.Label(
        parent,
        text=text,
        font=FONT_SMALL_BOLD,
        bg=COLORS["surface"],
        fg=COLORS["text_secondary"],
        anchor="w",
    )


def _add_section_title(parent, title, hint=None):
    tk.Label(
        parent,
        text=title,
        font=FONT_SECTION,
        bg=COLORS["surface"],
        fg=COLORS["text"],
        anchor="w",
    ).pack(fill=tk.X)
    if hint:
        tk.Label(
            parent,
            text=hint,
            font=FONT_TINY,
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            anchor="w",
        ).pack(fill=tk.X, pady=(3, 0))


def show_settings_window(parent=None, on_saved=None, toast_callback=None):
    """
    显示设置窗口

    参数:
        parent: 父窗口，如果提供则作为 Toplevel 窗口打开，否则作为独立窗口
        on_saved: 保存成功后的回调
        toast_callback: 主窗口的 Toast 提示回调

    返回:
        bool: 如果用户保存了配置返回 True，如果取消或关闭窗口返回 False
    """
    standalone = parent is None
    if parent:
        root = tk.Toplevel(parent)
        root.transient(parent)
        root.grab_set()
        root.withdraw()
    else:
        root = tk.Tk()
        root.withdraw()
        reset_caches()

    apply_theme(root)
    apply_window_icon(root)
    root.title("FRPC Desktop · 初始配置" if standalone else "FRPC Desktop · 配置设置")
    root.resizable(False, False)
    root.configure(bg=COLORS["bg"])

    WIN_W, WIN_H = 860, 690
    surface = COLORS["surface"]
    bg = COLORS["bg"]

    config_saved = [False]
    # 设置窗口只需要本地配置作为默认值，避免远程模式打开窗口时阻塞在网络请求上
    existing_config = load_local_frpc_toml()
    remote_init = get_remote_settings()
    initial_remote_mode = is_remote_mode()

    def ui_call(fn):
        """从后台线程投递 UI 回调；窗口已关闭时忽略"""
        def runner():
            try:
                if parent is not None:
                    if parent.winfo_exists() and root.winfo_exists():
                        fn()
                elif root.winfo_exists():
                    fn()
            except tk.TclError:
                pass
        try:
            root.after(0, runner)
        except Exception:
            # 窗口已关闭或事件循环已退出时忽略后台线程回调
            pass

    outer = tk.Frame(root, bg=bg)
    outer.pack(fill=tk.BOTH, expand=True)

    # ---------------- 顶部标题 ----------------
    header = tk.Frame(outer, bg=bg)
    header.pack(fill=tk.X, padx=28, pady=(20, 0))

    logo = tk.Label(header, image=logo_photo(40), bg=bg, bd=0)
    logo.image = logo_photo(40)
    logo.pack(side=tk.LEFT)

    title_box = tk.Frame(header, bg=bg)
    title_box.pack(side=tk.LEFT, padx=(11, 0))
    tk.Label(
        title_box,
        text="首次配置" if standalone else "配置设置",
        font=(FONT_FAMILY, 16, "bold"),
        bg=bg,
        fg=COLORS["text"],
        anchor="w",
    ).pack(anchor=tk.W)
    tk.Label(
        title_box,
        text="配置本机运行环境，或连接局域网内其他设备的 FRPC 管理面板",
        font=FONT_SMALL,
        bg=bg,
        fg=COLORS["muted"],
        anchor="w",
    ).pack(anchor=tk.W, pady=(2, 0))

    Pill(
        header,
        text=FRPC_TOML_DISPLAY,
        fg=COLORS["primary"],
        bg=COLORS["primary_soft"],
        surface=bg,
        font=FONT_TINY_BOLD,
        height=22,
        padx=9,
    ).pack(side=tk.RIGHT, pady=(6, 0))

    # ---------------- 标签页 ----------------
    tabs_row = tk.Frame(outer, bg=bg)
    tabs_row.pack(fill=tk.X, padx=28, pady=(14, 0))
    tab_control = Segmented(
        tabs_row,
        ["连接方式", "服务器", "客户端"],
        index=0,
        surface=bg,
        height=36,
        min_item=104,
        command=lambda idx: switch_tab(idx),
    )
    tab_control.pack(side=tk.LEFT)

    # ---------------- 底部操作栏 ----------------
    footer = tk.Frame(outer, bg=bg)
    footer.pack(side=tk.BOTTOM, fill=tk.X, padx=28, pady=(10, 16))
    tk.Label(
        footer,
        text="配置将写入 configs/frpc_config.json（本机模式同时写入 configs/frpc.toml）",
        font=FONT_TINY,
        bg=bg,
        fg=COLORS["muted"],
    ).pack(side=tk.LEFT)

    container = tk.Frame(outer, bg=bg)
    container.pack(fill=tk.BOTH, expand=True, padx=28, pady=(14, 0))

    conn_tab = tk.Frame(container, bg=bg)
    server_tab = tk.Frame(container, bg=bg)
    client_tab = tk.Frame(container, bg=bg)

    # ================= 连接方式页 =================
    conn_tab.grid_columnconfigure(0, weight=1)

    # --- 卡片 1：运行模式 ---
    mode_card = Card(conn_tab, padding=(18, 14), autosize=True)
    mode_card.pack(fill=tk.X)
    mode_body = mode_card.body
    _add_section_title(
        mode_body,
        "运行模式",
        hint="两种模式互不影响：本机运行沿用原有配置，局域网管理可随时切换",
    )

    mode_row = tk.Frame(mode_body, bg=surface)
    mode_row.pack(fill=tk.X, pady=(12, 0))
    mode_control = Segmented(
        mode_row,
        ["本机运行", "局域网管理"],
        index=1 if initial_remote_mode else 0,
        surface=surface,
        height=36,
        min_item=132,
        command=lambda _idx: apply_mode_view(),
    )
    mode_control.pack(side=tk.LEFT)

    mode_desc_var = tk.StringVar(value="")
    tk.Label(
        mode_row,
        textvariable=mode_desc_var,
        font=FONT_TINY,
        bg=surface,
        fg=COLORS["muted"],
        anchor="w",
        justify=tk.LEFT,
        wraplength=430,
    ).pack(side=tk.LEFT, padx=(16, 0), fill=tk.X, expand=True)

    # --- 卡片 2：模式对应的详细配置 ---
    mode_panel_card = Card(conn_tab, padding=(18, 14), autosize=True)
    mode_panel_card.pack(fill=tk.X, pady=(12, 0))
    panel_body = mode_panel_card.body

    # 本机运行面板
    local_panel = tk.Frame(panel_body, bg=surface)
    _add_section_title(
        local_panel,
        "本机运行",
        hint="由本机 frpc.exe 发起内网穿透，并在本机提供管理面板",
    )
    local_notes = (
        "启动服务时会调用本机 frpc.exe 并加载 configs/frpc.toml。",
        "要让内网其他设备连接管理本机：把「服务器 → 管理面板」的监听地址改为 0.0.0.0（或本机内网 IP），按需设置访问用户名与密码，并在防火墙放行该端口。",
    )
    for note in local_notes:
        row = tk.Frame(local_panel, bg=surface)
        row.pack(fill=tk.X, pady=(8, 0))
        icon_label(row, "check", 14, COLORS["success_bright"], bg=surface).pack(side=tk.LEFT, anchor="n", pady=(2, 0))
        tk.Label(
            row,
            text=note,
            font=FONT_SMALL,
            bg=surface,
            fg=COLORS["text_secondary"],
            justify=tk.LEFT,
            anchor="w",
            wraplength=680,
        ).pack(side=tk.LEFT, padx=(7, 0), fill=tk.X)

    local_actions = tk.Frame(local_panel, bg=surface)
    local_actions.pack(fill=tk.X, pady=(12, 0))

    def listen_all_interfaces():
        """把管理面板监听地址设为 0.0.0.0 并跳到服务器页"""
        web_ip_entry.set("0.0.0.0")
        tab_control.set(1)
        switch_tab(1)
        messagebox.showinfo(
            "提示",
            "已将管理面板监听地址设为 0.0.0.0，请确认端口与访问凭证后点击「保存」。",
            parent=root,
        )

    def goto_web_panel():
        tab_control.set(1)
        switch_tab(1)

    Button(
        local_actions,
        text="监听地址设为 0.0.0.0（允许内网连接）",
        icon="globe",
        style="soft",
        size="md",
        surface=surface,
        command=listen_all_interfaces,
    ).pack(side=tk.LEFT)
    Button(
        local_actions,
        text="配置管理面板",
        icon="sliders",
        style="secondary",
        size="md",
        surface=surface,
        command=goto_web_panel,
    ).pack(side=tk.LEFT, padx=(8, 0))

    # 局域网管理面板
    remote_panel = tk.Frame(panel_body, bg=surface)
    _add_section_title(
        remote_panel,
        "局域网管理",
        hint="连接到内网其他设备上运行的 frpc 管理面板（webServer），远程查看状态并管理代理规则",
    )

    remote_row = tk.Frame(remote_panel, bg=surface)
    remote_row.pack(fill=tk.X, pady=(10, 0))
    remote_row.grid_columnconfigure(0, weight=1)
    remote_row.grid_columnconfigure(1, weight=0, minsize=150)

    r_host_col = tk.Frame(remote_row, bg=surface)
    r_host_col.grid(row=0, column=0, sticky="ew", padx=(0, 12))
    _add_field_label(r_host_col, "目标地址（IP 或主机名）").pack(anchor=tk.W, pady=(0, 5))
    remote_host_entry = RoundedEntry(
        r_host_col,
        width=360,
        surface=surface,
        placeholder="例如 192.168.1.100",
    )
    remote_host_entry.pack(fill=tk.X)
    if remote_init['host']:
        remote_host_entry.set(remote_init['host'])

    r_port_col = tk.Frame(remote_row, bg=surface)
    r_port_col.grid(row=0, column=1, sticky="ew")
    _add_field_label(r_port_col, "管理端口").pack(anchor=tk.W, pady=(0, 5))
    remote_port_entry = RoundedEntry(r_port_col, width=140, surface=surface, placeholder="7400")
    remote_port_entry.pack(fill=tk.X)
    remote_port_entry.set(str(remote_init['port']))

    remote_auth_row = tk.Frame(remote_panel, bg=surface)
    remote_auth_row.pack(fill=tk.X, pady=(10, 0))
    remote_auth_row.grid_columnconfigure(0, weight=1, uniform="rauth")
    remote_auth_row.grid_columnconfigure(1, weight=1, uniform="rauth")

    r_user_col = tk.Frame(remote_auth_row, bg=surface)
    r_user_col.grid(row=0, column=0, sticky="ew", padx=(0, 7))
    _add_field_label(r_user_col, "访问用户名（可选）").pack(anchor=tk.W, pady=(0, 5))
    remote_user_entry = RoundedEntry(r_user_col, width=240, surface=surface, placeholder="未启用认证可留空")
    remote_user_entry.pack(fill=tk.X)
    if remote_init['user']:
        remote_user_entry.set(remote_init['user'])

    r_pass_col = tk.Frame(remote_auth_row, bg=surface)
    r_pass_col.grid(row=0, column=1, sticky="ew", padx=(7, 0))
    _add_field_label(r_pass_col, "访问密码（可选）").pack(anchor=tk.W, pady=(0, 5))
    remote_password_entry = RoundedEntry(r_pass_col, width=240, surface=surface, password=True)
    remote_password_entry.pack(fill=tk.X)
    if remote_init['password']:
        remote_password_entry.set(remote_init['password'])

    remote_test_row = tk.Frame(remote_panel, bg=surface)
    remote_test_row.pack(fill=tk.X, pady=(12, 0))
    test_btn = Button(
        remote_test_row,
        text="测试连接",
        icon="zap",
        style="soft",
        size="md",
        surface=surface,
        command=None,
    )
    test_btn.pack(side=tk.LEFT)

    remote_test_var = tk.StringVar(value="尚未测试连接")
    remote_test_label = tk.Label(
        remote_test_row,
        textvariable=remote_test_var,
        font=FONT_TINY,
        bg=surface,
        fg=COLORS["muted"],
        anchor="w",
        justify=tk.LEFT,
        wraplength=560,
    )
    remote_test_label.pack(side=tk.LEFT, padx=(10, 0), fill=tk.X, expand=True)

    def set_remote_test_status(text, tone="muted"):
        remote_test_var.set(text)
        try:
            remote_test_label.config(fg=TONES.get(tone, TONES["muted"])["fg"])
        except tk.TclError:
            pass

    def start_remote_test():
        host = remote_host_entry.get().strip()
        port_text = remote_port_entry.get().strip()
        user = remote_user_entry.get().strip()
        password = remote_password_entry.get().strip()

        if not host:
            set_remote_test_status("请输入目标地址", "danger")
            return
        if not validate_remote_host(host):
            set_remote_test_status("目标地址格式不正确，请输入有效的 IP 或主机名", "danger")
            return
        if not port_text:
            set_remote_test_status("请输入管理端口", "danger")
            return
        is_valid, port_int = validate_port(port_text, 1, 65535)
        if not is_valid:
            set_remote_test_status("管理端口必须在 1-65535 之间", "danger")
            return
        if bool(user) != bool(password):
            set_remote_test_status("用户名与密码需要同时填写，或同时留空", "danger")
            return

        test_btn.config(state=tk.DISABLED)
        set_remote_test_status(f"正在连接 {host}:{port_int} ...", "primary")

        def worker():
            result = test_remote_connection(host, port_int, user, password)

            def done():
                test_btn.config(state=tk.NORMAL)
                set_remote_test_status(
                    result.get("message", "未知结果"),
                    "success" if result.get("ok") else "danger",
                )

            ui_call(done)

        threading.Thread(target=worker, daemon=True).start()

    test_btn.configure(command=start_remote_test)

    remote_hint_row = tk.Frame(remote_panel, bg=surface)
    remote_hint_row.pack(fill=tk.X, pady=(12, 0))
    icon_label(remote_hint_row, "info", 14, COLORS["primary"], bg=surface).pack(side=tk.LEFT, anchor="n", pady=(1, 0))
    tk.Label(
        remote_hint_row,
        text=(
            "目标设备的 frpc.toml 需启用管理面板并允许内网访问，例如：\n"
            "webServer.addr = \"0.0.0.0\"    webServer.port = 7400\n"
            "webServer.user = \"admin\"       webServer.password = \"******\"（可选，同时填写才生效）"
        ),
        font=FONT_TINY,
        bg=surface,
        fg=COLORS["muted"],
        justify=tk.LEFT,
        anchor="w",
    ).pack(side=tk.LEFT, padx=(7, 0), fill=tk.X)

    def apply_mode_view():
        """根据当前模式切换提示与面板"""
        is_remote = mode_control.get() == 1
        if is_remote:
            mode_desc_var.set("连接内网中其他设备上运行的 frpc 管理面板，远程查看状态并管理代理，无需本机 frpc.exe。")
            local_panel.pack_forget()
            remote_panel.pack(fill=tk.X)
        else:
            mode_desc_var.set("在本机下载或选择 frpc.exe 并启动内网穿透服务，使用本机配置（原有模式）。")
            remote_panel.pack_forget()
            local_panel.pack(fill=tk.X)

    apply_mode_view()

    # ================= 服务器页 =================
    server_tab.grid_columnconfigure(0, weight=1, uniform="srvcol")
    server_tab.grid_columnconfigure(1, weight=1, uniform="srvcol")
    server_tab.grid_rowconfigure(0, weight=1)
    left_col = tk.Frame(server_tab, bg=bg)
    left_col.grid(row=0, column=0, sticky="new", padx=(0, 7))
    right_col = tk.Frame(server_tab, bg=bg)
    right_col.grid(row=0, column=1, sticky="new", padx=(7, 0))

    # --- 卡片 1：服务器连接 ---
    c1 = Card(left_col, padding=(18, 14), autosize=True)
    c1.pack(fill=tk.X)
    b1 = c1.body
    _add_section_title(b1, "服务器连接")

    addr_wrap = tk.Frame(b1, bg=surface)
    addr_wrap.pack(fill=tk.X, pady=(8, 0))
    _add_field_label(addr_wrap, "服务器地址").pack(anchor=tk.W, pady=(0, 5))
    server_ip_entry = RoundedEntry(addr_wrap, width=340, surface=surface, placeholder="服务器 IP 或域名")
    server_ip_entry.pack(fill=tk.X)
    server_ip_from_json = get_config_from_json('server_addr')
    if server_ip_from_json:
        server_ip_entry.set(server_ip_from_json)
    elif existing_config and 'server_addr' in existing_config:
        server_ip_entry.set(existing_config['server_addr'])

    row_srv = tk.Frame(b1, bg=surface)
    row_srv.pack(fill=tk.X, pady=(10, 0))
    row_srv.grid_columnconfigure(0, weight=0, minsize=148)
    row_srv.grid_columnconfigure(1, weight=1)

    port_col = tk.Frame(row_srv, bg=surface)
    port_col.grid(row=0, column=0, sticky="ew", padx=(0, 12))
    _add_field_label(port_col, "服务器端口").pack(anchor=tk.W, pady=(0, 5))
    server_port_entry = RoundedEntry(port_col, width=130, surface=surface)
    server_port_entry.pack(fill=tk.X)
    server_port_from_json = get_config_from_json('server_port')
    if server_port_from_json:
        server_port_entry.set(str(server_port_from_json))
    elif existing_config and 'server_port' in existing_config:
        server_port_entry.set(str(existing_config['server_port']))
    else:
        server_port_entry.set("7000")

    log_col = tk.Frame(row_srv, bg=surface)
    log_col.grid(row=0, column=1, sticky="ew")
    _add_field_label(log_col, "日志等级").pack(anchor=tk.W, pady=(0, 5))
    log_level_combo = ttk.Combobox(
        log_col,
        width=12,
        state="readonly",
        font=FONT_BODY,
        style="TCombobox",
    )
    log_level_combo['values'] = ('trace', 'debug', 'info', 'warn', 'error')
    log_level_from_json = get_config_from_json('log_level')
    if log_level_from_json:
        log_level_combo.set(log_level_from_json)
    elif existing_config and 'log_level' in existing_config:
        log_level_combo.set(existing_config['log_level'])
    else:
        log_level_combo.set('info')
    log_level_combo.pack(anchor=tk.W, ipady=2)

    token_wrap = tk.Frame(b1, bg=surface)
    token_wrap.pack(fill=tk.X, pady=(10, 0))
    _add_field_label(token_wrap, "访问令牌（可选）").pack(anchor=tk.W, pady=(0, 5))
    token_entry = RoundedEntry(token_wrap, width=340, surface=surface, password=True)
    token_entry.pack(fill=tk.X)
    token_from_json = get_config_from_json('token')
    if token_from_json:
        token_entry.set(token_from_json)
    elif existing_config and 'token' in existing_config:
        token_entry.set(existing_config['token'])

    # --- 卡片 2：管理面板 ---
    c2 = Card(right_col, padding=(18, 14), autosize=True)
    c2.pack(fill=tk.X)
    b2 = c2.body
    _add_section_title(b2, "管理面板", hint="frpc 本地 Web 服务，可被其他客户端远程管理（认证可选）")

    web_ip_wrap = tk.Frame(b2, bg=surface)
    web_ip_wrap.pack(fill=tk.X, pady=(8, 0))
    _add_field_label(web_ip_wrap, "监听地址").pack(anchor=tk.W, pady=(0, 5))
    web_ip_entry = RoundedEntry(web_ip_wrap, width=340, surface=surface)
    web_ip_entry.pack(fill=tk.X)
    web_ip_from_json = get_config_from_json('web_addr')
    if web_ip_from_json:
        web_ip_entry.set(web_ip_from_json)
    elif existing_config and 'web_addr' in existing_config:
        web_ip_entry.set(existing_config['web_addr'])
    else:
        web_ip_entry.set("127.0.0.1")

    row_web = tk.Frame(b2, bg=surface)
    row_web.pack(fill=tk.X, pady=(10, 0))
    row_web.grid_columnconfigure(0, weight=0, minsize=118)
    row_web.grid_columnconfigure(1, weight=1)

    web_port_col = tk.Frame(row_web, bg=surface)
    web_port_col.grid(row=0, column=0, sticky="ew", padx=(0, 10))
    _add_field_label(web_port_col, "监听端口").pack(anchor=tk.W, pady=(0, 5))
    web_port_entry = RoundedEntry(web_port_col, width=100, surface=surface)
    web_port_entry.pack(fill=tk.X)
    web_port_from_json = get_config_from_json('web_port')
    if web_port_from_json:
        web_port_entry.set(str(web_port_from_json))
    elif existing_config and 'web_port' in existing_config:
        web_port_entry.set(str(existing_config['web_port']))
    else:
        web_port_entry.set("7400")

    user_col = tk.Frame(row_web, bg=surface)
    user_col.grid(row=0, column=1, sticky="ew")
    _add_field_label(user_col, "访问用户名（可选）").pack(anchor=tk.W, pady=(0, 5))
    web_username_entry = RoundedEntry(user_col, width=180, surface=surface)
    web_username_entry.pack(fill=tk.X)

    pass_wrap = tk.Frame(b2, bg=surface)
    pass_wrap.pack(fill=tk.X, pady=(10, 0))
    _add_field_label(pass_wrap, "访问密码（可选）").pack(anchor=tk.W, pady=(0, 5))
    web_password_entry = RoundedEntry(pass_wrap, width=340, surface=surface, password=True)
    web_password_entry.pack(fill=tk.X)

    web_username_from_json, web_password_from_json = get_web_auth_from_json()
    if web_username_from_json:
        web_username_entry.set(web_username_from_json)
    elif existing_config and 'web_user' in existing_config:
        web_username_entry.set(existing_config['web_user'])
    if web_password_from_json:
        web_password_entry.set(web_password_from_json)
    elif existing_config and 'web_password' in existing_config:
        web_password_entry.set(existing_config['web_password'])

    # --- 卡片 3：高级选项 ---
    c3 = Card(left_col, padding=(18, 14), autosize=True)
    c3.pack(fill=tk.X, pady=(12, 0))
    b3 = c3.body
    _add_section_title(b3, "高级选项")

    range_col = tk.Frame(b3, bg=surface)
    range_col.pack(fill=tk.X, pady=(8, 0))
    _add_field_label(range_col, "远程端口范围（1-65535）").pack(anchor=tk.W, pady=(0, 5))
    range_inputs = tk.Frame(range_col, bg=surface)
    range_inputs.pack(anchor=tk.W)
    saved_min_port = get_config_from_json('port_range_min', 1)
    saved_max_port = get_config_from_json('port_range_max', 65535)
    min_port_entry = RoundedEntry(range_inputs, value=str(saved_min_port), width=100, surface=surface)
    min_port_entry.pack(side=tk.LEFT)
    tk.Label(range_inputs, text="~", font=FONT_BODY, bg=surface, fg=COLORS["muted"]).pack(side=tk.LEFT, padx=8)
    max_port_entry = RoundedEntry(range_inputs, value=str(saved_max_port), width=100, surface=surface)
    max_port_entry.pack(side=tk.LEFT)

    subdomain_row = tk.Frame(b3, bg=surface)
    subdomain_row.pack(fill=tk.X, pady=(12, 0))
    subdomain_text = tk.Frame(subdomain_row, bg=surface)
    subdomain_text.pack(side=tk.LEFT, fill=tk.X, expand=True)
    tk.Label(
        subdomain_text,
        text="启用子域名",
        font=FONT_SMALL_BOLD,
        bg=surface,
        fg=COLORS["text"],
        anchor="w",
    ).pack(anchor=tk.W)
    tk.Label(
        subdomain_text,
        text="开启后 HTTP / HTTPS / TCPMux 代理可使用子域名访问",
        font=FONT_TINY,
        bg=surface,
        fg=COLORS["muted"],
        anchor="w",
    ).pack(anchor=tk.W, pady=(2, 0))
    enable_subdomain_var = tk.BooleanVar(value=bool(get_config_from_json('enable_subdomain', False)))
    enable_subdomain_toggle = ToggleSwitch(
        subdomain_row,
        value=enable_subdomain_var.get(),
        surface=surface,
        command=lambda value: enable_subdomain_var.set(bool(value)),
    )
    enable_subdomain_toggle.pack(side=tk.RIGHT)

    # ================= 客户端页 =================
    cc1 = Card(client_tab, padding=(18, 14), autosize=True)
    cc1.pack(fill=tk.X)
    cb1 = cc1.body
    _add_section_title(cb1, "客户端程序", hint="指定要运行的 frpc.exe，或直接从 GitHub Releases 下载官方版本")

    path_wrap = tk.Frame(cb1, bg=surface)
    path_wrap.pack(fill=tk.X, pady=(8, 0))
    _add_field_label(path_wrap, "FRPC 可执行文件路径").pack(anchor=tk.W, pady=(0, 5))

    path_row = tk.Frame(path_wrap, bg=surface)
    path_row.pack(fill=tk.X)
    frpc_path_entry = RoundedEntry(path_row, width=460, surface=surface, placeholder="选择或下载 frpc.exe")
    frpc_path_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)

    saved_path = get_config_from_json('frpc_exe_path', '')
    if saved_path:
        frpc_path_entry.set(saved_path)

    def browse_frpc_exe():
        """浏览选择 frpc.exe 文件"""
        file_path = filedialog.askopenfilename(
            title="选择 frpc.exe 文件",
            filetypes=[("可执行文件", "*.exe"), ("所有文件", "*.*")],
        )
        if file_path:
            frpc_path_entry.set(file_path)

    Button(
        path_row,
        text="浏览",
        icon="folder",
        style="secondary",
        size="md",
        surface=surface,
        command=browse_frpc_exe,
    ).pack(side=tk.LEFT, padx=(8, 0))

    tk.Frame(cb1, bg=COLORS["border"], height=1).pack(fill=tk.X, pady=(14, 12))

    # --- 官方客户端下载 ---
    dl_head = tk.Frame(cb1, bg=surface)
    dl_head.pack(fill=tk.X)
    dl_title_box = tk.Frame(dl_head, bg=surface)
    dl_title_box.pack(side=tk.LEFT)
    tk.Label(
        dl_title_box,
        text="官方客户端下载",
        font=FONT_SECTION,
        bg=surface,
        fg=COLORS["text"],
        anchor="w",
    ).pack(anchor=tk.W)
    tk.Label(
        dl_title_box,
        text="从 GitHub Releases 获取官方 frpc.exe",
        font=FONT_TINY,
        bg=surface,
        fg=COLORS["muted"],
        anchor="w",
    ).pack(anchor=tk.W, pady=(3, 0))
    Pill(
        dl_head,
        text=detect_windows_arch(),
        fg=COLORS["primary"],
        bg=COLORS["primary_soft"],
        surface=surface,
        font=FONT_TINY_BOLD,
        height=22,
        padx=9,
    ).pack(side=tk.RIGHT, pady=(2, 0))

    dl_row = tk.Frame(cb1, bg=surface)
    dl_row.pack(fill=tk.X, pady=(10, 0))
    _add_field_label(dl_row, "版本").pack(side=tk.LEFT, padx=(0, 8))
    version_combo = ttk.Combobox(dl_row, width=16, state="readonly", font=FONT_BODY)
    version_combo.pack(side=tk.LEFT, ipady=2)

    status_var = tk.StringVar(value="正在获取版本列表...")
    progress = ProgressBar(cb1, surface=surface, height=8)

    def set_status(text):
        status_var.set(text)

    refresh_btn = None
    download_btn = None

    def fill_versions(releases, warning):
        tags = []
        for item in releases or []:
            if item.get("prerelease"):
                continue
            tags.append(item["tag"])
        if not tags:
            tags = [item["tag"] for item in (releases or [])]
        if tags:
            version_combo["values"] = tags
            version_combo.set(tags[0])
            set_status(warning or f"已加载 {len(tags)} 个可用版本")
            return
        version_combo["values"] = ()
        set_status(warning or "未获取到版本")

    def refresh_versions():
        set_status("正在获取版本列表...")
        if refresh_btn is not None:
            refresh_btn.config(state=tk.DISABLED)

        def worker():
            releases, error = fetch_releases()
            ui_call(lambda: fill_versions(releases, error))
            ui_call(lambda: refresh_btn.config(state=tk.NORMAL))

        threading.Thread(target=worker, daemon=True).start()

    def start_download():
        tag = version_combo.get().strip()
        if not tag:
            messagebox.showwarning("提示", "请先选择要下载的版本", parent=root)
            return

        if download_btn is not None:
            download_btn.config(state=tk.DISABLED)
        if refresh_btn is not None:
            refresh_btn.config(state=tk.DISABLED)
        progress.pack(fill=tk.X, pady=(10, 0), before=status_label)
        progress.set(0)
        set_status(f"正在下载 {tag} ...")

        last_progress = [0]

        def on_progress(downloaded, total):
            if total > 0:
                percent = min(100, int(downloaded * 100 / total))
                if percent < 100 and percent - last_progress[0] < 3:
                    return
                last_progress[0] = percent
                ui_call(lambda p=percent: progress.set(p))
                ui_call(lambda p=percent: set_status(f"正在下载 {tag} ... {p}%"))
            else:
                mb = downloaded / (1024 * 1024)
                ui_call(lambda m=mb: set_status(f"正在下载 {tag} ... {m:.1f} MB"))

        def worker():
            exe_path, error = download_frpc(tag, dest_dir="frp", progress_callback=on_progress)

            def done():
                if download_btn is not None:
                    download_btn.config(state=tk.NORMAL)
                if refresh_btn is not None:
                    refresh_btn.config(state=tk.NORMAL)
                if error:
                    set_status(error)
                    messagebox.showerror("下载失败", error, parent=root)
                    return
                frpc_path_entry.set(exe_path)
                save_frpc_exe_path(exe_path)
                progress.set(100)
                set_status(f"已安装 {tag}：{exe_path}")
                messagebox.showinfo(
                    "成功",
                    f"已下载 {tag}\n路径：{exe_path}\n请点击下方「保存配置」写入完整配置。",
                    parent=root,
                )

            ui_call(done)

        threading.Thread(target=worker, daemon=True).start()

    Button(
        dl_row,
        text="下载并安装",
        icon="download",
        style="soft",
        size="md",
        surface=surface,
        command=start_download,
    ).pack(side=tk.RIGHT)
    refresh_btn = Button(
        dl_row,
        text="刷新版本",
        icon="refresh",
        style="secondary",
        size="md",
        surface=surface,
        command=refresh_versions,
    )
    refresh_btn.pack(side=tk.RIGHT, padx=(0, 8))

    status_label = tk.Label(
        cb1,
        textvariable=status_var,
        font=FONT_TINY,
        bg=surface,
        fg=COLORS["muted"],
        anchor="w",
    )
    status_label.pack(fill=tk.X, pady=(8, 0))

    # 提示卡片
    cc2 = Card(client_tab, padding=(18, 14), autosize=True)
    cc2.pack(fill=tk.X, pady=(12, 0))
    cb2 = cc2.body
    _add_section_title(cb2, "说明")
    notes = (
        "下载完成后路径会自动填入并保存，仍需点击「保存配置」写入完整配置。",
        "也可以手动指定本机已有的 frpc.exe 路径，支持任意官方版本。",
    )
    for note in notes:
        row = tk.Frame(cb2, bg=surface)
        row.pack(fill=tk.X, pady=(7, 0))
        icon_label(row, "check", 14, COLORS["success_bright"], bg=surface).pack(side=tk.LEFT, anchor="n", pady=(2, 0))
        tk.Label(
            row,
            text=note,
            font=FONT_SMALL,
            bg=surface,
            fg=COLORS["text_secondary"],
            justify=tk.LEFT,
            anchor="w",
            wraplength=610,
        ).pack(side=tk.LEFT, padx=(7, 0), fill=tk.X)

    def switch_tab(index):
        conn_tab.pack_forget()
        server_tab.pack_forget()
        client_tab.pack_forget()
        if index == 0:
            conn_tab.pack(fill=tk.BOTH, expand=True)
        elif index == 1:
            server_tab.pack(fill=tk.BOTH, expand=True)
        else:
            client_tab.pack(fill=tk.BOTH, expand=True)

    switch_tab(0)

    # ================= 保存逻辑 =================
    def _error_and_switch(message, tab_index):
        messagebox.showerror("错误", message, parent=root)
        tab_control.set(tab_index)
        switch_tab(tab_index)

    def save_config():
        """保存配置：按当前运行模式分别校验与写入"""
        is_remote = mode_control.get() == 1
        mode = MANAGE_MODE_REMOTE if is_remote else MANAGE_MODE_LOCAL

        remote_host = remote_host_entry.get().strip()
        remote_port_text = remote_port_entry.get().strip()
        remote_user = remote_user_entry.get().strip()
        remote_password = remote_password_entry.get().strip()

        min_port_str = min_port_entry.get().strip()
        max_port_str = max_port_entry.get().strip()

        if not min_port_str or not max_port_str:
            _error_and_switch("请输入端口范围（最小端口和最大端口）", 1)
            return
        is_valid_min, min_port_int = validate_port(min_port_str, 1, 65535)
        if not is_valid_min:
            _error_and_switch("最小端口必须在 1-65535 之间", 1)
            return
        is_valid_max, max_port_int = validate_port(max_port_str, 1, 65535)
        if not is_valid_max:
            _error_and_switch("最大端口必须在 1-65535 之间", 1)
            return
        if min_port_int > max_port_int:
            _error_and_switch("最小端口不能大于最大端口", 1)
            return

        frpc_exe_path = frpc_path_entry.get().strip()

        try:
            if is_remote:
                # ---------- 局域网管理：只校验远程目标，不改动本地 frpc.toml ----------
                if not remote_host:
                    _error_and_switch("请输入远程目标地址（IP 或主机名）", 0)
                    return
                if not validate_remote_host(remote_host):
                    _error_and_switch("目标地址格式不正确，请输入有效的 IP 地址或主机名", 0)
                    return
                if not remote_port_text:
                    _error_and_switch("请输入远程管理端口", 0)
                    return
                is_valid, remote_port_int = validate_port(remote_port_text, 1, 65535)
                if not is_valid:
                    _error_and_switch("管理端口必须在 1-65535 之间", 0)
                    return
                if bool(remote_user) != bool(remote_password):
                    _error_and_switch("访问用户名与密码需要同时填写，或同时留空", 0)
                    return

                save_all_config_to_json(
                    frpc_exe_path=frpc_exe_path,
                    port_range_min=min_port_int,
                    port_range_max=max_port_int,
                    enable_subdomain=enable_subdomain_var.get(),
                    manage_mode=MANAGE_MODE_REMOTE,
                    remote_host=remote_host,
                    remote_port=remote_port_int,
                    remote_user=remote_user,
                    remote_password=remote_password,
                )
                success_message = f"已保存局域网管理配置：{remote_host}:{remote_port_int}"
            else:
                # ---------- 本机运行：保持原有服务器 / 管理面板校验 ----------
                server_ip = server_ip_entry.get().strip()
                server_port = server_port_entry.get().strip()
                token = token_entry.get().strip()
                web_ip = web_ip_entry.get().strip()
                web_port = web_port_entry.get().strip()
                web_username = web_username_entry.get().strip()
                web_password = web_password_entry.get().strip()

                if not server_ip:
                    _error_and_switch("请输入服务器地址", 1)
                    return
                if not validate_server_address(server_ip):
                    _error_and_switch("服务器地址格式不正确，请输入有效的 IP 地址或域名", 1)
                    return
                if not server_port:
                    _error_and_switch("请输入服务器端口", 1)
                    return
                is_valid, server_port_int = validate_port(server_port, 1, 65535)
                if not is_valid:
                    _error_and_switch("服务器端口必须在 1-65535 之间", 1)
                    return

                if not web_ip:
                    web_ip = "127.0.0.1"
                if not validate_ip_address(web_ip):
                    _error_and_switch("Web 服务 IP 格式不正确，请输入有效的 IPv4 地址", 1)
                    return
                if not web_port:
                    web_port = "7400"
                is_valid, web_port_int = validate_port(web_port, 1, 65535)
                if not is_valid:
                    _error_and_switch("Web 服务端口必须在 1-65535 之间", 1)
                    return
                if web_username and not web_password:
                    _error_and_switch("如果填写了管理面板用户名，则必须填写密码", 1)
                    return
                if web_password and not web_username:
                    _error_and_switch("如果填写了管理面板密码，则必须填写用户名", 1)
                    return

                log_level = log_level_combo.get().strip()
                if not log_level:
                    log_level = "info"

                # 本地保存时一并保留已填写的远程目标，便于之后切换
                try:
                    saved_remote_port = int(remote_port_text) if remote_port_text else remote_init['port']
                except (TypeError, ValueError):
                    saved_remote_port = remote_init['port']

                generate_frpc_toml(
                    server_ip,
                    server_port_int,
                    token if token else None,
                    web_ip,
                    web_port_int,
                    log_level,
                    web_username if web_username else None,
                    web_password if web_password else None,
                )
                save_all_config_to_json(
                    server_addr=server_ip,
                    server_port=server_port_int,
                    token=token if token else '',
                    web_addr=web_ip,
                    web_port=web_port_int,
                    web_username=web_username if web_username else '',
                    web_password=web_password if web_password else '',
                    log_level=log_level,
                    frpc_exe_path=frpc_exe_path,
                    port_range_min=min_port_int,
                    port_range_max=max_port_int,
                    enable_subdomain=enable_subdomain_var.get(),
                    manage_mode=MANAGE_MODE_LOCAL,
                    remote_host=remote_host,
                    remote_port=saved_remote_port,
                    remote_user=remote_user,
                    remote_password=remote_password,
                )
                success_message = f"配置文件已{'更新' if existing_config else '生成'}：{FRPC_TOML_DISPLAY}"

            config_saved[0] = True
            if standalone:
                messagebox.showinfo("成功", success_message, parent=root)
            try:
                root.grab_release()
            except Exception:
                pass
            root.destroy()
            if parent:
                try:
                    parent.attributes('-disabled', False)
                    parent.deiconify()
                    parent.lift()
                    parent.focus_set()
                except tk.TclError:
                    pass
                if on_saved:
                    try:
                        on_saved()
                    except Exception:
                        pass
                if toast_callback:
                    try:
                        toast_callback("配置已保存")
                    except Exception:
                        pass
        except Exception as e:
            messagebox.showerror("错误", f"生成配置文件失败：{str(e)}", parent=root)

    def on_close():
        """窗口关闭时的处理"""
        try:
            root.grab_release()
        except Exception:
            pass
        if parent:
            root.destroy()
            try:
                parent.attributes('-disabled', False)
                parent.deiconify()
                parent.lift()
                parent.focus_set()
            except tk.TclError:
                pass
        else:
            root.quit()
            root.destroy()

    Button(
        footer,
        text="保存配置" if standalone else "保存",
        icon="check",
        style="primary",
        size="md",
        width=116 if standalone else 98,
        surface=bg,
        command=save_config,
    ).pack(side=tk.RIGHT)
    Button(
        footer,
        text="取消",
        style="secondary",
        size="md",
        width=86,
        surface=bg,
        command=on_close,
    ).pack(side=tk.RIGHT, padx=(0, 8))

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.bind("<Escape>", lambda _e: on_close())

    # 延迟加载版本列表
    cb1.after(200, refresh_versions)

    if parent:
        parent.attributes('-disabled', True)
        center_window(root, WIN_W, WIN_H)
        root.deiconify()
        root.wait_window()
        return config_saved[0]
    else:
        center_window(root, WIN_W, WIN_H)
        root.deiconify()
        root.mainloop()
        return config_saved[0]


def init_frpc_config():
    """
    初始化 FRPC 配置，如果不存在则提示设置

    返回:
        bool: 如果配置文件存在或已成功创建返回 True，如果用户取消了配置返回 False
    """
    migrate_legacy_config_files()
    if not check_frpc_config():
        saved = show_settings_window()
        if saved and check_frpc_config():
            ensure_config_dir()
            ensure_log_dir()
            return True
        return False
    migrate_log_path_in_frpc_toml()
    ensure_config_dir()
    ensure_log_dir()
    return True


if __name__ == '__main__':
    if not check_frpc_config():
        print(f"未找到 {FRPC_TOML_DISPLAY} 文件，显示设置窗口...")
        show_settings_window()
    else:
        print(f"已找到 {FRPC_TOML_DISPLAY} 文件")
