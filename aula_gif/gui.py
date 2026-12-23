"""Giao diện cài đặt kiểu Windows 11 (Tkinter + Sun Valley theme)."""

from __future__ import annotations

import subprocess
import threading
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import messagebox, ttk

import darkdetect
import sv_ttk
from PIL import Image, ImageTk

from . import autostart
from .config import (CACHE_DIR, LOG_FILE, MAX_FRAMES_LIMIT, MAX_KB_LIMIT, MIN_INTERVAL_DAYS,
                     OUTPUT_DIR, SOURCES, TOPICS, load_config, load_state, save_config)
from .device import connection_status, open_output_folder
from .job import next_change_time, run_once, upload_current
from .protocol_s75 import estimate_seconds

BROWSERS = ["Không dùng", "chrome", "edge", "firefox", "brave", "opera"]
THEMES = {"system": "Theo Windows", "light": "Sáng", "dark": "Tối"}

PALETTE = {
    # "card" phải trùng màu nền ảnh thẻ của Sun Valley (đo từ ảnh chụp: bằng màu nền, chỉ khác viền)
    "dark": {"bg": "#1c1c1c", "card": "#1c1c1c", "nav_sel": "#2d2d2d", "nav_hover": "#262626",
             "muted": "#a0a0a0", "accent": "#57c8ff", "text_bg": "#262626", "fg": "#fafafa",
             "border": "#2f2f2f", "warn": "#fce100"},
    "light": {"bg": "#fafafa", "card": "#fafafa", "nav_sel": "#eaeaea", "nav_hover": "#f0f0f0",
              "muted": "#5f5f5f", "accent": "#005fb8", "text_bg": "#ffffff", "fg": "#1c1c1c",
              "border": "#e5e5e5", "warn": "#9d5d00"},
}

PAGES = [
    ("home", "Trang chủ", "\ue80f"),
    ("source", "Nguồn & chủ đề", "\ue774"),
    ("gif", "GIF", "\ueb9f"),
    ("schedule", "Lịch đổi", "\ue787"),
    ("device", "Bàn phím", "\ue765"),
    ("settings", "Cài đặt", "\ue713"),
]


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.withdraw()
        self.title("AULA S75 GIF Sync")
        self.geometry("1000x700")
        self.minsize(860, 600)
        self.cfg = load_config()
        self._save_job = None
        self._loading = True
        self._preview_job = None
        self._preview_frames: list[ImageTk.PhotoImage] = []
        self._texts: list[tk.Text] = []
        self._canvases: list[tk.Canvas] = []

        fams = set(tkfont.families())
        self.icon_font = next((f for f in ("Segoe Fluent Icons", "Segoe MDL2 Assets") if f in fams), None)
        self.f_display = "Segoe UI Variable Display" if "Segoe UI Variable Display" in fams else "Segoe UI"
        self.f_text = "Segoe UI Variable Text" if "Segoe UI Variable Text" in fams else "Segoe UI"

        self._set_icon()
        self.apply_theme(initial=True)
        self._build()
        self.show_page("home")
        self._loading = False
        self.deiconify()
        self._style_titlebar()

    def _set_icon(self) -> None:
        import sys
        base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
        ico = base / "assets" / "icon.ico"
        if ico.exists():
            try:
                self.iconbitmap(default=str(ico))
            except tk.TclError:
                pass

    # ================================================================ theme
    def theme_mode(self) -> str:
        if self.cfg.theme in ("light", "dark"):
            return self.cfg.theme
        return "dark" if (darkdetect.theme() or "Light").lower() == "dark" else "light"

    def apply_theme(self, initial: bool = False) -> None:
        mode = self.theme_mode()
        sv_ttk.set_theme(mode)
        self.p = p = PALETTE[mode]
        st = ttk.Style()
        f, d = self.f_text, self.f_display
        st.configure(".", font=(f, 10))
        st.configure("Title.TLabel", font=(d, 24, "bold"))
        st.configure("Section.TLabel", font=(f, 11, "bold"))
        st.configure("Muted.TLabel", foreground=p["muted"], font=(f, 9))
        st.configure("Side.TFrame", background=p["bg"])
        st.configure("SideTitle.TLabel", background=p["bg"], font=(d, 12, "bold"))
        st.configure("SideMuted.TLabel", background=p["bg"], foreground=p["muted"], font=(f, 9))
        # widget đặt trong thẻ (Card.TFrame) cần cùng màu nền với thẻ
        st.configure("Card.TLabel", background=p["card"])
        st.configure("CardTitle.TLabel", background=p["card"], font=(f, 10, "bold"))
        st.configure("CardMuted.TLabel", background=p["card"], foreground=p["muted"], font=(f, 9))
        st.configure("CardWarn.TLabel", background=p["card"], foreground=p["warn"], font=(f, 9))
        st.configure("CardBig.TLabel", background=p["card"], font=(d, 14, "bold"))
        st.configure("Card.TCheckbutton", background=p["card"])
        st.configure("Card.TRadiobutton", background=p["card"])
        st.configure("Card.Switch.TCheckbutton", background=p["card"])
        st.configure("CardInner.TFrame", background=p["card"])
        self.configure(bg=p["bg"])
        for c in self._canvases:
            c.configure(bg=p["bg"])
        for t in self._texts:
            t.configure(bg=p["text_bg"], fg=p["fg"], insertbackground=p["fg"],
                        highlightcolor=p["accent"], highlightbackground=p["border"])
        if not initial:
            self._style_titlebar()
            self.show_page(self.current)

    def _style_titlebar(self) -> None:
        try:
            import pywinstyles
            pywinstyles.apply_style(self, "dark" if self.theme_mode() == "dark" else "normal")
            pywinstyles.change_header_color(self, self.p["bg"])
        except Exception:  # noqa: BLE001 - chỉ là trang trí, Windows 10 có thể không hỗ trợ
            pass

    # ================================================================ layout
    def _build(self) -> None:
        side = ttk.Frame(self, style="Side.TFrame", width=240)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        ttk.Label(side, text="AULA S75 GIF Sync", style="SideTitle.TLabel").pack(
            anchor="w", padx=18, pady=(18, 14))
        self.nav: dict[str, tuple] = {}
        for key, label, icon in PAGES:
            # tk thường (không phải ttk) để đổi màu nền khi chọn / di chuột
            row = tk.Frame(side, cursor="hand2", bd=0, highlightthickness=0)
            row.pack(fill="x", padx=6, pady=1)
            bar = tk.Frame(row, width=3)
            bar.pack(side="left", fill="y", pady=10)
            ic = tk.Label(row, text=icon if self.icon_font else "", font=(self.icon_font or self.f_text, 12),
                          padx=12, pady=9)
            ic.pack(side="left")
            tx = tk.Label(row, text=label, font=(self.f_text, 10), anchor="w", pady=9)
            tx.pack(side="left", fill="x", expand=True)
            for w in (row, ic, tx):
                w.bind("<Button-1>", lambda _e, k=key: self.show_page(k))
                w.bind("<Enter>", lambda _e, k=key: self._nav_hover(k, True))
                w.bind("<Leave>", lambda _e, k=key: self._nav_hover(k, False))
            self.nav[key] = (row, bar, ic, tx)

        self.saved_var = tk.StringVar()
        ttk.Label(side, textvariable=self.saved_var, style="SideMuted.TLabel").pack(side="bottom", anchor="w", padx=18, pady=14)

        self.content = ttk.Frame(self)
        self.content.pack(side="left", fill="both", expand=True)
        self.pages: dict[str, ttk.Frame] = {}
        builders = {"home": self._page_home, "source": self._page_source, "gif": self._page_gif,
                    "schedule": self._page_schedule, "device": self._page_device,
                    "settings": self._page_settings}
        for key, label, _ in PAGES:
            outer, inner = self._scrollable(self.content)
            ttk.Label(inner, text=label, style="Title.TLabel").pack(anchor="w", pady=(18, 14))
            builders[key](inner)
            self.pages[key] = outer
        self.current = "home"

    def _scrollable(self, parent) -> tuple[ttk.Frame, ttk.Frame]:
        outer = ttk.Frame(parent)
        canvas = tk.Canvas(outer, highlightthickness=0, bd=0, bg=self.p["bg"])
        sb = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas, padding=(28, 0, 28, 28))
        win = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win, width=e.width))
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        def wheel(e):
            if canvas.winfo_height() < inner.winfo_reqheight():
                canvas.yview_scroll(int(-e.delta / 120) * 3, "units")
        outer.bind("<Enter>", lambda _e: self.bind_all("<MouseWheel>", wheel))
        outer.bind("<Leave>", lambda _e: self.unbind_all("<MouseWheel>"))
        self._canvases.append(canvas)
        return outer, inner

    def _nav_hover(self, key: str, on: bool) -> None:
        if key == self.current:
            return
        self._nav_style(key, "NavHover" if on else "Nav")

    def _nav_style(self, key: str, name: str) -> None:
        row, bar, ic, tx = self.nav[key]
        bg = {"Nav": self.p["bg"], "NavSel": self.p["nav_sel"], "NavHover": self.p["nav_hover"]}[name]
        for w in (row, ic, tx):
            w.configure(bg=bg)
        ic.configure(fg=self.p["fg"])
        tx.configure(fg=self.p["fg"])
        bar.configure(bg=self.p["accent"] if name == "NavSel" else bg)

    def show_page(self, key: str) -> None:
        for k in self.pages:
            self.pages[k].pack_forget()
            self._nav_style(k, "Nav")
        self.pages[key].pack(fill="both", expand=True)
        self._nav_style(key, "NavSel")
        self.current = key
        if key == "home":
            self.refresh_status()
            self.show_preview(CACHE_DIR / "keyboard.gif")
        elif key == "device":
            self.check_connection()

    # ------------------------------------------------------------ helpers
    def card(self, parent, title: str | None = None, desc: str | None = None) -> ttk.Frame:
        """Thẻ kiểu Windows 11. Trả về frame bên trong để đặt widget."""
        c = ttk.Frame(parent, style="Card.TFrame", padding=(16, 12))
        c.pack(fill="x", pady=4)
        if title:
            ttk.Label(c, text=title, style="CardTitle.TLabel").pack(anchor="w")
        if desc:
            ttk.Label(c, text=desc, style="CardMuted.TLabel", wraplength=640, justify="left").pack(
                anchor="w", pady=(2, 0))
        body = ttk.Frame(c, style="CardInner.TFrame")
        body.pack(fill="x", pady=(8 if (title or desc) else 0, 0))
        return body

    def setting_row(self, parent, title: str, desc: str, make_widget) -> None:
        """Một dòng cài đặt: tiêu đề + mô tả bên trái, điều khiển bên phải."""
        c = ttk.Frame(parent, style="Card.TFrame", padding=(16, 12))
        c.pack(fill="x", pady=2)
        left = ttk.Frame(c, style="CardInner.TFrame")
        left.pack(side="left", fill="x", expand=True)
        ttk.Label(left, text=title, style="Card.TLabel").pack(anchor="w")
        if desc:
            ttk.Label(left, text=desc, style="CardMuted.TLabel", wraplength=480, justify="left").pack(anchor="w")
        w = make_widget(c)
        w.pack(side="right", padx=(12, 0))

    def section(self, parent, text: str) -> None:
        ttk.Label(parent, text=text, style="Section.TLabel").pack(anchor="w", pady=(16, 6))

    def text_box(self, parent, lines: list[str], height: int) -> tk.Text:
        t = tk.Text(parent, height=height, relief="flat", wrap="word", font=(self.f_text, 10),
                    bg=self.p["text_bg"], fg=self.p["fg"], insertbackground=self.p["fg"],
                    highlightthickness=1, highlightcolor=self.p["accent"],
                    highlightbackground=self.p["border"], padx=8, pady=6)
        t.insert("1.0", "\n".join(lines))
        t.bind("<KeyRelease>", lambda _e: self.autosave())
        self._texts.append(t)
        return t

    def var(self, cls, value):
        v = cls(value=value)
        v.trace_add("write", lambda *_: self.autosave())
        return v

    # ================================================================ pages
    def _page_home(self, p) -> None:
        top = ttk.Frame(p)
        top.pack(fill="x")
        prev = ttk.Frame(top, style="Card.TFrame", padding=16)
        prev.pack(side="left", anchor="n")
        ttk.Label(prev, text="GIF hiện tại", style="CardTitle.TLabel").pack(anchor="w", pady=(0, 8))
        self.preview = ttk.Label(prev, text="Chưa có GIF.\nBấm “Đổi GIF ngay”.", style="CardMuted.TLabel",
                                 anchor="center", justify="center")
        self.preview.pack()

        info = ttk.Frame(top)
        info.pack(side="left", fill="both", expand=True, padx=(12, 0))
        b = self.card(info, "Trạng thái")
        self.st_last = tk.StringVar()
        self.st_next = tk.StringVar()
        self.st_src = tk.StringVar()
        self.st_mode = tk.StringVar()
        for label, v in (("Lần đổi gần nhất", self.st_last), ("Lần đổi kế tiếp", self.st_next),
                         ("Nguồn gần nhất", self.st_src), ("Chế độ gửi", self.st_mode)):
            row = ttk.Frame(b, style="CardInner.TFrame")
            row.pack(fill="x", pady=2)
            ttk.Label(row, text=label, style="CardMuted.TLabel", width=18).pack(side="left")
            ttk.Label(row, textvariable=v, style="Card.TLabel", wraplength=300).pack(side="left", fill="x")

        b = self.card(info)
        btns = ttk.Frame(b, style="CardInner.TFrame")
        btns.pack(fill="x")
        self.btn_now = ttk.Button(btns, text="Đổi GIF ngay", style="Accent.TButton", command=self.change_now)
        self.btn_now.pack(side="left")
        ttk.Button(btns, text="Mở thư mục GIF", command=open_output_folder).pack(side="left", padx=8)
        ttk.Button(btns, text="Xem log", command=lambda: _open(LOG_FILE)).pack(side="left")
        self.progress = ttk.Progressbar(b, mode="indeterminate")
        self.msg = ttk.Label(b, text="", style="CardMuted.TLabel", wraplength=480, justify="left")
        self.msg.pack(anchor="w", pady=(10, 0))

    def _page_source(self, p) -> None:
        c = self.cfg
        self.var_source = self.var(tk.StringVar, SOURCES.get(c.source, list(SOURCES.values())[0]))
        self.setting_row(p, "Nguồn video", "Nơi app lấy video/GIF mỗi lần đổi",
                         lambda par: ttk.Combobox(par, textvariable=self.var_source, state="readonly",
                                                  values=list(SOURCES.values()), width=40))

        self.section(p, "Chủ đề")
        b = self.card(p, desc="Mỗi chủ đề ứng với vài hashtag TikTok. Mỗi lần đổi, app chọn ngẫu nhiên "
                              "một hashtag và một video chưa dùng.")
        grid = ttk.Frame(b, style="CardInner.TFrame")
        grid.pack(fill="x")
        self.topic_vars = {}
        for i, name in enumerate(TOPICS):
            v = self.var(tk.BooleanVar, name in c.topics)
            self.topic_vars[name] = v
            ttk.Checkbutton(grid, text=name, variable=v, style="Card.TCheckbutton").grid(
                row=i // 4, column=i % 4, sticky="w", padx=(0, 24), pady=3)

        self.section(p, "Hashtag & tài khoản riêng")
        b = self.card(p, desc="Mỗi dòng một mục:  #hashtag  →  video theo hashtag,  @user  →  video của tài "
                              "khoản đó. Không có # hay @ thì coi là hashtag. Gõ có dấu cũng được "
                              "(#gái xinh lắc hông → #gaixinhlachong). Dùng chung với các chủ đề ở trên.")
        self.txt_keywords = self.text_box(b, c.keywords, 4)
        self.txt_keywords.pack(fill="x")
        self.kw_hint = ttk.Label(b, text="", style="CardMuted.TLabel", wraplength=640, justify="left")
        self.kw_hint.pack(anchor="w", pady=(6, 0))
        self.txt_keywords.bind("<KeyRelease>", lambda _e: (self._update_kw_hint(), self.autosave()), add="")
        self._update_kw_hint()

        b = self.card(p, "Danh sách link", "Dùng với nguồn “Danh sách link”. Mỗi dòng một link "
                                           "video TikTok/YouTube hoặc file .gif.")
        self.txt_urls = self.text_box(b, c.urls, 4)
        self.txt_urls.pack(fill="x")

        self.section(p, "Nâng cao")
        self.var_giphy = self.var(tk.StringVar, c.giphy_api_key)
        self.setting_row(p, "Giphy API key", "Chỉ cần khi dùng nguồn Giphy (miễn phí ở developers.giphy.com)",
                         lambda par: ttk.Entry(par, textvariable=self.var_giphy, width=30, show="•"))
        self.var_cookies = self.var(tk.StringVar, c.cookies_browser or "Không dùng")
        self.setting_row(p, "Cookies trình duyệt",
                         "Thường không cần. Chrome/Edge đang mở thì không đọc được (app sẽ tự bỏ qua); "
                         "nếu cần thì dùng Firefox",
                         lambda par: ttk.Combobox(par, textvariable=self.var_cookies, values=BROWSERS,
                                                  state="readonly", width=14))

    def _page_gif(self, p) -> None:
        g = self.cfg.gif
        b = self.card(p, "Hướng màn hình", "Theo yêu cầu của driver AULA S75 Pro. Video được cắt giữa "
                                           "cho vừa khung; video TikTok là dạng dọc.")
        self.var_orient = self.var(tk.StringVar, g.orientation)
        row = ttk.Frame(b, style="CardInner.TFrame")
        row.pack(anchor="w")
        ttk.Radiobutton(row, text="Dọc  135 × 240 (9:16)", value="portrait", variable=self.var_orient,
                        style="Card.TRadiobutton").pack(side="left", padx=(0, 24))
        ttk.Radiobutton(row, text="Ngang  240 × 135 (16:9)", value="landscape", variable=self.var_orient,
                        style="Card.TRadiobutton").pack(side="left")
        self.var_rotate = self.var(tk.StringVar, f"{g.rotate_landscape}°")
        self.setting_row(p, "Xoay GIF ngang khi gửi",
                         "Màn hình của phím đặt dọc, nên GIF ngang được xoay. Nếu hình bị ngược thì đổi sang 270°",
                         lambda par: ttk.Combobox(par, textvariable=self.var_rotate, values=["90°", "270°"],
                                                  state="readonly", width=8))

        self.section(p, "Chất lượng")
        self.gif_vars = {}

        def spin(key, value, lo, hi, inc=1.0, fmt=None, cls=tk.IntVar):
            v = self.var(cls, value)
            self.gif_vars[key] = v
            return lambda par: ttk.Spinbox(par, from_=lo, to=hi, increment=inc, textvariable=v,
                                           width=8, format=fmt or "")

        self.setting_row(p, "Khung hình / giây", "Cao thì mượt hơn nhưng tốn khung hình và dung lượng",
                         spin("fps", g.fps, 1, 30))
        self.setting_row(p, "Độ dài tối đa (giây)", "Bị giới hạn thêm bởi số khung tối đa ÷ fps",
                         spin("max_seconds", g.max_seconds, 0.5, 60, 0.5, "%.1f", tk.DoubleVar))
        self.setting_row(p, "Bỏ qua đầu video (giây)", "Nhiều video TikTok có đoạn mở đầu không đẹp",
                         spin("skip_seconds", g.skip_seconds, 0, 60, 0.5, "%.1f", tk.DoubleVar))
        self.setting_row(p, "Số màu tối đa", "2–256. Ít màu thì GIF nhẹ hơn",
                         spin("max_colors", g.max_colors, 2, 256, 8))

        self.section(p, "Giới hạn của bàn phím")
        self.setting_row(p, "Số khung hình tối đa",
                         f"Bộ nhớ màn hình chứa tối đa {MAX_FRAMES_LIMIT} khung. Gửi càng nhiều khung càng lâu: "
                         f"60 khung ≈ {_mmss(estimate_seconds(60))}, {MAX_FRAMES_LIMIT} khung ≈ "
                         f"{_mmss(estimate_seconds(MAX_FRAMES_LIMIT))}",
                         spin("max_frames", g.max_frames, 1, MAX_FRAMES_LIMIT))
        self.setting_row(p, "Dung lượng tối đa (KB)",
                         f"Driver nhận dưới 15 MB (tối đa {MAX_KB_LIMIT} KB). Nhỏ hơn thì upload nhanh hơn",
                         spin("max_kb", g.max_kb, 64, MAX_KB_LIMIT, 256))

    def _page_schedule(self, p) -> None:
        c = self.cfg
        self.var_days = self.var(tk.IntVar, c.interval_days)
        self.setting_row(p, "Đổi GIF mỗi", f"Tối thiểu {MIN_INTERVAL_DAYS} ngày để bảo vệ bộ nhớ flash của phím",
                         lambda par: self._with_suffix(par, ttk.Spinbox, "ngày", from_=MIN_INTERVAL_DAYS,
                                                       to=365, textvariable=self.var_days, width=6))
        self.var_hour = self.var(tk.IntVar, c.change_hour)
        self.setting_row(p, "Vào lúc", "Giờ trong ngày sẽ đổi GIF",
                         lambda par: self._with_suffix(par, ttk.Spinbox, "giờ", from_=0, to=23,
                                                       textvariable=self.var_hour, width=6))
        self.section(p, "Chạy ngầm")
        self.var_autostart = tk.BooleanVar(value=autostart.is_enabled())
        self.setting_row(p, "Tự chạy cùng Windows",
                         "Cần bật để GIF tự đổi theo lịch. Tiến trình nền kiểm tra mỗi 15 phút; nếu máy tắt "
                         "đúng giờ đổi, GIF được đổi ở lần bật máy kế tiếp. Phím cần cắm dây USB lúc đổi.",
                         lambda par: ttk.Checkbutton(par, variable=self.var_autostart,
                                                     style="Card.Switch.TCheckbutton",
                                                     command=self.toggle_autostart))

    def _with_suffix(self, parent, cls, suffix, **kw):
        f = ttk.Frame(parent, style="CardInner.TFrame")
        cls(f, **kw).pack(side="left")
        ttk.Label(f, text=suffix, style="Card.TLabel").pack(side="left", padx=(8, 0))
        return f

    def _page_device(self, p) -> None:
        b = self.card(p, "Kết nối", "Màn hình chỉ đổi được khi bàn phím cắm dây USB-C và gạt công tắc sang "
                                    "chế độ có dây. Qua dongle 2.4G hay Bluetooth thì không được.")
        row = ttk.Frame(b, style="CardInner.TFrame")
        row.pack(fill="x")
        self.conn_var = tk.StringVar(value="Chưa kiểm tra")
        ttk.Label(row, textvariable=self.conn_var, style="Card.TLabel", wraplength=520,
                  justify="left").pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Kiểm tra kết nối", command=self.check_connection).pack(side="right")

        self.section(p, "Chế độ gửi")
        b = self.card(p)
        self.var_mode = self.var(tk.StringVar, self.cfg.device.mode)
        ttk.Radiobutton(b, text="USB: gửi GIF lên màn hình AULA S75 Pro", value="usb",
                        variable=self.var_mode, style="Card.TRadiobutton").pack(anchor="w", pady=2)
        ttk.Radiobutton(b, text="Chạy thử: chỉ lưu GIF vào thư mục, không gửi xuống phím",
                        value="dryrun", variable=self.var_mode, style="Card.TRadiobutton").pack(anchor="w", pady=2)
        ttk.Label(b, text="Đến giờ đổi mà phím chưa cắm dây: GIF vẫn được tạo và sẽ tự gửi khi bạn cắm dây.",
                  style="CardMuted.TLabel", wraplength=640, justify="left").pack(anchor="w", pady=(6, 0))

        self.section(p, "Gửi thủ công")
        b = self.card(p, desc="Gửi lại GIF hiện tại lên màn hình mà không tải video mới. "
                              "Mỗi khung mất khoảng 1,5 giây; đừng rút dây khi đang gửi.")
        self.btn_send = ttk.Button(b, text="Gửi GIF hiện tại xuống phím", style="Accent.TButton",
                                   command=self.send_current)
        self.btn_send.pack(anchor="w")
        self.send_progress = ttk.Progressbar(b, mode="determinate")
        self.send_msg = ttk.Label(b, text="", style="CardMuted.TLabel", wraplength=640, justify="left")
        self.send_msg.pack(anchor="w", pady=(8, 0))

    def _page_settings(self, p) -> None:
        self.var_theme = tk.StringVar(value=THEMES.get(self.cfg.theme, THEMES["system"]))
        self.setting_row(p, "Giao diện", "Sáng, tối, hoặc theo chế độ của Windows",
                         lambda par: ttk.Combobox(par, textvariable=self.var_theme, values=list(THEMES.values()),
                                                  state="readonly", width=16))
        self.var_theme.trace_add("write", lambda *_: self._change_theme())
        self.section(p, "Thông tin")
        b = self.card(p)
        from . import __version__
        ttk.Label(b, text=f"AULA S75 GIF Sync {__version__}", style="Card.TLabel").pack(anchor="w")
        ttk.Label(b, text=f"Dữ liệu và log: {OUTPUT_DIR.parent}", style="CardMuted.TLabel").pack(anchor="w")
        ttk.Button(b, text="Mở thư mục dữ liệu",
                   command=lambda: subprocess.Popen(["explorer", str(OUTPUT_DIR.parent)])).pack(
            anchor="w", pady=(8, 0))

    # ============================================================= actions
    def _change_theme(self) -> None:
        inv = {v: k for k, v in THEMES.items()}
        self.cfg.theme = inv.get(self.var_theme.get(), "system")
        save_config(self.cfg)
        self.apply_theme()

    def collect(self) -> None:
        c = self.cfg
        inv = {v: k for k, v in SOURCES.items()}
        c.source = inv.get(self.var_source.get(), "tiktok")
        c.topics = [n for n, v in self.topic_vars.items() if v.get()]
        c.keywords = _lines(self.txt_keywords)
        c.urls = _lines(self.txt_urls)
        c.giphy_api_key = self.var_giphy.get().strip()
        ck = self.var_cookies.get()
        c.cookies_browser = "" if ck == "Không dùng" else ck
        c.interval_days = int(self.var_days.get())
        c.change_hour = int(float(self.var_hour.get()))
        c.gif.orientation = self.var_orient.get()
        for k, v in self.gif_vars.items():
            setattr(c.gif, k, v.get())
        c.device.mode = self.var_mode.get()
        c.gif.rotate_landscape = 270 if self.var_rotate.get().startswith("270") else 90

    def autosave(self) -> None:
        """Kiểu Windows 11: thay đổi được lưu tự động."""
        if self._loading:
            return
        if self._save_job:
            self.after_cancel(self._save_job)
        self._save_job = self.after(600, self.save)

    def save(self) -> bool:
        self._save_job = None
        try:
            self.collect()
        except (ValueError, tk.TclError):
            self.saved_var.set("Có giá trị chưa hợp lệ, chưa lưu")
            return False
        save_config(self.cfg)
        self.saved_var.set("Đã lưu thay đổi")
        self.after(2500, lambda: self.saved_var.set(""))
        return True

    def change_now(self) -> None:
        if not self.save():
            messagebox.showerror("Lỗi", "Có giá trị cài đặt chưa hợp lệ.")
            return
        self.btn_now.state(["disabled"])
        self.progress.configure(mode="indeterminate")
        self.progress.pack(fill="x", pady=(10, 0), before=self.msg)
        self.progress.start(12)
        self.msg.configure(text="Đang bắt đầu...")

        def stage(text):
            self.after(0, lambda: self.msg.configure(text=text))
            if "GIF xuống" in text:
                self.after(0, lambda: self.show_preview(CACHE_DIR / "keyboard.gif"))

        def prog(i, n):
            self.after(0, self._home_prog, i, n)

        def work():
            try:
                msg = run_once(self.cfg, prog, stage)
            except Exception as e:  # noqa: BLE001
                msg = f"Lỗi: {e}"
            self.after(0, lambda: self._done(msg))

        threading.Thread(target=work, daemon=True).start()

    def _home_prog(self, i: int, n: int) -> None:
        if str(self.progress.cget("mode")) != "determinate":
            self.progress.stop()
            self.progress.configure(mode="determinate", maximum=n)
        self.progress.configure(value=i)
        left = (n - i) * 0.11
        self.msg.configure(text=f"Đang gửi xuống bàn phím: {i * 100 // n}%  (còn khoảng {_mmss(left)}). "
                                "Đừng rút dây.")

    def _done(self, msg: str) -> None:
        self.btn_now.state(["!disabled"])
        self.progress.stop()
        self.progress.pack_forget()
        self.msg.configure(text=msg[:600])
        self.refresh_status()
        self.show_preview(CACHE_DIR / "keyboard.gif")

    def toggle_autostart(self) -> None:
        try:
            if self.var_autostart.get():
                autostart.enable()
                self.saved_var.set("Đã bật chạy ngầm")
            else:
                autostart.disable()
                self.saved_var.set("Đã tắt chạy ngầm")
        except OSError as e:
            messagebox.showerror("Lỗi", str(e))

    def _update_kw_hint(self) -> None:
        from .config import Config
        from .sources import tag_variants
        terms = Config(topics=[], keywords=_lines(self.txt_keywords)).search_terms()
        tags = ["#" + (tag_variants(t[1:]) or [t[1:]])[0] for t in terms if t.startswith("#")]
        users = [t for t in terms if t.startswith("@")]
        if not terms:
            self.kw_hint.configure(text="Ví dụ:  #dance   #gaixinh   @khanh")
            return
        parts = []
        if tags:
            parts.append(f"{len(tags)} hashtag: " + "  ".join(tags[:6]) + (" …" if len(tags) > 6 else ""))
        if users:
            parts.append(f"{len(users)} tài khoản: " + "  ".join(users[:6]) + (" …" if len(users) > 6 else ""))
        self.kw_hint.configure(text="   ·   ".join(parts))

    def check_connection(self) -> None:
        kind, text = connection_status()
        icon = {"usb": "✓ ", "dongle": "⚠ ", "none": "✕ "}[kind]
        self.conn_var.set(icon + text)

    def send_current(self) -> None:
        if not self.save():
            return
        if self.cfg.device.mode != "usb":
            messagebox.showinfo("Chế độ chạy thử", "Hãy chọn chế độ USB để gửi GIF xuống phím.")
            return
        kind, text = connection_status()
        if kind != "usb":
            self.check_connection()
            messagebox.showwarning("Chưa cắm dây", text)
            return
        self.btn_send.state(["disabled"])
        self.send_progress.configure(value=0, maximum=1)
        self.send_progress.pack(fill="x", pady=(10, 0), before=self.send_msg)
        self.send_msg.configure(text="Đang gửi...")

        def prog(i, n):
            self.after(0, self._send_prog, i, n)

        def work():
            try:
                msg = upload_current(self.cfg, prog)
            except Exception as e:  # noqa: BLE001
                msg = f"Lỗi: {e}"
            self.after(0, self._send_done, msg)

        threading.Thread(target=work, daemon=True).start()

    def _send_prog(self, i: int, n: int) -> None:
        self.send_progress.configure(value=i, maximum=n)
        self.send_msg.configure(text=f"Đang gửi khối {i}/{n}  ({i * 100 // n}%)")

    def _send_done(self, msg: str) -> None:
        self.btn_send.state(["!disabled"])
        self.send_progress.pack_forget()
        self.send_msg.configure(text=msg[:600])
        self.refresh_status()

    def refresh_status(self) -> None:
        state = load_state()
        self.st_last.set(state.get("last_change", "").replace("T", "  ") if state.get("last_change") else "Chưa có")
        self.st_next.set(f"{next_change_time(self.cfg, state):%Y-%m-%d  %H:%M}")
        self.st_src.set(state.get("last_gif") or "—")
        mode = "USB" if self.cfg.device.mode == "usb" else "Chạy thử (chỉ lưu file)"
        if self.cfg.device.mode == "usb" and state.get("pending_upload"):
            mode += "  ·  GIF đang chờ gửi (cắm dây USB)"
        self.st_mode.set(mode)
        if state.get("last_error") and not self.msg.cget("text"):
            self.msg.configure(text=f"Lỗi gần nhất: {state['last_error'][:400]}")

    def show_preview(self, gif: Path) -> None:
        if self._preview_job:
            self.after_cancel(self._preview_job)
            self._preview_job = None
        if not gif.exists():
            return
        frames, delays = [], []
        with Image.open(gif) as im:
            scale = 300 / max(im.size)  # cạnh dài hiển thị 300 px
            size = (round(im.width * scale), round(im.height * scale))
            for i in range(min(getattr(im, "n_frames", 1), MAX_FRAMES_LIMIT)):
                im.seek(i)
                fr = im.convert("RGB").resize(size, Image.LANCZOS)
                frames.append(ImageTk.PhotoImage(fr))
                delays.append(max(20, im.info.get("duration", 100)))
        self._preview_frames = frames

        def step(i=0):
            self.preview.configure(image=frames[i], text="")
            self._preview_job = self.after(delays[i], step, (i + 1) % len(frames))

        step()


def _mmss(sec: float) -> str:
    m, s = divmod(round(sec), 60)
    return f"{m} phút {s:02d} giây" if m else f"{s} giây"


def _lines(txt: tk.Text) -> list[str]:
    return [l.strip() for l in txt.get("1.0", "end").splitlines() if l.strip()]


def _open(path: Path) -> None:
    if path.exists():
        subprocess.Popen(["notepad.exe", str(path)])


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # chữ nét trên màn hình scale 125%/150%
    except Exception:  # noqa: BLE001
        pass
    App().mainloop()
