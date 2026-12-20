"""界面主题：配色、字体与全局 ttk 样式"""
import tkinter as tk
from tkinter import ttk

# ---------- 设计变量 ----------
FONT_FAMILY = "Microsoft YaHei UI"
FONT_MONO = "Consolas"

COLORS = {
    # 页面与表面
    "bg": "#F3F5FA",
    "bg_alt": "#EAEEF6",
    "surface": "#FFFFFF",
    "surface_alt": "#F7F9FC",
    "surface_hover": "#F1F5FF",
    "border": "#E4E9F2",
    "border_strong": "#D5DCE8",

    # 文字
    "text": "#0F172A",
    "text_secondary": "#475569",
    "muted": "#8A94A6",

    # 主色（靛蓝 -> 紫罗兰）
    "primary": "#4F46E5",
    "primary_hover": "#4338CA",
    "primary_soft": "#EEF2FF",
    "primary_soft_hover": "#E0E7FF",
    "accent": "#7C3AED",
    "accent_soft": "#F5F3FF",

    # 语义色
    "success": "#059669",
    "success_bright": "#10B981",
    "success_soft": "#ECFDF5",
    "warning": "#D97706",
    "warning_soft": "#FFF7ED",
    "danger": "#DC2626",
    "danger_bright": "#EF4444",
    "danger_soft": "#FEF2F2",

    # 侧栏
    "sidebar": "#0D1526",
    "sidebar_soft": "#131E33",
    "sidebar_border": "#1D2A44",
    "sidebar_hover": "#17233B",
    "sidebar_active": "#1E2B47",
    "sidebar_text": "#B6C2D6",
    "sidebar_text_active": "#FFFFFF",
    "sidebar_muted": "#66758F",

    # 日志控制台
    "console_bg": "#0B1220",
    "console_border": "#1C2940",
    "console_text": "#CBD5E1",
    "console_muted": "#64748B",
}

# 语义色调（fg 文字、soft 浅底、strong 图标/圆点）
TONES = {
    "muted": {"fg": "#475569", "soft": "#EDF1F7", "strong": "#64748B", "dot": "#94A3B8"},
    "success": {"fg": "#047857", "soft": "#ECFDF5", "strong": "#10B981", "dot": "#10B981"},
    "warning": {"fg": "#B45309", "soft": "#FFF7ED", "strong": "#F59E0B", "dot": "#F59E0B"},
    "danger": {"fg": "#B91C1C", "soft": "#FEF2F2", "strong": "#EF4444", "dot": "#EF4444"},
    "primary": {"fg": "#4338CA", "soft": "#EEF2FF", "strong": "#4F46E5", "dot": "#4F46E5"},
}

# ---------- 字体 ----------
FONT_DISPLAY = (FONT_FAMILY, 22, "bold")
FONT_TITLE = (FONT_FAMILY, 17, "bold")
FONT_SUBTITLE = (FONT_FAMILY, 12, "bold")
FONT_SECTION = (FONT_FAMILY, 10, "bold")
FONT_BODY = (FONT_FAMILY, 10)
FONT_BODY_BOLD = (FONT_FAMILY, 10, "bold")
FONT_SMALL = (FONT_FAMILY, 9)
FONT_SMALL_BOLD = (FONT_FAMILY, 9, "bold")
FONT_TINY = (FONT_FAMILY, 8)
FONT_TINY_BOLD = (FONT_FAMILY, 8, "bold")
FONT_NAV = (FONT_FAMILY, 10)
FONT_NAV_BOLD = (FONT_FAMILY, 10, "bold")
FONT_BUTTON = (FONT_FAMILY, 10, "bold")
FONT_BUTTON_SM = (FONT_FAMILY, 9, "bold")
FONT_MONO_SM = (FONT_MONO, 9)
FONT_MONO_MD = (FONT_MONO, 10)


def apply_theme(root):
    """为窗口应用全局 ttk 主题（Combobox / Scrollbar 等）"""
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    root.configure(bg=COLORS["bg"])
    style.configure(".", font=FONT_BODY, background=COLORS["bg"], foreground=COLORS["text"])

    # 下拉框（clam 主题 + 扁平化）
    style.configure(
        "TCombobox",
        fieldbackground=COLORS["surface"],
        background=COLORS["surface"],
        foreground=COLORS["text"],
        arrowcolor=COLORS["text_secondary"],
        bordercolor=COLORS["border_strong"],
        lightcolor=COLORS["border_strong"],
        darkcolor=COLORS["border_strong"],
        padding=(10, 7),
        arrowsize=13,
        relief="flat",
    )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", COLORS["surface"]), ("disabled", COLORS["surface_alt"])],
        foreground=[("readonly", COLORS["text"]), ("disabled", COLORS["muted"])],
        background=[("active", COLORS["surface"]), ("readonly", COLORS["surface"])],
        arrowcolor=[("active", COLORS["primary"]), ("focus", COLORS["primary"])],
        bordercolor=[("focus", COLORS["primary"]), ("active", COLORS["border_strong"])],
        lightcolor=[("focus", COLORS["primary"])],
        darkcolor=[("focus", COLORS["primary"])],
        selectbackground=[("readonly", COLORS["surface"])],
        selectforeground=[("readonly", COLORS["text"])],
    )
    root.option_add("*TCombobox*Listbox.background", COLORS["surface"])
    root.option_add("*TCombobox*Listbox.foreground", COLORS["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", COLORS["primary"])
    root.option_add("*TCombobox*Listbox.selectForeground", "#FFFFFF")
    root.option_add("*TCombobox*Listbox.font", FONT_BODY)
    root.option_add("*TCombobox*Listbox.relief", "flat")
    root.option_add("*TCombobox*Listbox.borderWidth", 0)

    # 细滚动条（隐藏箭头）
    for orient in ("Vertical", "Horizontal"):
        style_name = f"Slim.{orient}.TScrollbar"
        element = f"{orient}.Scrollbar.trough"
        thumb = f"{orient}.Scrollbar.thumb"
        try:
            style.layout(
                style_name,
                [
                    (
                        element,
                        {
                            "sticky": "ns" if orient == "Vertical" else "ew",
                            "children": [(thumb, {"expand": "1", "sticky": "nswe"})],
                        },
                    )
                ],
            )
        except tk.TclError:
            pass
        style.configure(
            style_name,
            troughcolor=COLORS["surface"],
            background="#CBD5E1",
            bordercolor=COLORS["surface"],
            lightcolor="#CBD5E1",
            darkcolor="#CBD5E1",
            relief="flat",
            borderwidth=0,
            width=8,
            arrowsize=0,
        )
        style.map(
            style_name,
            background=[("active", "#94A3B8"), ("pressed", "#64748B")],
            troughcolor=[("active", COLORS["surface"])],
        )

    # 深色日志滚动条
    style.configure(
        "Dark.Vertical.TScrollbar",
        troughcolor=COLORS["console_bg"],
        background="#26344D",
        bordercolor=COLORS["console_bg"],
        lightcolor="#26344D",
        darkcolor="#26344D",
        relief="flat",
        borderwidth=0,
        width=8,
        arrowsize=0,
    )
    style.map(
        "Dark.Vertical.TScrollbar",
        background=[("active", "#3B4D6B"), ("pressed", "#4B5F80")],
        troughcolor=[("active", COLORS["console_bg"])],
    )

    # 兜底样式（兼容可能存在的原生控件）
    style.configure(
        "TCheckbutton",
        background=COLORS["bg"],
        foreground=COLORS["text"],
        font=FONT_BODY,
        focuscolor=COLORS["bg"],
    )
    style.configure(
        "TEntry",
        fieldbackground=COLORS["surface"],
        foreground=COLORS["text"],
        bordercolor=COLORS["border_strong"],
        lightcolor=COLORS["border_strong"],
        darkcolor=COLORS["border_strong"],
        padding=6,
    )
