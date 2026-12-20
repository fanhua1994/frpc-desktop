"""自绘 UI 控件库：圆角卡片、渐变按钮、开关、徽章、输入框、图标等

基于 Tkinter Canvas + Pillow 离屏渲染（抗锯齿），保持零配置的白盒外观。
"""
import os
import tkinter as tk
from tkinter import font as tkfont, ttk

from PIL import Image, ImageColor, ImageDraw, ImageTk

from .theme import (
    COLORS,
    FONT_BODY,
    FONT_BODY_BOLD,
    FONT_BUTTON,
    FONT_BUTTON_SM,
    FONT_FAMILY,
    FONT_NAV,
    FONT_NAV_BOLD,
    FONT_SMALL,
    FONT_SMALL_BOLD,
    FONT_TINY_BOLD,
    TONES,
)
from .util import resource_path


# ---------------------------------------------------------------------------
# 基础绘制工具
# ---------------------------------------------------------------------------
_PHOTO_CACHE = {}
_ICON_CACHE = {}
_FONT_CACHE = {}


def _cache_put(cache, key, value, limit=1200):
    if len(cache) >= limit:
        # 不清空正在使用的缓存，仅停止继续缓存
        return value
    cache[key] = value
    return value


def get_font(font_spec):
    """将字体元组转换为 tkfont.Font（用于测量文本宽度）"""
    key = tuple(font_spec)
    font = _FONT_CACHE.get(key)
    if font is None:
        family = key[0]
        size = key[1]
        weight = key[2] if len(key) > 2 else "normal"
        font = tkfont.Font(family=family, size=size, weight=weight)
        _FONT_CACHE[key] = font
    return font


def text_width(text, font_spec):
    return get_font(font_spec).measure(text)


def _gradient_image(w, h, color_a, color_b, horizontal=True):
    """生成线性渐变图片"""
    a = ImageColor.getrgb(color_a)
    b = ImageColor.getrgb(color_b)
    if horizontal:
        strip = Image.new("RGB", (w, 1))
        pixels = []
        for x in range(w):
            t = x / max(1, w - 1)
            pixels.append(tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3)))
        strip.putdata(pixels)
        return strip.resize((w, h), Image.BILINEAR)
    strip = Image.new("RGB", (1, h))
    pixels = []
    for y in range(h):
        t = y / max(1, h - 1)
        pixels.append(tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3)))
    strip.putdata(pixels)
    return strip.resize((w, h), Image.BILINEAR)


def rounded_photo(w, h, radius, fill=None, border=None, border_width=1,
                  gradient=None, horizontal=True):
    """生成抗锯齿圆角矩形 PhotoImage（带缓存）"""
    w = max(1, int(round(w)))
    h = max(1, int(round(h)))
    radius = max(0, min(int(radius), w // 2, h // 2))
    key = ("rr", w, h, radius, fill, border, border_width, gradient, horizontal)
    photo = _PHOTO_CACHE.get(key)
    if photo is not None:
        return photo

    scale = 2
    W, H = w * scale, h * scale
    if gradient:
        base = _gradient_image(W, H, gradient[0], gradient[1], horizontal=horizontal).convert("RGBA")
    else:
        base = Image.new("RGBA", (W, H), fill or "#FFFFFF")
    if border and border_width > 0:
        draw = ImageDraw.Draw(base)
        draw.rounded_rectangle(
            (0, 0, W - 1, H - 1),
            radius=radius * scale,
            outline=border,
            width=max(1, int(round(border_width * scale))),
        )
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, W - 1, H - 1), radius=radius * scale, fill=255)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    img.paste(base, (0, 0), mask)
    img = img.resize((w, h), Image.LANCZOS)
    photo = ImageTk.PhotoImage(img)
    return _cache_put(_PHOTO_CACHE, key, photo)


# ---------------------------------------------------------------------------
# 矢量图标（Pillow 4x 超采样绘制）
# ---------------------------------------------------------------------------
def _render_icon(name, size, color, stroke=1.9):
    S = 4
    px = max(8, int(round(size * S)))
    img = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    k = px / 24.0
    lw = max(1, int(round(stroke * k)))
    r = lw / 2.0

    def pt(x, y):
        return (x * k, y * k)

    def line(pts, closed=False):
        p = [pt(x, y) for x, y in pts]
        if closed:
            p.append(p[0])
        d.line(p, fill=color, width=lw, joint="curve")
        for x, y in p:
            d.ellipse((x - r, y - r, x + r, y + r), fill=color)

    def poly(pts):
        d.polygon([pt(x, y) for x, y in pts], fill=color)

    def circle(cx, cy, rad, fill=False):
        box = (pt(cx - rad, cy - rad), pt(cx + rad, cy + rad))
        if fill:
            d.ellipse(box, fill=color)
        else:
            d.ellipse(box, outline=color, width=lw)

    def arc(cx, cy, rad, start, end):
        box = (pt(cx - rad, cy - rad), pt(cx + rad, cy + rad))
        d.arc(box, start, end, fill=color, width=lw)

    def rrect(x1, y1, x2, y2, rad, fill=False):
        box = (pt(x1, y1), pt(x2, y2))
        if fill:
            d.rounded_rectangle(box, radius=rad * k, fill=color)
        else:
            d.rounded_rectangle(box, radius=rad * k, outline=color, width=lw)

    if name == "play":
        poly([(8, 5), (19, 12), (8, 19)])
    elif name == "stop":
        rrect(6.5, 6.5, 17.5, 17.5, 2.6, fill=True)
    elif name == "power":
        arc(12, 12.5, 8, -55, 235)
        line([(12, 3), (12, 11.5)])
    elif name == "activity":
        line([(3, 12), (7.5, 12), (10.2, 5.5), (13.8, 18.5), (16.5, 12), (21, 12)])
    elif name == "server":
        rrect(4, 4, 20, 10.5, 2)
        rrect(4, 13.5, 20, 20, 2)
        circle(8, 7.25, 1.0, fill=True)
        circle(8, 16.75, 1.0, fill=True)
        line([(12, 7.25), (16, 7.25)])
        line([(12, 16.75), (16, 16.75)])
    elif name == "layers":
        line([(12, 3.5), (20.5, 8), (12, 12.5), (3.5, 8)], closed=True)
        line([(3.5, 12.5), (12, 17), (20.5, 12.5)])
        line([(3.5, 16.5), (12, 21), (20.5, 16.5)])
    elif name == "terminal":
        rrect(3, 5, 21, 19, 3)
        line([(7, 9.5), (10, 12), (7, 14.5)])
        line([(12.5, 15), (17, 15)])
    elif name == "sliders":
        line([(4, 6.5), (6.6, 6.5)])
        line([(11.4, 6.5), (20, 6.5)])
        circle(9, 6.5, 2.3, fill=True)
        line([(4, 12), (12.6, 12)])
        line([(17.4, 12), (20, 12)])
        circle(15, 12, 2.3, fill=True)
        line([(4, 17.5), (5.2, 17.5)])
        line([(10, 17.5), (20, 17.5)])
        circle(7.6, 17.5, 2.3, fill=True)
    elif name == "refresh":
        arc(12, 12, 8, 35, 310)
        poly([(19.8, 8.2), (14.3, 7.4), (18.2, 2.8)])
    elif name == "plus":
        line([(12, 5), (12, 19)])
        line([(5, 12), (19, 12)])
    elif name == "trash":
        line([(4, 7), (20, 7)])
        line([(9.5, 7), (9.5, 4.2), (14.5, 4.2), (14.5, 7)])
        line([(6, 7), (7, 19.5), (17, 19.5), (18, 7)])
        line([(10, 11), (10, 16)])
        line([(14, 11), (14, 16)])
    elif name == "edit":
        line([(4, 20), (4.8, 15.8), (15.8, 4.8), (19.2, 8.2), (8.2, 19.2)], closed=True)
        line([(13.5, 7.1), (16.9, 10.5)])
    elif name == "check":
        line([(5, 12.6), (10, 17.6), (19, 7.2)])
    elif name == "x":
        line([(6.2, 6.2), (17.8, 17.8)])
        line([(17.8, 6.2), (6.2, 17.8)])
    elif name == "chevron-down":
        line([(6.5, 9.5), (12, 15), (17.5, 9.5)])
    elif name == "chevron-right":
        line([(9.5, 6.5), (15, 12), (9.5, 17.5)])
    elif name == "copy":
        rrect(8.5, 8.5, 20, 20, 2.5)
        line([(15.5, 5.2), (5.2, 5.2), (5.2, 15.5)])
    elif name == "download":
        line([(12, 3.5), (12, 15)])
        line([(7.2, 10.4), (12, 15.2), (16.8, 10.4)])
        line([(4.5, 20), (19.5, 20)])
    elif name == "folder":
        line([(3.5, 6.5), (9.5, 6.5), (11.5, 9), (20.5, 9), (20.5, 19), (3.5, 19)], closed=True)
    elif name == "search":
        circle(11, 11, 6.5)
        line([(16, 16), (20, 20)])
    elif name == "globe":
        circle(12, 12, 8.5)
        d.ellipse((8 * k, 3.5 * k, 16 * k, 20.5 * k), outline=color, width=lw)
        line([(3.5, 12), (20.5, 12)])
    elif name == "shield":
        line([(12, 3.2), (19.2, 6.2), (19.2, 11.8), (12, 20.8), (4.8, 11.8), (4.8, 6.2)], closed=True)
        line([(8.8, 11.8), (11.2, 14.2), (15.2, 9.6)])
    elif name == "clock":
        circle(12, 12, 8.5)
        line([(12, 7.2), (12, 12), (15.6, 14)])
    elif name == "info":
        circle(12, 12, 8.5)
        line([(12, 11), (12, 16.5)])
        circle(12, 7.8, 1.1, fill=True)
    elif name == "alert":
        circle(12, 12, 8.5)
        line([(12, 7.5), (12, 13)])
        circle(12, 16.4, 1.1, fill=True)
    elif name == "lock":
        rrect(5, 10.5, 19, 20, 2.8)
        arc(12, 10.5, 4.2, 180, 360)
        circle(12, 15.2, 1.3, fill=True)
    elif name == "zap":
        poly([(13.2, 2.5), (5.5, 13.2), (11.2, 13.2), (10.2, 21.5), (18.5, 10.5), (12.8, 10.5)])
    elif name == "arrow-right":
        line([(4, 12), (19, 12)])
        line([(13.5, 6.5), (19.5, 12), (13.5, 17.5)])
    elif name == "dot":
        circle(12, 12, 4, fill=True)
    else:
        circle(12, 12, 8, fill=True)

    img = img.resize((max(1, int(round(size))), max(1, int(round(size)))), Image.LANCZOS)
    return ImageTk.PhotoImage(img)


def icon_photo(name, size=16, color="#64748B", stroke=1.9):
    key = ("icon", name, size, color, stroke)
    photo = _ICON_CACHE.get(key)
    if photo is None:
        photo = _render_icon(name, size, color, stroke)
        _cache_put(_ICON_CACHE, key, photo, limit=800)
    return photo


_LOGO_CACHE = {}


def logo_photo(size=42):
    """加载应用 Logo（圆角方形），失败时回退为渐变底图标"""
    size = int(size)
    key = ("logo", size)
    photo = _LOGO_CACHE.get(key)
    if photo is not None:
        return photo
    path = resource_path("logo.png")
    try:
        if os.path.exists(path):
            img = Image.open(path).convert("RGBA").resize((size, size), Image.LANCZOS)
        else:
            raise FileNotFoundError(path)
    except Exception:
        # 回退：渐变圆角方块 + 白色图标
        base = _gradient_image(size * 2, size * 2, "#4F46E5", "#7C3AED", horizontal=False).convert("RGBA")
        mask = Image.new("L", (size * 2, size * 2), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, size * 2 - 1, size * 2 - 1), radius=int(size * 0.5), fill=255)
        img = Image.new("RGBA", (size * 2, size * 2), (0, 0, 0, 0))
        img.paste(base, (0, 0), mask)
        img = img.resize((size, size), Image.LANCZOS)
    photo = ImageTk.PhotoImage(img)
    _LOGO_CACHE[key] = photo
    return photo


def _parent_bg(widget, fallback=None):
    try:
        return widget.cget("bg")
    except Exception:
        return fallback or COLORS["bg"]


def icon_label(parent, name, size=16, color=COLORS["muted"], bg=None, **kwargs):
    """创建带矢量的图标 Label"""
    bg = bg or _parent_bg(parent)
    photo = icon_photo(name, size, color)
    label = tk.Label(parent, image=photo, bg=bg, bd=0, **kwargs)
    label.image = photo
    return label


def icon_badge(parent, icon, soft, strong, surface=None, size=36, icon_size=17, radius=10):
    """圆角浅色底 + 图标的小方块"""
    surface = surface or _parent_bg(parent)
    canvas = tk.Canvas(parent, width=size, height=size, bg=surface, highlightthickness=0, bd=0)
    bg_img = rounded_photo(size, size, radius, fill=soft)
    ic = icon_photo(icon, icon_size, strong)
    canvas.create_image(0, 0, anchor="nw", image=bg_img)
    canvas.create_image(size // 2, size // 2, anchor="center", image=ic)
    canvas._imgs = [bg_img, ic]
    return canvas


# ---------------------------------------------------------------------------
# 卡片
# ---------------------------------------------------------------------------
class Card(tk.Canvas):
    """圆角卡片容器：在 Canvas 上绘制圆角背景，内容放在 body 中"""

    def __init__(self, parent, *, bg=COLORS["surface"], page_bg=None, border=COLORS["border"],
                 radius=14, padding=(20, 18), autosize=False, **kwargs):
        page_bg = page_bg or _parent_bg(parent)
        if autosize:
            # 初始高度需足以让 body 显示出来（否则 Canvas 不会映射不可见的窗口项）
            kwargs["height"] = 72
            kwargs.pop("width", None)
        super().__init__(parent, bg=page_bg, highlightthickness=0, bd=0, **kwargs)
        self._card_bg = bg
        self._border = border
        self._radius = radius
        self._padx, self._pady = padding
        self._autosize = autosize
        self._bg_item = None
        self._last_draw = None

        self.body = tk.Frame(self, bg=bg)
        self._win = self.create_window(self._padx, self._pady, anchor="nw", window=self.body)
        self.bind("<Configure>", self._on_configure)
        if autosize:
            self.body.bind("<Configure>", self._on_body_configure)

    def _on_configure(self, event):
        w, h = event.width, event.height
        if w <= 1 or h <= 1:
            return
        if self._autosize:
            self.itemconfigure(self._win, width=max(1, w - 2 * self._padx))
        else:
            self.itemconfigure(
                self._win,
                width=max(1, w - 2 * self._padx),
                height=max(1, h - 2 * self._pady),
            )
        self._draw_bg(w, h)

    def _on_body_configure(self, _event=None):
        try:
            req_h = self.body.winfo_reqheight()
        except tk.TclError:
            return
        want = req_h + 2 * self._pady
        try:
            if int(float(self.cget("height"))) != want:
                self.configure(height=want)
        except (tk.TclError, ValueError):
            pass

    def _draw_bg(self, w, h):
        size = (w, h)
        if self._last_draw == size and self._bg_item is not None:
            return
        self._last_draw = size
        photo = rounded_photo(w, h, self._radius, fill=self._card_bg, border=self._border, border_width=1)
        if self._bg_item is None:
            self._bg_item = self.create_image(0, 0, anchor="nw", image=photo)
            self.tag_lower(self._bg_item)
        else:
            self.itemconfigure(self._bg_item, image=photo)
        self._bg_photo = photo

    def set_bg(self, color):
        self._card_bg = color
        self.body.configure(bg=color)
        self._last_draw = None
        self._draw_bg(self.winfo_width(), self.winfo_height())


# ---------------------------------------------------------------------------
# 按钮
# ---------------------------------------------------------------------------
class Button(tk.Canvas):
    HEIGHTS = {"sm": 32, "md": 38, "lg": 44}
    PADXS = {"sm": 13, "md": 16, "lg": 20}

    def __init__(self, parent, text="", command=None, style="primary", icon=None,
                 size="md", width=None, surface=None, **kwargs):
        self._surface = surface or _parent_bg(parent)
        height = self.HEIGHTS[size]
        super().__init__(parent, bg=self._surface, height=height, highlightthickness=0, bd=0, **kwargs)
        self._text = text or ""
        self._command = command
        self._style = style
        self._icon = icon
        self._size = size
        self._height = height
        self._state = "normal"
        self._hover = False
        self._pressed = False
        self._fixed_width = width
        self._req_width = width or 0
        self._icon_size = {"sm": 14, "md": 16, "lg": 18}[size]
        self._font = FONT_BUTTON_SM if size == "sm" else (FONT_SMALL_BOLD if style in ("secondary", "ghost") else FONT_BUTTON)
        self._apply_cursor()
        self._compute_width()
        self.configure(width=self._req_width, height=height)
        self.bind("<Configure>", self._on_configure)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self._draw(self._req_width)

    # --- 兼容 tk 控件的 configure(state=..., text=...) 用法 ---
    def configure(self, cnf=None, **kw):
        if isinstance(cnf, dict):
            kw = {**cnf, **kw}
            cnf = None
        redraw = False
        if "state" in kw:
            state = str(kw.pop("state"))
            self._state = "disabled" if state in ("disabled", str(tk.DISABLED)) else "normal"
            redraw = True
        layout_changed = False
        if "text" in kw:
            self._text = str(kw.pop("text"))
            layout_changed = True
            redraw = True
        if "icon" in kw:
            self._icon = kw.pop("icon") or None
            layout_changed = True
            redraw = True
        if "command" in kw:
            self._command = kw.pop("command")
        if cnf is not None:
            super().configure(cnf)
        if kw:
            super().configure(**kw)
        if redraw:
            if layout_changed:
                self._compute_width()
            self._apply_cursor()
            self._draw()
        return self

    config = configure

    def _compute_width(self):
        if self._fixed_width:
            self._req_width = self._fixed_width
        else:
            padx = self.PADXS[self._size]
            tw = text_width(self._text, self._font) if self._text else 0
            iw = self._icon_size if self._icon else 0
            gap = 7 if (self._icon and self._text) else 0
            self._req_width = padx * 2 + iw + gap + tw
        try:
            super().configure(width=self._req_width)
        except tk.TclError:
            pass

    def _apply_cursor(self):
        self.configure(cursor="hand2" if self._state == "normal" else "arrow")

    def _on_configure(self, event):
        self._draw(max(event.width, 1))

    def _on_enter(self, _event=None):
        if self._state != "normal":
            return
        self._hover = True
        self._draw()

    def _on_leave(self, _event=None):
        self._hover = False
        self._pressed = False
        self._draw()

    def _on_press(self, _event=None):
        if self._state != "normal":
            return
        self._pressed = True
        self._draw()

    def _on_release(self, event):
        was_pressed = self._pressed
        self._pressed = False
        self._draw()
        if was_pressed and self._state == "normal" and 0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height():
            if self._command:
                self._command()

    def _palette(self):
        disabled = self._state == "disabled"
        hover = self._hover and not disabled
        active = self._pressed and not disabled
        style = self._style
        if style == "primary":
            if disabled:
                return {"fill": "#C7D2FE", "fg": "#FFFFFF", "icon": "#FFFFFF"}
            grad = ("#4338CA", "#6D28D9") if (hover or active) else ("#4F46E5", "#7C3AED")
            return {"gradient": grad, "fg": "#FFFFFF", "icon": "#FFFFFF"}
        if style == "secondary":
            if disabled:
                return {"fill": "#F1F5F9", "border": "#E4E9F2", "fg": "#A3ADBD", "icon": "#A3ADBD"}
            return {
                "fill": "#EEF2FF" if active else ("#F8FAFC" if hover else COLORS["surface"]),
                "border": "#C7D2E3" if (hover or active) else COLORS["border_strong"],
                "fg": COLORS["text"] if hover else COLORS["text_secondary"],
                "icon": COLORS["text_secondary"],
            }
        if style == "soft":
            if disabled:
                return {"fill": "#F1F5F9", "fg": "#A3ADBD", "icon": "#A3ADBD"}
            return {
                "fill": COLORS["primary_soft_hover"] if (hover or active) else COLORS["primary_soft"],
                "fg": COLORS["primary"],
                "icon": COLORS["primary"],
            }
        if style == "danger":
            if disabled:
                return {"fill": "#FCA5A5", "fg": "#FFFFFF", "icon": "#FFFFFF"}
            return {
                "fill": "#B91C1C" if active else ("#DC2626" if hover else "#EF4444"),
                "fg": "#FFFFFF",
                "icon": "#FFFFFF",
            }
        if style == "danger-soft":
            if disabled:
                return {"fill": "#F8FAFC", "border": "#E4E9F2", "fg": "#A3ADBD", "icon": "#A3ADBD"}
            return {
                "fill": "#FEE2E2" if (hover or active) else COLORS["danger_soft"],
                "border": "#FECACA" if (hover or active) else "#FEE2E2",
                "fg": "#B91C1C",
                "icon": "#DC2626",
            }
        # ghost
        if disabled:
            return {"fill": self._surface, "fg": "#A3ADBD", "icon": "#A3ADBD"}
        return {
            "fill": "#E9EDF5" if active else ("#EEF2F7" if hover else self._surface),
            "fg": COLORS["text"] if hover else COLORS["text_secondary"],
            "icon": COLORS["text_secondary"] if hover else COLORS["muted"],
        }

    def _draw(self, width=None):
        if width is None:
            try:
                actual = self.winfo_width()
            except tk.TclError:
                actual = 1
            w = int(actual if actual > 1 else self._req_width)
        else:
            w = int(width)
        if w <= 1:
            return
        h = self._height
        self.delete("all")
        self._imgs = []
        pal = self._palette()
        if "gradient" in pal:
            bg_img = rounded_photo(w - 1, h - 1, 9, gradient=pal["gradient"], horizontal=True)
        else:
            bg_img = rounded_photo(w - 1, h - 1, 9, fill=pal["fill"], border=pal.get("border"))
        self.create_image(0, 0, anchor="nw", image=bg_img)
        self._imgs.append(bg_img)

        tw = text_width(self._text, self._font) if self._text else 0
        iw = self._icon_size if self._icon else 0
        gap = 7 if (self._icon and self._text) else 0
        total = iw + gap + tw
        x = (w - total) / 2.0
        if self._icon:
            ic = icon_photo(self._icon, self._icon_size, pal["icon"], stroke=2.0)
            self.create_image(x, h // 2, anchor="w", image=ic)
            self._imgs.append(ic)
            x += iw + gap
        if self._text:
            self.create_text(x, h // 2, anchor="w", text=self._text, fill=pal["fg"], font=self._font)


class IconButton(tk.Canvas):
    """小型图标按钮（行操作等）"""

    def __init__(self, parent, icon, command=None, size=30, icon_size=16, style="ghost",
                 surface=None, tooltip=None, **kwargs):
        self._surface = surface or _parent_bg(parent)
        super().__init__(parent, width=size, height=size, bg=self._surface,
                         highlightthickness=0, bd=0, **kwargs)
        self._icon = icon
        self._command = command
        self._size = size
        self._icon_size = icon_size
        self._style = style
        self._hover = False
        self._pressed = False
        self._state = "normal"
        self._req_size = size
        self._apply_cursor()
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self._draw()

    def set_surface(self, color):
        self._surface = color
        self.configure(bg=color)
        self._draw()

    def set_state(self, state):
        self._state = state
        self._apply_cursor()
        self._draw()

    def _apply_cursor(self):
        self.configure(cursor="hand2" if self._state == "normal" else "arrow")

    def _on_enter(self, _e=None):
        self._hover = True
        self._draw()

    def _on_leave(self, _e=None):
        self._hover = False
        self._pressed = False
        self._draw()

    def _on_press(self, _e=None):
        if self._state == "normal":
            self._pressed = True
            self._draw()

    def _on_release(self, event):
        was = self._pressed
        self._pressed = False
        self._draw()
        if was and self._state == "normal" and self._command:
            if 0 <= event.x <= self._size and 0 <= event.y <= self._size:
                self._command()

    def _draw(self):
        size = self._size
        self.delete("all")
        self._imgs = []
        disabled = self._state != "normal"
        if self._style == "soft":
            fill = COLORS["primary_soft_hover"] if self._hover else COLORS["primary_soft"]
            icon_color = COLORS["primary"]
        elif self._style == "danger":
            fill = "#FEE2E2" if self._hover else None
            icon_color = "#DC2626" if self._hover else "#94A3B8"
        elif self._style == "primary":
            fill = COLORS["primary_hover"] if self._hover else COLORS["primary"]
            icon_color = "#FFFFFF"
        else:  # ghost
            fill = "#E8EDF5" if self._pressed else ("#EEF1F7" if self._hover else None)
            icon_color = COLORS["text"] if self._hover else COLORS["muted"]
        if disabled:
            fill = None
            icon_color = "#B8C2D1"
        if fill:
            bg_img = rounded_photo(size, size, 8, fill=fill)
            self.create_image(0, 0, anchor="nw", image=bg_img)
            self._imgs.append(bg_img)
        ic = icon_photo(self._icon, self._icon_size, icon_color)
        self.create_image(size // 2, size // 2, anchor="center", image=ic)
        self._imgs.append(ic)


# ---------------------------------------------------------------------------
# 开关
# ---------------------------------------------------------------------------
class ToggleSwitch(tk.Canvas):
    def __init__(self, parent, value=False, command=None, surface=None, width=40, height=22, **kwargs):
        self._surface = surface or _parent_bg(parent)
        super().__init__(parent, width=width, height=height, bg=self._surface,
                         highlightthickness=0, bd=0, cursor="hand2", **kwargs)
        self._cw = width
        self._h = height
        self._on = bool(value)
        self._pos = 1.0 if value else 0.0
        self._command = command
        self._anim_id = None
        self._enabled = True
        self.bind("<Button-1>", self._on_click)
        self._draw()

    def get(self):
        return self._on

    def set(self, value, animate=True, notify=False):
        value = bool(value)
        if value == self._on:
            return
        self._on = value
        if animate:
            self._animate()
        else:
            self._pos = 1.0 if value else 0.0
            self._draw()
        if notify and self._command:
            self._command(value)

    def set_bg(self, color):
        self._surface = color
        self.configure(bg=color)

    def _on_click(self, _event=None):
        if not self._enabled:
            return
        self._on = not self._on
        self._animate()
        if self._command:
            self._command(self._on)

    def _animate(self):
        if self._anim_id:
            try:
                self.after_cancel(self._anim_id)
            except tk.TclError:
                pass
            self._anim_id = None
        target = 1.0 if self._on else 0.0

        def step():
            self._anim_id = None
            diff = target - self._pos
            if abs(diff) < 0.04:
                self._pos = target
                self._draw()
                return
            self._pos += diff * 0.38
            self._draw()
            try:
                self._anim_id = self.after(12, step)
            except tk.TclError:
                pass

        step()

    def _draw(self):
        w, h = self._cw, self._h
        self.delete("all")
        self._imgs = []
        on = self._on
        # 轨道：开启为主色渐变，关闭为灰色
        if on or self._pos > 0.02:
            if on and self._pos >= 0.98:
                track = rounded_photo(w, h, h // 2, gradient=("#4F46E5", "#7C3AED"), horizontal=True)
            else:
                # 过渡态使用混合灰色
                mix_t = self._pos
                r = int(203 + (79 - 203) * mix_t)
                g = int(213 + (70 - 213) * mix_t)
                b = int(225 + (229 - 225) * mix_t)
                track = rounded_photo(w, h, h // 2, fill=f"#{r:02x}{g:02x}{b:02x}")
        else:
            track = rounded_photo(w, h, h // 2, fill="#CBD5E1")
        self.create_image(0, 0, anchor="nw", image=track)
        self._imgs.append(track)
        # 滑块
        knob_r = h // 2 - 3
        cx = (h // 2) + self._pos * (w - h)
        cy = h / 2
        # 轻微阴影
        shadow = rounded_photo(knob_r * 2 + 2, knob_r * 2 + 2, knob_r + 1, fill="#0F172A")
        self.create_image(cx + 1, cy + 1, anchor="center", image=shadow)
        self._imgs.append(shadow)
        knob = rounded_photo(knob_r * 2, knob_r * 2, knob_r, fill="#FFFFFF")
        self.create_image(cx, cy, anchor="center", image=knob)
        self._imgs.append(knob)


# ---------------------------------------------------------------------------
# 徽章（状态胶囊）
# ---------------------------------------------------------------------------
class Pill(tk.Canvas):
    def __init__(self, parent, text="", fg=COLORS["text_secondary"], bg=COLORS["surface_alt"],
                 dot=None, surface=None, height=24, font=FONT_SMALL_BOLD, padx=10, **kwargs):
        self._surface = surface or _parent_bg(parent)
        super().__init__(parent, height=height, bg=self._surface, highlightthickness=0, bd=0, **kwargs)
        self._text = text
        self._fg = fg
        self._bg = bg
        self._dot = dot
        self._h = height
        self._font = font
        self._padx = padx
        self._photo = None
        self._cw = 0
        self._render()

    def _measure(self):
        w = self._padx * 2 + text_width(self._text, self._font)
        if self._dot:
            w += 11
        return max(w, self._h)

    def _render(self):
        w = self._measure()
        h = self._h
        self._cw = w
        super().configure(width=w, height=h)
        self.delete("all")
        self._photo = rounded_photo(w, h, h // 2, fill=self._bg)
        self.create_image(0, 0, anchor="nw", image=self._photo)
        x = self._padx
        if self._dot:
            r = 3
            cy = h / 2
            self.create_oval(x, cy - r, x + 2 * r, cy + r, fill=self._dot, outline=self._dot)
            x += 11
        self.create_text(x, h / 2, anchor="w", text=self._text, fill=self._fg, font=self._font)

    def set(self, text=None, fg=None, bg=None, dot=None):
        if text is not None:
            self._text = text
        if fg is not None:
            self._fg = fg
        if bg is not None:
            self._bg = bg
        if dot is not None:
            self._dot = dot
        self._render()

    def set_bg(self, surface):
        self._surface = surface
        self.configure(bg=surface)


# ---------------------------------------------------------------------------
# 分段选择器
# ---------------------------------------------------------------------------
class Segmented(tk.Canvas):
    def __init__(self, parent, options, index=0, command=None, surface=None,
                 height=34, item_padx=18, min_item=76, font=FONT_SMALL_BOLD, **kwargs):
        self._surface = surface or _parent_bg(parent)
        self._items = list(options)
        self._index = index
        self._command = command
        self._h = height
        self._font = font
        self._font_active = (font[0], font[1], "bold")
        self._pad = 3
        widths = [max(min_item, text_width(opt, self._font) + item_padx * 2) for opt in self._items]
        self._widths = widths
        self._total_w = sum(widths) + self._pad * 2 + 1
        super().__init__(parent, width=self._total_w, height=height, bg=self._surface,
                         highlightthickness=0, bd=0, cursor="hand2", **kwargs)
        self.bind("<Button-1>", self._on_click)
        self.bind("<Motion>", self._on_motion)
        self._hover_index = None
        self._draw()

    def get(self):
        return self._index

    def set(self, index, notify=False):
        if index == self._index:
            return
        self._index = index
        self._draw()
        if notify and self._command:
            self._command(index)

    def _hit(self, x):
        cur = self._pad
        for i, w in enumerate(self._widths):
            if cur <= x < cur + w:
                return i
            cur += w
        return None

    def _on_click(self, event):
        idx = self._hit(event.x)
        if idx is not None and idx != self._index:
            self._index = idx
            self._draw()
            if self._command:
                self._command(idx)

    def _on_motion(self, event):
        idx = self._hit(event.x)
        if idx != self._hover_index:
            self._hover_index = idx
            self._draw()

    def _draw(self):
        w, h = self._total_w, self._h
        self.delete("all")
        self._imgs = []
        track = rounded_photo(w, h, h // 2, fill="#E7EBF3")
        self.create_image(0, 0, anchor="nw", image=track)
        self._imgs.append(track)
        x = self._pad
        for i, opt in enumerate(self._items):
            iw = self._widths[i]
            active = i == self._index
            if active:
                pill = rounded_photo(iw, h - self._pad * 2, (h - self._pad * 2) // 2, fill="#FFFFFF")
                self.create_image(x, self._pad, anchor="nw", image=pill)
                self._imgs.append(pill)
            elif i == self._hover_index:
                pill = rounded_photo(iw, h - self._pad * 2, (h - self._pad * 2) // 2, fill="#EEF1F7")
                self.create_image(x, self._pad, anchor="nw", image=pill)
                self._imgs.append(pill)
            color = COLORS["primary"] if active else COLORS["text_secondary"]
            self.create_text(
                x + iw / 2,
                h / 2,
                text=opt,
                fill=color,
                font=self._font_active if active else self._font,
            )
            x += iw


# ---------------------------------------------------------------------------
# 标签选择组（代理类型）
# ---------------------------------------------------------------------------
class ChipGroup(tk.Canvas):
    def __init__(self, parent, options, value=None, command=None, surface=None,
                 cols=4, height=34, gap=8, **kwargs):
        self._surface = surface or _parent_bg(parent)
        self._items = list(options)
        self._value = value if value in self._items else self._items[0]
        self._command = command
        self._cols = cols
        self._chip_h = height
        self._gap = gap
        self._press_index = None
        self._hover_index = None
        self._width = 420
        rows = (len(self._items) + cols - 1) // cols
        total_h = rows * height + (rows - 1) * gap
        super().__init__(parent, width=self._width, height=total_h, bg=self._surface,
                         highlightthickness=0, bd=0, cursor="hand2", **kwargs)
        self._total_h = total_h
        self.bind("<Configure>", self._on_configure)
        self.bind("<Button-1>", self._on_click)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self._draw()

    def get(self):
        return self._value

    def set(self, value, notify=False):
        if value not in self._items or value == self._value:
            return
        self._value = value
        self._draw()
        if notify and self._command:
            self._command(value)

    def _on_configure(self, event):
        if event.width > 1 and event.width != self._width:
            self._width = event.width
            self._draw()

    def _geometry(self):
        cols = self._cols
        cw = (self._width - self._gap * (cols - 1)) / cols
        items = []
        for i in range(len(self._items)):
            row, col = divmod(i, cols)
            x = col * (cw + self._gap)
            y = row * (self._chip_h + self._gap)
            items.append((x, y, cw, self._chip_h))
        return items

    def _hit(self, x, y):
        for i, (cx, cy, cw, ch) in enumerate(self._geometry()):
            if cx <= x <= cx + cw and cy <= y <= cy + ch:
                return i
        return None

    def _on_click(self, event):
        idx = self._hit(event.x, event.y)
        if idx is not None:
            val = self._items[idx]
            if val != self._value:
                self._value = val
                self._draw()
                if self._command:
                    self._command(val)

    def _on_motion(self, event):
        idx = self._hit(event.x, event.y)
        if idx != self._hover_index:
            self._hover_index = idx
            self._draw()

    def _on_leave(self, _event=None):
        if self._hover_index is not None:
            self._hover_index = None
            self._draw()

    def _draw(self):
        self.delete("all")
        self._imgs = []
        for i, (x, y, cw, ch) in enumerate(self._geometry()):
            opt = self._items[i]
            selected = opt == self._value
            hover = i == self._hover_index
            if selected:
                img = rounded_photo(cw, ch, 8, gradient=("#4F46E5", "#7C3AED"), horizontal=True)
                fg = "#FFFFFF"
                font = FONT_BODY_BOLD
            else:
                img = rounded_photo(
                    cw, ch, 8,
                    fill="#F8FAFC" if hover else "#FFFFFF",
                    border=COLORS["primary"] if hover else COLORS["border_strong"],
                )
                fg = COLORS["text"] if hover else COLORS["text_secondary"]
                font = FONT_BODY
            self.create_image(x, y, anchor="nw", image=img)
            self._imgs.append(img)
            self.create_text(x + cw / 2, y + ch / 2, text=opt.upper(), fill=fg, font=font)


# ---------------------------------------------------------------------------
# 圆角输入框
# ---------------------------------------------------------------------------
class RoundedEntry(tk.Canvas):
    def __init__(self, parent, value="", width=220, height=36, surface=None, radius=9,
                 font=FONT_BODY, password=False, placeholder="", **kwargs):
        self._surface = surface or _parent_bg(parent)
        super().__init__(parent, width=width, height=height, bg=self._surface,
                         highlightthickness=0, bd=0, **kwargs)
        self._radius = radius
        self._height = height
        self._focused = False
        self._hover = False
        self._password = password
        self._placeholder = placeholder
        self._placeholder_on = False
        self._state = "normal"
        self._bg_item = None
        self._entry_item = None
        self._toggle_item = None
        self._width_actual = width

        self.var = tk.StringVar(master=self, value=value)
        self.entry = tk.Entry(
            self,
            textvariable=self.var,
            bd=0,
            relief="flat",
            highlightthickness=0,
            bg=COLORS["surface"],
            fg=COLORS["text"],
            insertbackground=COLORS["primary"],
            selectbackground=COLORS["primary"],
            selectforeground="#FFFFFF",
            disabledbackground=COLORS["surface_alt"],
            disabledforeground=COLORS["muted"],
            readonlybackground=COLORS["surface_alt"],
            font=font,
            show="*" if password else "",
        )
        self._entry_item = self.create_window(12, height // 2, anchor="w", window=self.entry)

        self._toggle_label = None
        if password:
            self._toggle_label = tk.Label(
                self,
                text="显示",
                bg=COLORS["surface"],
                fg=COLORS["muted"],
                font=FONT_SMALL_BOLD,
                cursor="hand2",
            )
            self._toggle_label.bind("<Button-1>", self._toggle_password)
            self._toggle_item = self.create_window(width - 10, height // 2, anchor="e", window=self._toggle_label)

        if placeholder and not value:
            self._show_placeholder()

        self.entry.bind("<FocusIn>", self._on_focus_in)
        self.entry.bind("<FocusOut>", self._on_focus_out)
        self.bind("<Configure>", self._on_configure)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", lambda e: self.focus_set_entry())
        self._redraw_bg()
        self._layout_items()

    # --- 占位提示 ---
    def _show_placeholder(self):
        if self._placeholder and not self.var.get():
            self._placeholder_on = True
            self.entry.configure(fg=COLORS["muted"])
            self.var.set(self._placeholder)

    def _hide_placeholder(self):
        if self._placeholder_on:
            self._placeholder_on = False
            self.var.set("")
            self.entry.configure(fg=COLORS["text"])

    def _on_focus_in(self, _e=None):
        self._focused = True
        self._hide_placeholder()
        self._redraw_bg()

    def _on_focus_out(self, _e=None):
        self._focused = False
        if self._placeholder and not self.var.get().strip():
            self._show_placeholder()
        self._redraw_bg()

    def _on_enter(self, _e=None):
        self._hover = True
        self._redraw_bg()

    def _on_leave(self, _e=None):
        self._hover = False
        self._redraw_bg()

    def _toggle_password(self, _e=None):
        if self.entry.cget("show"):
            self.entry.configure(show="")
            self._toggle_label.configure(text="隐藏", fg=COLORS["primary"])
        else:
            self.entry.configure(show="*")
            self._toggle_label.configure(text="显示", fg=COLORS["muted"])
        self.focus_set_entry()

    def _on_configure(self, event):
        if event.width > 1 and event.height > 1:
            self._width_actual = event.width
            self._layout_items()
            self._redraw_bg()

    def _layout_items(self):
        w, h = self._width_actual, self._height
        trailing = 46 if self._password else 0
        self.coords(self._entry_item, 12, h // 2)
        self.itemconfigure(self._entry_item, width=max(20, w - 24 - trailing), height=max(16, h - 10))
        if self._toggle_item is not None:
            self.coords(self._toggle_item, w - 12, h // 2)

    def _redraw_bg(self):
        w, h = max(1, self._width_actual), self._height
        disabled = self._state != "normal"
        if disabled:
            fill, border, bw = COLORS["surface_alt"], COLORS["border"], 1
        elif self._focused:
            fill, border, bw = COLORS["surface"], COLORS["primary"], 1.6
        elif self._hover:
            fill, border, bw = COLORS["surface"], "#B9C4D9", 1
        else:
            fill, border, bw = COLORS["surface"], COLORS["border_strong"], 1
        photo = rounded_photo(w, h, self._radius, fill=fill, border=border, border_width=bw)
        if self._bg_item is None:
            self._bg_item = self.create_image(0, 0, anchor="nw", image=photo)
            self.tag_lower(self._bg_item)
        else:
            self.itemconfigure(self._bg_item, image=photo)
        self._bg_photo = photo
        try:
            if self._toggle_label is not None:
                self._toggle_label.configure(bg=fill)
        except tk.TclError:
            pass

    # --- 输入框 API ---
    def get(self):
        if self._placeholder_on:
            return ""
        return self.var.get()

    def set(self, value):
        self._placeholder_on = False
        self.entry.configure(fg=COLORS["text"])
        self.var.set("" if value is None else str(value))

    def insert(self, index, value):
        self._hide_placeholder()
        self.entry.insert(index, value)

    def delete(self, first, last=None):
        self._placeholder_on = False
        self.var.set("")

    def focus_set_entry(self):
        if self._state == "normal":
            self.entry.focus_set()

    def set_state(self, state):
        self._state = "disabled" if state in ("disabled", str(tk.DISABLED)) else "normal"
        self.entry.configure(state=self._state)
        self.configure(cursor="arrow" if self._state != "normal" else "xterm")
        self._redraw_bg()


# ---------------------------------------------------------------------------
# 进度条
# ---------------------------------------------------------------------------
class IndeterminateBar(tk.Canvas):
    """不确定进度条（加载动画）"""

    def __init__(self, parent, surface=None, width=200, height=6, **kwargs):
        self._surface = surface or _parent_bg(parent)
        super().__init__(parent, width=width, height=height, bg=self._surface,
                         highlightthickness=0, bd=0, **kwargs)
        self._cw = width
        self._h = height
        self._running = False
        self._offset = -float(width) * 0.35
        self._after_id = None
        self._seg_w = 64
        self._draw_static()

    def _draw_static(self):
        self.delete("all")
        w, h = self._cw, self._h
        track = rounded_photo(w, h, h // 2, fill="#E4E9F3")
        self.create_image(0, 0, anchor="nw", image=track, tags="track")
        seg = rounded_photo(self._seg_w, h, h // 2, gradient=("#4F46E5", "#7C3AED"), horizontal=True)
        self.create_image(self._offset, 0, anchor="nw", image=seg, tags="seg")
        self._seg = seg

    def start(self):
        if self._running:
            return
        self._running = True
        self._step()

    def stop(self):
        self._running = False
        if self._after_id:
            try:
                self.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None

    def _step(self):
        if not self._running:
            return
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        self._offset += 5
        if self._offset > self._cw:
            self._offset = -self._seg_w
        self.coords("seg", self._offset, 0)
        self._after_id = self.after(16, self._step)


class ProgressBar(tk.Canvas):
    """确定进度条"""

    def __init__(self, parent, surface=None, height=8, **kwargs):
        self._surface = surface or _parent_bg(parent)
        super().__init__(parent, height=height, bg=self._surface, highlightthickness=0, bd=0, **kwargs)
        self._h = height
        self._cw = 200
        self._value = 0.0
        self.bind("<Configure>", self._on_configure)

    def set(self, value):
        self._value = max(0.0, min(100.0, float(value)))
        self._draw()

    def _on_configure(self, event):
        if event.width > 1:
            self._cw = event.width
            self._draw()

    def _draw(self):
        w, h = max(1, self._cw), self._h
        self.delete("all")
        self._imgs = []
        track = rounded_photo(w, h, h // 2, fill="#E4E9F3")
        self.create_image(0, 0, anchor="nw", image=track)
        self._imgs.append(track)
        if self._value > 0:
            fw = max(h, int(w * self._value / 100.0))
            fill = rounded_photo(fw, h, h // 2, gradient=("#4F46E5", "#7C3AED"), horizontal=True)
            self.create_image(0, 0, anchor="nw", image=fill)
            self._imgs.append(fill)


# ---------------------------------------------------------------------------
# 滚动容器
# ---------------------------------------------------------------------------
class ScrollFrame(tk.Frame):
    def __init__(self, parent, bg=COLORS["surface"], **kwargs):
        super().__init__(parent, bg=bg, **kwargs)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.vbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview, style="Slim.Vertical.TScrollbar")
        self.canvas.configure(yscrollcommand=self.vbar.set)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.vbar.pack(side=tk.RIGHT, fill=tk.Y, padx=(2, 0))
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window(0, 0, anchor="nw", window=self.inner)
        self.inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind("<Button-1>", lambda e: self.canvas.focus_set())
        self.bind_all("<MouseWheel>", self._on_wheel, add="+")

    def _on_inner_configure(self, _e=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self._sync_bar()

    def _on_canvas_configure(self, event):
        self.canvas.itemconfigure(self._win, width=event.width)
        self._sync_bar()

    def _sync_bar(self):
        try:
            need = self.inner.winfo_reqheight() > self.canvas.winfo_height() + 1
            mapped = bool(self.vbar.winfo_ismapped())
            if need and not mapped:
                self.vbar.pack(side=tk.RIGHT, fill=tk.Y, padx=(2, 0))
            elif not need and mapped:
                self.vbar.pack_forget()
        except tk.TclError:
            pass

    def _on_wheel(self, event):
        try:
            if not self.winfo_exists():
                return
            x, y = self.winfo_pointerxy()
            widget = self.winfo_containing(x, y)
            inside = False
            cur = widget
            while cur is not None:
                if cur is self:
                    inside = True
                    break
                cur = getattr(cur, "master", None)
            if not inside:
                return
            if self.inner.winfo_reqheight() > self.canvas.winfo_height():
                self.canvas.yview_scroll(int(-event.delta / 120), "units")
        except Exception:
            pass


# ---------------------------------------------------------------------------
# 侧栏导航项
# ---------------------------------------------------------------------------
class NavItem(tk.Canvas):
    HEIGHT = 44

    def __init__(self, parent, text, icon, command, **kwargs):
        super().__init__(parent, height=self.HEIGHT, bg=COLORS["sidebar"],
                         highlightthickness=0, bd=0, **kwargs)
        self._text = text
        self._icon = icon
        self._command = command
        self.active = False
        self.enabled = True
        self._hover = False
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)
        self.configure(cursor="hand2")

    def _on_enter(self, _e=None):
        if self.enabled:
            self._hover = True
            self._draw()

    def _on_leave(self, _e=None):
        self._hover = False
        self._draw()

    def _on_click(self, _e=None):
        if self.enabled and self._command:
            self._command()

    def set_active(self, active):
        self.active = bool(active)
        self._draw()

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)
        self.configure(cursor="hand2" if self.enabled else "arrow")
        if not self.enabled:
            self._hover = False
        self._draw()

    def _draw(self):
        w = self.winfo_width()
        h = self.HEIGHT
        if w <= 1:
            return
        self.delete("all")
        self._imgs = []
        if self.active and self.enabled:
            bg_img = rounded_photo(w - 2, h - 6, 10, gradient=("#4F46E5", "#7C3AED"), horizontal=True)
            self.create_image(1, 3, anchor="nw", image=bg_img)
            self._imgs.append(bg_img)
            fg, icon_color, font = "#FFFFFF", "#FFFFFF", FONT_NAV_BOLD
        elif not self.enabled:
            fg, icon_color, font = "#44546D", "#3A4A64", FONT_NAV
        elif self._hover:
            bg_img = rounded_photo(w - 2, h - 6, 10, fill=COLORS["sidebar_hover"])
            self.create_image(1, 3, anchor="nw", image=bg_img)
            self._imgs.append(bg_img)
            fg, icon_color, font = "#E2E8F0", "#CBD5E1", FONT_NAV
        else:
            fg, icon_color, font = COLORS["sidebar_text"], "#8090A8", FONT_NAV
        ic = icon_photo(self._icon, 18, icon_color, stroke=1.8)
        self.create_image(15, h // 2, anchor="w", image=ic)
        self._imgs.append(ic)
        self.create_text(44, h // 2, anchor="w", text=self._text, fill=fg, font=font)


# ---------------------------------------------------------------------------
# 全局 Toast 提示
# ---------------------------------------------------------------------------
_TOASTS = {}


def _hide_toast(root, widget):
    if _TOASTS.get(root) is widget:
        _TOASTS.pop(root, None)
    try:
        widget.destroy()
    except Exception:
        pass


def show_toast(root, message, kind="success", duration=2400):
    """在窗口右下角显示一条轻量提示"""
    old = _TOASTS.get(root)
    if old is not None:
        _hide_toast(root, old)
    tone = {"success": "#34D399", "error": "#F87171", "warning": "#FBBF24", "info": "#A5B4FC"}.get(kind, "#34D399")
    icon_name = {"success": "check", "error": "alert", "warning": "alert", "info": "info"}.get(kind, "check")
    font = FONT_BODY_BOLD
    tw = text_width(message, font)
    h = 42
    w = 14 + 18 + 9 + tw + 20
    try:
        bg = root.cget("bg")
    except Exception:
        bg = COLORS["bg"]
    canvas = tk.Canvas(root, width=w, height=h, bg=bg, highlightthickness=0, bd=0)
    box = rounded_photo(w, h, 12, fill="#0F172A")
    canvas.create_image(0, 0, anchor="nw", image=box)
    ic = icon_photo(icon_name, 17, tone, stroke=2.2)
    canvas.create_image(15, h // 2, anchor="w", image=ic)
    canvas.create_text(15 + 17 + 10, h // 2, anchor="w", text=message, fill="#F8FAFC", font=font)
    canvas.image = box
    canvas._icon = ic
    canvas.place(relx=1.0, x=-26, rely=1.0, y=-24, anchor="se")
    canvas.tk.call("raise", canvas._w)
    _TOASTS[root] = canvas
    try:
        root.after(duration, lambda: _hide_toast(root, canvas))
    except Exception:
        pass
    return canvas


def reset_caches():
    """在创建新的 Tk 解释器前清空图片/字体缓存，避免跨解释器引用失效"""
    _PHOTO_CACHE.clear()
    _ICON_CACHE.clear()
    _LOGO_CACHE.clear()
    _FONT_CACHE.clear()
    _TOASTS.clear()
