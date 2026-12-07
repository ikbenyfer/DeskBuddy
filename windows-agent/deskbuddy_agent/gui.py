"""Tkinter-dashboard + systeemvak-icoon voor de agent."""
from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk

from . import VERSION, actions, autostart, updater
from .config import data_dir
from .server import Agent, local_ips

BG, SIDE, CARD, CARD2, LINE = "#070B16", "#0B1222", "#101A30", "#17233F", "#1E2C4D"
FG, MUTED, DIM = "#EAF6FF", "#8798BD", "#56678C"
CYAN, BLUE, GREEN, RED, AMBER, VIOLET = "#22D3EE", "#3B82F6", "#34D399", "#F87171", "#FBBF24", "#A78BFA"
FONT = ("Segoe UI", 10)
FONT_B = ("Segoe UI Semibold", 10)
H1 = ("Segoe UI Semibold", 20)
H2 = ("Segoe UI Semibold", 13)

PROVIDERS = (
    ("offline", "Offline", "Vaste opdrachten in NL/EN. Geen internet of sleutel nodig.", MUTED),
    ("gemini", "Google Gemini", "Gemini Live of gewone Gemini-modellen met je eigen API-key.", BLUE),
    ("anthropic", "Claude", "Anthropic API. Beste begrip van gewone taal en meerdere stappen.", VIOLET),
    ("openai", "Lokaal / OpenAI", "Ollama, LM Studio of een OpenAI-compatibele server.", GREEN),
)


def robot_image(size: int = 64):
    """Tekent het DeskBuddy-gezichtje (voor venster- en tray-icoon)."""
    from PIL import Image, ImageDraw
    s = size * 4
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((s * .06, s * .12, s * .94, s * .9), radius=s * .22, fill=(10, 15, 28, 255),
                        outline=(34, 211, 238, 255), width=int(s * .05))
    for cx in (s * .34, s * .66):
        d.rounded_rectangle((cx - s * .1, s * .32, cx + s * .1, s * .58), radius=s * .08, fill=(34, 211, 238, 255))
    d.arc((s * .36, s * .5, s * .64, s * .76), 20, 160, fill=(230, 244, 255, 255), width=int(s * .04))
    return img.resize((size, size), Image.LANCZOS)


def _dark_titlebar(root) -> None:
    """Donkere Windows-titelbalk (Windows 10 20H1+/11)."""
    try:
        import ctypes
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        val = ctypes.c_int(1)
        for attr in (20, 19):
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), ctypes.sizeof(val)) == 0:
                break
        col = ctypes.c_int(0x00160B07)  # BGR van BG: titelbalkkleur (Windows 11)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(col), ctypes.sizeof(col))
    except Exception:  # noqa: BLE001
        pass


def _round_rect(cv, x1, y1, x2, y2, r, **kw):
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r,
           x1, y1 + r, x1, y1]
    return cv.create_polygon(pts, smooth=True, **kw)


class Meter(tk.Canvas):
    """Afgeronde voortgangsbalk met naam en waarde."""

    def __init__(self, parent, label: str, color: str):
        super().__init__(parent, height=46, bg=CARD, highlightthickness=0, bd=0)
        self.label, self.color, self.frac, self.text = label, color, 0.0, "–"
        self.bind("<Configure>", lambda e: self.draw())

    def set(self, frac: float, text: str):
        self.frac, self.text = max(0.0, min(1.0, frac)), text
        self.draw()

    def draw(self):
        self.delete("all")
        w = max(self.winfo_width(), 50)
        self.create_text(0, 10, text=self.label, anchor="w", fill=MUTED, font=FONT)
        self.create_text(w, 10, text=self.text, anchor="e", fill=FG, font=FONT_B)
        _round_rect(self, 0, 26, w, 38, 6, fill=CARD2, outline="")
        if self.frac > 0.01:
            _round_rect(self, 0, 26, max(14, w * self.frac), 38, 6, fill=self.color, outline="")


class AgentWindow:
    def __init__(self, agent: Agent, start_hidden: bool = False):
        self.agent = agent
        self.root = tk.Tk()
        self.root.title("DeskBuddy Agent")
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        w, h = min(1100, sw - 40), min(720, sh - 90)  # past ook op kleine/geschaalde schermen
        self.root.geometry("%dx%d+%d+%d" % (w, h, max(0, (sw - w) // 2), max(0, (sh - 60 - h) // 2)))
        self.root.minsize(min(860, w), min(540, h))
        self.root.configure(bg=BG)
        self.tray = None
        self._qr_code = ""
        self._qr_img = None
        self._current = None
        try:
            from PIL import ImageTk
            self._icon = ImageTk.PhotoImage(robot_image(64))
            self._logo = ImageTk.PhotoImage(robot_image(40))
            self.root.iconphoto(True, self._icon)
        except Exception:  # noqa: BLE001
            self._logo = None
        self._style()
        self._build()
        _dark_titlebar(self.root)
        self.root.protocol("WM_DELETE_WINDOW", self.hide)
        self._start_tray()
        if start_hidden and self.tray:
            self.root.withdraw()
        self.root.after(200, self._poll)
        self.root.after(1000, self._tick)
        if agent.config.get("check_updates"):
            threading.Thread(target=self._check_update, daemon=True).start()

    # ---------- stijl ----------
    def _style(self):
        st = ttk.Style(self.root)
        st.theme_use("clam")
        st.configure(".", background=BG, foreground=FG, font=FONT, fieldbackground=CARD2, bordercolor=LINE,
                     lightcolor=CARD2, darkcolor=CARD2)
        st.configure("Card.TFrame", background=CARD)
        st.configure("TFrame", background=BG)
        st.configure("TLabel", background=CARD, foreground=FG)
        st.configure("Muted.TLabel", background=CARD, foreground=MUTED)
        st.configure("H.TLabel", background=CARD, foreground=FG, font=H2)
        st.configure("Big.TLabel", background=CARD, foreground=CYAN, font=("Segoe UI Semibold", 30))
        st.configure("TCheckbutton", background=CARD, foreground=FG, indicatorbackground=CARD2, indicatorforeground=CYAN)
        st.map("TCheckbutton", background=[("active", CARD)], indicatorbackground=[("selected", CARD2)])
        st.configure("Accent.TButton", background=BLUE, foreground="white", borderwidth=0, padding=(16, 8), font=FONT_B)
        st.map("Accent.TButton", background=[("active", CYAN), ("disabled", CARD2)])
        st.configure("Danger.TButton", background="#B91C1C", foreground="white", borderwidth=0, padding=(14, 8), font=FONT_B)
        st.map("Danger.TButton", background=[("active", RED)])
        st.configure("TButton", background=CARD2, foreground=FG, borderwidth=0, padding=(12, 7))
        st.map("TButton", background=[("active", LINE)])
        st.configure("Treeview", background=CARD, fieldbackground=CARD, foreground=FG, rowheight=30, borderwidth=0)
        st.map("Treeview", background=[("selected", CARD2)], foreground=[("selected", CYAN)])
        st.configure("Treeview.Heading", background=CARD, foreground=MUTED, borderwidth=0, font=FONT_B)
        st.configure("TEntry", fieldbackground=CARD2, foreground=FG, insertcolor=CYAN, padding=7, borderwidth=0)
        st.configure("TCombobox", fieldbackground=CARD2, foreground=FG, background=CARD2, arrowcolor=CYAN, padding=6)
        st.map("TCombobox", fieldbackground=[("readonly", CARD2)], foreground=[("readonly", FG)])
        self.root.option_add("*TCombobox*Listbox.background", CARD2)
        self.root.option_add("*TCombobox*Listbox.foreground", FG)
        self.root.option_add("*TCombobox*Listbox.selectBackground", BLUE)
        st.configure("Vertical.TScrollbar", background=CARD2, troughcolor=CARD, borderwidth=0, arrowcolor=MUTED)

    def card(self, parent, **pack):
        f = ttk.Frame(parent, style="Card.TFrame", padding=18)
        f.pack(**pack)
        return f

    def page_title(self, page, title, sub):
        tk.Label(page, text=title, bg=BG, fg=FG, font=H1).pack(anchor="w")
        tk.Label(page, text=sub, bg=BG, fg=MUTED, font=FONT).pack(anchor="w", pady=(0, 14))

    # ---------- layout ----------
    def _build(self):
        side = tk.Frame(self.root, bg=SIDE, width=210)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        brand = tk.Frame(side, bg=SIDE)
        brand.pack(fill="x", padx=18, pady=(20, 24))
        if self._logo:
            tk.Label(brand, image=self._logo, bg=SIDE).pack(side="left")
        bt = tk.Frame(brand, bg=SIDE)
        bt.pack(side="left", padx=10)
        tk.Label(bt, text="DeskBuddy", bg=SIDE, fg=FG, font=("Segoe UI Semibold", 14)).pack(anchor="w")
        tk.Label(bt, text="Agent v" + VERSION, bg=SIDE, fg=DIM, font=("Segoe UI", 9)).pack(anchor="w")

        self.main = tk.Frame(self.root, bg=BG)
        self.main.pack(side="left", fill="both", expand=True)
        top = tk.Frame(self.main, bg=BG)
        top.pack(fill="x", padx=26, pady=(18, 0))
        self.status_lbl = tk.Label(top, text="●  Server start…", bg=CARD, fg=AMBER, font=FONT_B, padx=12, pady=5)
        self.status_lbl.pack(side="left")
        self.ai_lbl = tk.Label(top, text="", bg=CARD, fg=MUTED, font=FONT, padx=12, pady=5)
        self.ai_lbl.pack(side="left", padx=8)
        self.pause_btn = ttk.Button(top, text="⏸  Noodstop / pauze", style="Danger.TButton", command=self.toggle_pause)
        self.pause_btn.pack(side="right")
        self.update_lbl = tk.Label(self.main, text="", bg=BG, fg=GREEN, cursor="hand2", font=FONT_B)
        self.update_lbl.pack(fill="x", padx=26, pady=(6, 0))

        body = tk.Frame(self.main, bg=BG)
        body.pack(fill="both", expand=True, padx=26, pady=(6, 20))
        self.pages, self.nav = {}, {}
        items = (("dash", "◉   Dashboard"), ("dev", "▣   Apparaten"), ("act", "◈   Toegestane acties"),
                 ("ai", "✦   AI-brein"), ("set", "⚙   Instellingen"))
        for key, label in items:
            self.pages[key] = tk.Frame(body, bg=BG)
            b = tk.Label(side, text=label, bg=SIDE, fg=MUTED, font=("Segoe UI", 11), anchor="w", padx=18, pady=10,
                         cursor="hand2")
            b.pack(fill="x", padx=10, pady=1)
            b.bind("<Button-1>", lambda e, k=key: self.show_page(k))
            b.bind("<Enter>", lambda e, k=key: self._nav_hover(k, True))
            b.bind("<Leave>", lambda e, k=key: self._nav_hover(k, False))
            self.nav[key] = b
        tk.Label(side, text="Alleen gekoppelde telefoons\nmogen opdrachten sturen.\nAlles is versleuteld (TLS).",
                 bg=SIDE, fg=DIM, font=("Segoe UI", 9), justify="left").pack(side="bottom", anchor="w", padx=22, pady=18)
        self._build_dash()
        self._build_devices()
        self._build_actions()
        self._build_ai()
        self._build_settings()
        self.show_page("dash")

    def _nav_hover(self, key, on):
        if key != self._current:
            self.nav[key].configure(bg=CARD if on else SIDE)

    def show_page(self, key):
        for k, p in self.pages.items():
            p.pack_forget()
            self.nav[k].configure(bg=SIDE, fg=MUTED)
        self.pages[key].pack(fill="both", expand=True)
        self.nav[key].configure(bg=CARD2, fg=CYAN)
        self._current = key

    def _build_dash(self):
        page = self.pages["dash"]
        left = ttk.Frame(page)
        left.pack(side="left", fill="y", padx=(0, 14))
        pair = self.card(left, fill="both", expand=True)
        ttk.Label(pair, text="Koppel je telefoon", style="H.TLabel").pack(anchor="w")
        ttk.Label(pair, text="In de app: Instellingen → Scan QR", style="Muted.TLabel").pack(anchor="w")
        qr_wrap = tk.Frame(pair, bg="white", padx=6, pady=6)
        qr_wrap.pack(pady=12)
        self.qr_lbl = tk.Label(qr_wrap, bg="white")
        self.qr_lbl.pack()
        ttk.Label(pair, text="of vul de code handmatig in", style="Muted.TLabel").pack(anchor="w")
        self.code_lbl = ttk.Label(pair, text="--- ---", style="Big.TLabel")
        self.code_lbl.pack(anchor="w")
        self.code_timer = ttk.Label(pair, text="", style="Muted.TLabel")
        self.code_timer.pack(anchor="w")
        self.ip_lbl = ttk.Label(pair, text="", style="TLabel", wraplength=250, justify="left")
        self.ip_lbl.pack(anchor="w", pady=(8, 0))
        ttk.Button(pair, text="↻  Nieuwe code", command=self._new_code).pack(anchor="w", pady=(10, 0))

        right = ttk.Frame(page)
        right.pack(side="left", fill="both", expand=True)
        stats = self.card(right, fill="x")
        head = ttk.Frame(stats, style="Card.TFrame")
        head.pack(fill="x")
        ttk.Label(head, text="Deze pc", style="H.TLabel").pack(side="left")
        self.conn_lbl = ttk.Label(head, text="Geen telefoon verbonden", style="Muted.TLabel")
        self.conn_lbl.pack(side="right")
        grid = ttk.Frame(stats, style="Card.TFrame")
        grid.pack(fill="x", pady=(8, 0))
        self.bars = {}
        for i, (key, label, col) in enumerate((("cpu", "Processor", CYAN), ("ram", "Werkgeheugen", BLUE),
                                               ("disk", "Schijf C:", GREEN), ("temp", "Temperatuur", AMBER))):
            m = Meter(grid, label, col)
            m.grid(row=i // 2, column=i % 2, sticky="we", padx=(0, 12) if i % 2 == 0 else (12, 0), pady=4)
            self.bars[key] = m
        grid.columnconfigure(0, weight=1, uniform="m")
        grid.columnconfigure(1, weight=1, uniform="m")

        logc = self.card(right, fill="both", expand=True, pady=(14, 0))
        lh = ttk.Frame(logc, style="Card.TFrame")
        lh.pack(fill="x")
        ttk.Label(lh, text="Live: opdrachten & acties", style="H.TLabel").pack(side="left")
        ttk.Button(lh, text="Wissen", command=self._clear_log).pack(side="right")
        self.log = tk.Text(logc, bg=CARD, fg=FG, bd=0, highlightthickness=0, font=("Cascadia Mono", 10), wrap="word",
                           height=10, spacing1=3, spacing3=3, padx=2)
        self.log.pack(fill="both", expand=True, pady=(8, 0))
        for tag, col in (("ok", GREEN), ("fail", RED), ("warn", AMBER), ("cmd", CYAN), ("reply", VIOLET),
                         ("run", BLUE), ("info", MUTED)):
            self.log.tag_configure(tag, foreground=col)
        self.log.configure(state="disabled")

    def _clear_log(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    def _build_devices(self):
        page = self.pages["dev"]
        self.page_title(page, "Apparaten", "Alleen deze telefoons mogen DeskBuddy opdrachten geven.")
        c = self.card(page, fill="both", expand=True)
        self.dev_tree = ttk.Treeview(c, columns=("name", "status", "paired", "seen"), show="headings", height=10)
        for col, txt, w in (("name", "Apparaat", 240), ("status", "Status", 140), ("paired", "Gekoppeld op", 170),
                            ("seen", "Laatst gezien", 170)):
            self.dev_tree.heading(col, text=txt, anchor="w")
            self.dev_tree.column(col, width=w, anchor="w")
        self.dev_tree.pack(fill="both", expand=True, pady=(0, 12))
        ttk.Button(c, text="Ontkoppel geselecteerd apparaat", style="Danger.TButton", command=self._unpair).pack(anchor="w")

    def _build_actions(self):
        page = self.pages["act"]
        self.page_title(page, "Toegestane acties",
                        "DeskBuddy voert alleen deze acties uit, nooit willekeurige commando's. ⚠ = altijd eerst bevestigen.")
        c = self.card(page, fill="both", expand=True)
        canvas = tk.Canvas(c, bg=CARD, highlightthickness=0)
        sb = ttk.Scrollbar(c, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas, style="Card.TFrame")
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        canvas.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(int(-e.delta / 120), "units")
                        if self._current == "act" else None)
        disabled = set(self.agent.config.get("disabled_actions") or [])
        self.act_vars = {}
        cats = {}
        for a in actions.REGISTRY.values():
            cats.setdefault(a.category, []).append(a)
        r = 0
        for cat in sorted(cats):
            ttk.Label(inner, text=cat.capitalize(), style="H.TLabel").grid(row=r, column=0, sticky="w", pady=(12, 4))
            r += 1
            for a in sorted(cats[cat], key=lambda x: x.name):
                v = tk.BooleanVar(value=a.name not in disabled)
                self.act_vars[a.name] = v
                ttk.Checkbutton(inner, text="%s%s — %s" % ("⚠ " if a.risk == "confirm" else "", a.name, a.description),
                                variable=v, command=self._save_actions).grid(row=r, column=0, sticky="w", pady=1)
                r += 1

    # ---------- AI ----------
    def _build_ai(self):
        page = self.pages["ai"]
        self.page_title(page, "AI-brein", "Kies wie DeskBuddy laat nadenken. Sleutels blijven op deze pc; ook in te stellen vanuit de app.")
        ai = self.agent.config.ai()
        self.ai_provider = tk.StringVar(value=ai["provider"])
        cards = tk.Frame(page, bg=BG)
        cards.pack(fill="x")
        self.prov_cards = {}
        for i, (key, title, desc, col) in enumerate(PROVIDERS):
            f = tk.Frame(cards, bg=CARD, highlightthickness=2, highlightbackground=CARD, cursor="hand2", padx=14, pady=12)
            f.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 10, 0))
            cards.columnconfigure(i, weight=1, uniform="p")
            t = tk.Label(f, text=title, bg=CARD, fg=FG, font=FONT_B, anchor="w")
            t.pack(fill="x")
            dot = tk.Frame(f, bg=col, height=3)
            dot.pack(fill="x", pady=6)
            d = tk.Label(f, text=desc, bg=CARD, fg=MUTED, font=("Segoe UI", 9), wraplength=170, justify="left", anchor="w")
            d.pack(fill="x")
            f.bind("<Configure>", lambda e, lbl=d: lbl.configure(wraplength=max(120, e.width - 32)), add="+")
            for wdg in (f, t, d, dot):
                wdg.bind("<Button-1>", lambda e, k=key: self._pick_provider(k))
            self.prov_cards[key] = f

        self.ai_form = self.card(page, fill="both", expand=True, pady=(14, 0))
        self.ai_fields = {}
        self.ai_sections = {}

        def section(key):
            fr = ttk.Frame(self.ai_form, style="Card.TFrame")
            self.ai_sections[key] = fr
            return fr

        def field(parent, row, key, label, secret=False, hint=""):
            ttk.Label(parent, text=label, style="Muted.TLabel").grid(row=row, column=0, sticky="w", pady=6)
            e = ttk.Entry(parent, width=52, show="•" if secret else "")
            if not secret:
                e.insert(0, ai.get(key, ""))
            e.grid(row=row, column=1, sticky="w", padx=10)
            ttk.Label(parent, text=("✓ opgeslagen — leeg laten om te houden" if secret and ai.get(key) else hint),
                      style="Muted.TLabel").grid(row=row, column=2, sticky="w")
            self.ai_fields[key] = e
            return e

        s = section("offline")
        ttk.Label(s, text="Offline brein", style="H.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(s, text="Begrijpt veelgebruikte zinnen zoals \"open Spotify\", \"zet het volume op 30\" of \"ik wil gamen\".\n"
                          "Werkt altijd, ook als een online AI wegvalt.", style="Muted.TLabel",
                  justify="left").grid(row=1, column=0, columnspan=3, sticky="w", pady=6)

        s = section("gemini")
        ttk.Label(s, text="Google Gemini", style="H.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
        field(s, 1, "gemini_api_key", "API-key", secret=True, hint="maak er een op aistudio.google.com")
        ttk.Label(s, text="Model", style="Muted.TLabel").grid(row=2, column=0, sticky="w", pady=6)
        self.gem_model = ttk.Combobox(s, width=50, values=[ai.get("gemini_model", "")])
        self.gem_model.set(ai.get("gemini_model", ""))
        self.gem_model.grid(row=2, column=1, sticky="w", padx=10)
        self.ai_fields["gemini_model"] = self.gem_model
        ttk.Button(s, text="↻  Modellen ophalen", command=self._fetch_models).grid(row=2, column=2, sticky="w")
        ttk.Label(s, text="Modellen met 'live' gebruiken de Gemini Live API (realtime). DeskBuddy gebruikt de tekst/transcriptie;\n"
                          "je telefoon spreekt het antwoord uit. Andere Gemini-modellen gaan via de gewone API.",
                  style="Muted.TLabel", justify="left").grid(row=3, column=0, columnspan=3, sticky="w", pady=(6, 0))

        s = section("anthropic")
        ttk.Label(s, text="Claude (Anthropic)", style="H.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
        field(s, 1, "anthropic_api_key", "API-key", secret=True, hint="console.anthropic.com")
        field(s, 2, "anthropic_model", "Model")
        ttk.Label(s, text="Denkdiepte", style="Muted.TLabel").grid(row=3, column=0, sticky="w", pady=6)
        eff = ttk.Combobox(s, width=20, state="readonly", values=["low", "medium", "high"])
        eff.set(ai.get("anthropic_effort", "low"))
        eff.grid(row=3, column=1, sticky="w", padx=10)
        self.ai_fields["anthropic_effort"] = eff

        s = section("openai")
        ttk.Label(s, text="Lokaal of OpenAI-compatibel", style="H.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
        field(s, 1, "openai_base_url", "Server-URL", hint="Ollama: http://localhost:11434/v1")
        field(s, 2, "openai_model", "Model", hint="met tool-ondersteuning, bijv. qwen2.5")
        field(s, 3, "openai_api_key", "API-key", secret=True, hint="optioneel")

        bar = ttk.Frame(self.ai_form, style="Card.TFrame")
        bar.pack(side="bottom", fill="x", pady=(14, 0))
        ttk.Button(bar, text="Opslaan", style="Accent.TButton", command=self._save_ai).pack(side="left")
        ttk.Button(bar, text="Verbinding testen", command=self._test_ai).pack(side="left", padx=10)
        self.ai_status = ttk.Label(bar, text="", style="Muted.TLabel", wraplength=520, justify="left")
        self.ai_status.pack(side="left", padx=6)
        self._pick_provider(ai["provider"])

    def _pick_provider(self, key):
        self.ai_provider.set(key)
        colors = {p[0]: p[3] for p in PROVIDERS}
        for k, f in self.prov_cards.items():
            f.configure(highlightbackground=colors[k] if k == key else CARD)
        for s in self.ai_sections.values():
            s.pack_forget()
        self.ai_sections[key].pack(fill="x", anchor="n")
        self._refresh_ai_badge()

    def _refresh_ai_badge(self):
        ai = self.agent.config.ai()
        p = ai.get("provider", "offline")
        name = {"offline": "Offline brein", "gemini": "Gemini · " + ai.get("gemini_model", ""),
                "anthropic": "Claude · " + ai.get("anthropic_model", ""),
                "openai": "Lokaal · " + ai.get("openai_model", "")}.get(p, p)
        self.ai_lbl.configure(text="✦  " + name)

    def _set_ai_status(self, text, ok=None):
        self.ai_status.configure(text=text, foreground=GREEN if ok else (RED if ok is False else MUTED))

    def _fetch_models(self):
        key = self.ai_fields["gemini_api_key"].get().strip() or self.agent.config.ai().get("gemini_api_key")
        if not key:
            self._set_ai_status("Vul eerst een Gemini API-key in.", False)
            return
        self._set_ai_status("Modellen ophalen…")

        def work():
            from .brain.llm_gemini import list_models
            try:
                models = list_models(key)
                names = [m["name"] + ("   (Live)" if m["live"] else "") for m in models]

                def done():
                    self.gem_model.configure(values=names)
                    live = sum(1 for m in models if m["live"])
                    self._set_ai_status("%d modellen gevonden, waarvan %d Live. Kies er een in de lijst." % (len(models), live), True)
                self.root.after(0, done)
            except Exception as e:  # noqa: BLE001
                err = str(e)
                self.root.after(0, lambda: self._set_ai_status("Ophalen mislukt: %s" % err, False))
        threading.Thread(target=work, daemon=True).start()

    def _test_ai(self):
        self._save_ai(quiet=True)
        self._set_ai_status("Testen…")

        def work():
            ok, text = self.agent.test_ai()
            self.root.after(0, lambda: self._set_ai_status(("✓ " if ok else "✗ ") + text, ok))
        threading.Thread(target=work, daemon=True).start()

    def _build_settings(self):
        page = self.pages["set"]
        self.page_title(page, "Instellingen", "Algemene instellingen van de DeskBuddy Agent op deze pc.")
        c = self.card(page, fill="both", expand=True)
        ttk.Label(c, text="Pc-naam (zichtbaar in de app)", style="Muted.TLabel").grid(row=1, column=0, sticky="w", pady=6)
        self.name_entry = ttk.Entry(c, width=30)
        self.name_entry.insert(0, self.agent.config.get("pc_name"))
        self.name_entry.grid(row=1, column=1, sticky="w", padx=10)
        ttk.Button(c, text="Opslaan", command=self._save_name).grid(row=1, column=2, sticky="w")
        try:
            on = autostart.is_enabled()
        except Exception:  # noqa: BLE001
            on = False
        self.auto_var = tk.BooleanVar(value=on)
        ttk.Checkbutton(c, text="Automatisch starten met Windows (in het systeemvak)", variable=self.auto_var,
                        command=self._toggle_autostart).grid(row=2, column=0, columnspan=3, sticky="w", pady=6)
        self.upd_var = tk.BooleanVar(value=bool(self.agent.config.get("check_updates")))
        ttk.Checkbutton(c, text="Controleren op updates", variable=self.upd_var,
                        command=lambda: self.agent.config.set("check_updates", self.upd_var.get())).grid(row=3, column=0, columnspan=3, sticky="w")
        ttk.Button(c, text="Datamap openen", command=lambda: os.startfile(data_dir())).grid(row=4, column=0, sticky="w", pady=14)
        ttk.Label(c, text="Poort %d (WebSocket over TLS) · discovery UDP 47810\nCertificaat-vingerafdruk: %s"
                  % (self.agent.port, self._fmt_fp()), style="Muted.TLabel", justify="left").grid(row=5, column=0, columnspan=3, sticky="w")
        ttk.Button(c, text="Agent afsluiten", style="Danger.TButton", command=self.quit).grid(row=6, column=0, sticky="w", pady=18)

    def _fmt_fp(self):
        fp = self.agent.fingerprint
        return ":".join(fp[i:i + 2] for i in range(0, 32, 2)) + "…"

    # ---------- acties ----------
    def _new_code(self):
        self.agent.pairing.rotate()
        self._qr_code = ""

    def _save_actions(self):
        disabled = [n for n, v in self.act_vars.items() if not v.get()]
        self.agent.config.set("disabled_actions", disabled)

    def _save_ai(self, quiet: bool = False):
        vals = {"provider": self.ai_provider.get()}
        for k, e in self.ai_fields.items():
            v = e.get().strip()
            if k == "gemini_model":
                v = v.split()[0] if v else ""
            if k.endswith("api_key") and not v:
                continue
            vals[k] = v
        self.agent.config.update_ai(vals)
        for c in self.agent.clients:
            c.session.reset()
        self.agent.call(self.agent.restart_voice)
        for k, e in self.ai_fields.items():
            if k.endswith("api_key"):
                e.delete(0, "end")
        self._refresh_ai_badge()
        if not quiet:
            self._set_ai_status("✓ Opgeslagen. DeskBuddy gebruikt nu: %s" % self.ai_lbl.cget("text").strip("✦ "), True)

    def _save_name(self):
        n = self.name_entry.get().strip()
        if n:
            self.agent.config.set("pc_name", n[:40])
            self._qr_code = ""

    def _toggle_autostart(self):
        try:
            autostart.set_enabled(self.auto_var.get())
            self.agent.config.set("autostart", self.auto_var.get())
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("DeskBuddy", "Kon autostart niet instellen: %s" % e)

    def _unpair(self):
        sel = self.dev_tree.selection()
        if not sel:
            return
        if messagebox.askyesno("DeskBuddy", "Dit apparaat ontkoppelen? Het kan daarna geen opdrachten meer sturen."):
            self.agent.call(self.agent.unpair, sel[0])
            self.root.after(500, self._refresh_devices)

    def toggle_pause(self):
        paused = not bool(self.agent.config.get("paused"))
        self.agent.config.set("paused", paused)
        if paused:
            self.agent.call(self.agent.stop_all)
        self._log("DeskBuddy %s" % ("gepauzeerd — er worden geen opdrachten uitgevoerd" if paused else "hervat"), "warn")
        self._refresh_pause()

    def _refresh_pause(self):
        paused = bool(self.agent.config.get("paused"))
        self.pause_btn.configure(text="▶  Hervat DeskBuddy" if paused else "⏸  Noodstop / pauze",
                                 style="Accent.TButton" if paused else "Danger.TButton")

    # ---------- updates ----------
    def _poll(self):
        try:
            while True:
                kind, data = self.agent.events.get_nowait()
                if kind == "log":
                    self._log("[%s] %s" % (data["time"], data["text"]), data.get("level", "info"))
                elif kind == "status":
                    self._show_status(data)
                elif kind == "ai_changed":
                    self._refresh_ai_badge()
                elif kind in ("devices", "pair_rotated"):
                    self._refresh_devices()
                    self._qr_code = ""
                elif kind == "server":
                    if data.get("running"):
                        self.status_lbl.configure(text="●  Server actief", fg=GREEN)
                    else:
                        self.status_lbl.configure(text="●  " + (data.get("error") or "Server gestopt"), fg=RED)
        except queue.Empty:
            pass
        self.root.after(200, self._poll)

    def _tick(self):
        code = self.agent.pairing.code
        if code != self._qr_code:
            self._qr_code = code
            self.code_lbl.configure(text="%s %s" % (code[:3], code[3:]))
            self._render_qr()
            self.ip_lbl.configure(text="Pc: %s\nIP: %s\nPoort: %d" % (self.agent.config.get("pc_name"),
                                                                      ", ".join(local_ips()), self.agent.port))
        s = self.agent.pairing.seconds_left()
        self.code_timer.configure(text="Code verloopt over %d:%02d" % (s // 60, s % 60))
        self._refresh_pause()
        self.root.after(1000, self._tick)

    def _render_qr(self):
        try:
            import qrcode
            from PIL import ImageTk
            img = qrcode.make(self.agent.pair_payload(), box_size=5, border=2).convert("RGB")
            side = 240 if self.root.winfo_screenheight() >= 800 else 180  # kleiner op lage schermen
            img = img.resize((side, side), 0)
            self._qr_img = ImageTk.PhotoImage(img)
            self.qr_lbl.configure(image=self._qr_img)
        except Exception as e:  # noqa: BLE001
            self.qr_lbl.configure(text="QR niet beschikbaar: %s" % e)

    def _show_status(self, s):
        self.bars["cpu"].set(s["cpu"] / 100, "%d%%" % round(s["cpu"]))
        self.bars["ram"].set(s["ram"] / 100, "%.1f / %.0f GB" % (s["ram_used_gb"], s["ram_total_gb"]))
        if s.get("disk"):
            self.bars["disk"].set(s["disk"]["percent"] / 100, "%.0f GB vrij" % s["disk"]["free_gb"])
        t = s.get("temp")
        self.bars["temp"].set((t or 0) / 100, ("%.0f °C" % t) if t is not None else "niet beschikbaar")
        n = len(self.agent.clients_info())
        names = ", ".join(c["name"] for c in self.agent.clients_info())
        self.conn_lbl.configure(text=("🟢  %s" % names) if n else "Geen telefoon verbonden")
        if self.tray:
            try:
                self.tray.title = "DeskBuddy Agent — %s" % ("%d verbonden" % n if n else "wacht op telefoon")
            except Exception:  # noqa: BLE001
                pass

    def _refresh_devices(self):
        online = {c["device_id"] for c in self.agent.clients_info()}
        self.dev_tree.delete(*self.dev_tree.get_children())
        for did, d in (self.agent.config.get("devices") or {}).items():
            self.dev_tree.insert("", "end", iid=did, values=(d.get("name"), "🟢 verbonden" if did in online else "⚪ offline",
                                                             d.get("paired_at", ""), d.get("last_seen", "")))

    def _log(self, text, level="info"):
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n", level)
        lines = int(self.log.index("end-1c").split(".")[0])
        if lines > 500:
            self.log.delete("1.0", "%d.0" % (lines - 500))
        self.log.see("end")
        self.log.configure(state="disabled")

    def _check_update(self):
        info = updater.check()
        if info:
            def show():
                self.update_lbl.configure(text="⬆  Nieuwe versie %s beschikbaar — klik om te downloaden" % info["version"])
                self.update_lbl.bind("<Button-1>", lambda e: webbrowser.open(info["exe_url"] or info["url"]))
            self.root.after(0, show)

    # ---------- tray ----------
    def _start_tray(self):
        try:
            import pystray
        except Exception:  # noqa: BLE001
            return
        menu = pystray.Menu(pystray.MenuItem("Openen", lambda: self.root.after(0, self.show), default=True),
                            pystray.MenuItem("Pauzeren / hervatten", lambda: self.root.after(0, self.toggle_pause)),
                            pystray.MenuItem("Afsluiten", lambda: self.root.after(0, self.quit)))
        self.tray = pystray.Icon("DeskBuddy", robot_image(64), "DeskBuddy Agent", menu)
        threading.Thread(target=self.tray.run, daemon=True).start()

    def show(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def hide(self):
        if self.tray:
            self.root.withdraw()
        else:
            self.root.iconify()

    def quit(self):
        if self.tray:
            self.tray.stop()
        self.root.destroy()

    def run(self):
        self._refresh_devices()
        self._refresh_ai_badge()
        self.root.mainloop()
