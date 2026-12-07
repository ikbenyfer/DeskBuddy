"""Tkinter-dashboard + systeemvak-icoon voor de agent."""
from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk
from typing import Optional

from . import VERSION, actions, autostart, updater
from .config import data_dir
from .server import Agent, local_ips

BG, CARD, CARD2, FG, MUTED = "#0A0F1C", "#121A2E", "#18233D", "#E6F4FF", "#7D8FB3"
CYAN, BLUE, GREEN, RED, AMBER = "#22D3EE", "#3B82F6", "#34D399", "#F87171", "#FBBF24"
FONT = ("Segoe UI", 10)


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


class AgentWindow:
    def __init__(self, agent: Agent, start_hidden: bool = False):
        self.agent = agent
        self.root = tk.Tk()
        self.root.title("DeskBuddy Agent")
        self.root.geometry("1040x700")
        self.root.minsize(900, 600)
        self.root.configure(bg=BG)
        self.tray = None
        self._qr_code = ""
        self._qr_img = None
        try:
            from PIL import ImageTk
            self._icon = ImageTk.PhotoImage(robot_image(64))
            self.root.iconphoto(True, self._icon)
        except Exception:  # noqa: BLE001
            pass
        self._style()
        self._build()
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
        st.configure(".", background=BG, foreground=FG, font=FONT, fieldbackground=CARD2, bordercolor=CARD2)
        st.configure("TNotebook", background=BG, borderwidth=0)
        st.configure("TNotebook.Tab", background=CARD, foreground=MUTED, padding=(16, 8), borderwidth=0)
        st.map("TNotebook.Tab", background=[("selected", CARD2)], foreground=[("selected", CYAN)])
        st.configure("Card.TFrame", background=CARD)
        st.configure("TFrame", background=BG)
        st.configure("TLabel", background=CARD, foreground=FG)
        st.configure("Muted.TLabel", background=CARD, foreground=MUTED)
        st.configure("H.TLabel", background=CARD, foreground=CYAN, font=("Segoe UI Semibold", 12))
        st.configure("Big.TLabel", background=CARD, foreground=FG, font=("Segoe UI Semibold", 26))
        st.configure("TCheckbutton", background=CARD, foreground=FG)
        st.map("TCheckbutton", background=[("active", CARD)])
        st.configure("TRadiobutton", background=CARD, foreground=FG)
        st.map("TRadiobutton", background=[("active", CARD)])
        st.configure("Accent.TButton", background=BLUE, foreground="white", borderwidth=0, padding=(12, 6))
        st.map("Accent.TButton", background=[("active", CYAN)])
        st.configure("Danger.TButton", background=RED, foreground="white", borderwidth=0, padding=(12, 6))
        st.configure("TButton", background=CARD2, foreground=FG, borderwidth=0, padding=(10, 5))
        st.map("TButton", background=[("active", BLUE)])
        for name, col in (("Cpu", CYAN), ("Ram", BLUE), ("Disk", GREEN), ("Temp", AMBER)):
            st.configure("%s.Horizontal.TProgressbar" % name, troughcolor=CARD2, background=col, borderwidth=0, thickness=10)
        st.configure("Treeview", background=CARD, fieldbackground=CARD, foreground=FG, rowheight=24, borderwidth=0)
        st.configure("Treeview.Heading", background=CARD2, foreground=MUTED, borderwidth=0)
        st.configure("TEntry", fieldbackground=CARD2, foreground=FG, insertcolor=FG)
        st.configure("TCombobox", fieldbackground=CARD2, foreground=FG, background=CARD2)

    def card(self, parent, **pack):
        f = ttk.Frame(parent, style="Card.TFrame", padding=14)
        f.pack(**pack)
        return f

    # ---------- layout ----------
    def _build(self):
        top = tk.Frame(self.root, bg=BG)
        top.pack(fill="x", padx=16, pady=(14, 6))
        tk.Label(top, text="🤖  DeskBuddy Agent", bg=BG, fg=FG, font=("Segoe UI Semibold", 18)).pack(side="left")
        tk.Label(top, text="v" + VERSION, bg=BG, fg=MUTED, font=FONT).pack(side="left", padx=8, pady=(6, 0))
        self.pause_btn = ttk.Button(top, text="⏸  Pauzeer DeskBuddy", style="Danger.TButton", command=self.toggle_pause)
        self.pause_btn.pack(side="right")
        self.status_lbl = tk.Label(top, text="● Server start…", bg=BG, fg=AMBER, font=("Segoe UI Semibold", 11))
        self.status_lbl.pack(side="right", padx=14)
        self.update_lbl = tk.Label(self.root, text="", bg=BG, fg=GREEN, cursor="hand2", font=FONT)
        self.update_lbl.pack(fill="x", padx=16)

        nb = ttk.Notebook(self.root)
        nb.pack(fill="both", expand=True, padx=16, pady=(4, 16))
        self.tab_dash = ttk.Frame(nb)
        self.tab_dev = ttk.Frame(nb)
        self.tab_act = ttk.Frame(nb)
        self.tab_ai = ttk.Frame(nb)
        self.tab_set = ttk.Frame(nb)
        nb.add(self.tab_dash, text="Dashboard")
        nb.add(self.tab_dev, text="Apparaten")
        nb.add(self.tab_act, text="Toegestane acties")
        nb.add(self.tab_ai, text="AI-instellingen")
        nb.add(self.tab_set, text="Instellingen")
        self._build_dash()
        self._build_devices()
        self._build_actions()
        self._build_ai()
        self._build_settings()

    def _build_dash(self):
        left = ttk.Frame(self.tab_dash)
        left.pack(side="left", fill="y", padx=(0, 12), pady=12)
        pair = self.card(left, fill="x")
        ttk.Label(pair, text="Koppel je telefoon", style="H.TLabel").pack(anchor="w")
        ttk.Label(pair, text="Scan deze QR-code in de DeskBuddy-app", style="Muted.TLabel").pack(anchor="w")
        self.qr_lbl = tk.Label(pair, bg="white")
        self.qr_lbl.pack(pady=10)
        ttk.Label(pair, text="of vul handmatig in:", style="Muted.TLabel").pack(anchor="w")
        self.code_lbl = ttk.Label(pair, text="------", style="Big.TLabel")
        self.code_lbl.pack(anchor="w")
        self.code_timer = ttk.Label(pair, text="", style="Muted.TLabel")
        self.code_timer.pack(anchor="w")
        self.ip_lbl = ttk.Label(pair, text="", style="TLabel", wraplength=260)
        self.ip_lbl.pack(anchor="w", pady=(6, 0))
        ttk.Button(pair, text="Nieuwe code", command=self._new_code).pack(anchor="w", pady=(8, 0))

        right = ttk.Frame(self.tab_dash)
        right.pack(side="left", fill="both", expand=True, pady=12)
        stats = self.card(right, fill="x")
        ttk.Label(stats, text="Deze pc", style="H.TLabel").grid(row=0, column=0, sticky="w", columnspan=3)
        self.bars = {}
        for i, (key, label, style) in enumerate((("cpu", "CPU", "Cpu"), ("ram", "RAM", "Ram"),
                                                 ("disk", "Schijf C:", "Disk"), ("temp", "Temperatuur", "Temp"))):
            ttk.Label(stats, text=label, style="Muted.TLabel", width=12).grid(row=i + 1, column=0, sticky="w", pady=4)
            bar = ttk.Progressbar(stats, style="%s.Horizontal.TProgressbar" % style, maximum=100, length=360)
            bar.grid(row=i + 1, column=1, sticky="we", padx=8)
            val = ttk.Label(stats, text="–", width=26)
            val.grid(row=i + 1, column=2, sticky="w")
            self.bars[key] = (bar, val)
        stats.columnconfigure(1, weight=1)
        self.conn_lbl = ttk.Label(stats, text="Geen apparaten verbonden", style="Muted.TLabel")
        self.conn_lbl.grid(row=6, column=0, columnspan=3, sticky="w", pady=(8, 0))

        logc = self.card(right, fill="both", expand=True, pady=(12, 0))
        ttk.Label(logc, text="Opdrachten & acties", style="H.TLabel").pack(anchor="w")
        self.log = tk.Text(logc, bg=CARD, fg=FG, bd=0, highlightthickness=0, font=("Consolas", 10), wrap="word", height=12)
        self.log.pack(fill="both", expand=True, pady=(6, 0))
        for tag, col in (("ok", GREEN), ("fail", RED), ("warn", AMBER), ("cmd", CYAN), ("reply", "#C4B5FD"),
                         ("run", BLUE), ("info", MUTED)):
            self.log.tag_configure(tag, foreground=col)
        self.log.configure(state="disabled")

    def _build_devices(self):
        c = self.card(self.tab_dev, fill="both", expand=True, pady=12)
        ttk.Label(c, text="Gekoppelde apparaten", style="H.TLabel").pack(anchor="w")
        ttk.Label(c, text="Alleen deze apparaten mogen opdrachten sturen.", style="Muted.TLabel").pack(anchor="w")
        self.dev_tree = ttk.Treeview(c, columns=("name", "status", "paired", "seen"), show="headings", height=10)
        for col, txt, w in (("name", "Apparaat", 240), ("status", "Status", 140), ("paired", "Gekoppeld op", 160),
                            ("seen", "Laatst gezien", 160)):
            self.dev_tree.heading(col, text=txt)
            self.dev_tree.column(col, width=w)
        self.dev_tree.pack(fill="both", expand=True, pady=10)
        ttk.Button(c, text="Ontkoppel geselecteerd apparaat", command=self._unpair).pack(anchor="w")

    def _build_actions(self):
        c = self.card(self.tab_act, fill="both", expand=True, pady=12)
        ttk.Label(c, text="Allowlist", style="H.TLabel").pack(anchor="w")
        ttk.Label(c, text="DeskBuddy voert alleen deze acties uit — nooit willekeurige commando's. "
                          "⚠ = vraagt altijd eerst bevestiging op je telefoon.", style="Muted.TLabel").pack(anchor="w")
        canvas = tk.Canvas(c, bg=CARD, highlightthickness=0)
        sb = ttk.Scrollbar(c, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas, style="Card.TFrame")
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True, pady=8)
        sb.pack(side="right", fill="y")
        disabled = set(self.agent.config.get("disabled_actions") or [])
        self.act_vars = {}
        cats = {}
        for a in actions.REGISTRY.values():
            cats.setdefault(a.category, []).append(a)
        r = 0
        for cat in sorted(cats):
            ttk.Label(inner, text=cat.capitalize(), style="H.TLabel").grid(row=r, column=0, sticky="w", pady=(10, 2))
            r += 1
            for a in sorted(cats[cat], key=lambda x: x.name):
                v = tk.BooleanVar(value=a.name not in disabled)
                self.act_vars[a.name] = v
                ttk.Checkbutton(inner, text="%s%s — %s" % ("⚠ " if a.risk == "confirm" else "", a.name, a.description),
                                variable=v, command=self._save_actions).grid(row=r, column=0, sticky="w")
                r += 1

    def _build_ai(self):
        c = self.card(self.tab_ai, fill="both", expand=True, pady=12)
        ttk.Label(c, text="AI-brein", style="H.TLabel").grid(row=0, column=0, sticky="w", columnspan=2)
        ttk.Label(c, text="Dit kan ook vanuit de app (Instellingen → AI). API-sleutels blijven op deze pc.",
                  style="Muted.TLabel").grid(row=1, column=0, sticky="w", columnspan=2, pady=(0, 10))
        ai = self.agent.config.ai()
        self.ai_provider = tk.StringVar(value=ai["provider"])
        for i, (val, txt) in enumerate((("offline", "Offline (vaste opdrachten, geen internet nodig)"),
                                        ("anthropic", "Claude (Anthropic API)"),
                                        ("openai", "OpenAI-compatibel / lokaal model (Ollama, LM Studio, OpenAI…)"))):
            ttk.Radiobutton(c, text=txt, value=val, variable=self.ai_provider).grid(row=2 + i, column=0, columnspan=2, sticky="w")
        self.ai_fields = {}
        rows = (("anthropic_api_key", "Anthropic API-key", True), ("anthropic_model", "Claude-model", False),
                ("anthropic_effort", "Effort (low/medium/high)", False),
                ("openai_base_url", "OpenAI-compatibele URL", False), ("openai_api_key", "API-key (optioneel)", True),
                ("openai_model", "Model", False))
        for i, (key, label, secret) in enumerate(rows):
            ttk.Label(c, text=label, style="Muted.TLabel").grid(row=6 + i, column=0, sticky="w", pady=4)
            e = ttk.Entry(c, width=56, show="•" if secret else "")
            if not secret:
                e.insert(0, ai.get(key, ""))
            elif ai.get(key):
                e.insert(0, "")
                e.configure()
            self.ai_fields[key] = e
            ttk.Label(c, text="(opgeslagen)" if secret and ai.get(key) else "", style="Muted.TLabel").grid(row=6 + i, column=2, sticky="w")
            e.grid(row=6 + i, column=1, sticky="w", padx=8)
        ttk.Button(c, text="Opslaan", style="Accent.TButton", command=self._save_ai).grid(row=13, column=1, sticky="w", pady=12, padx=8)

    def _build_settings(self):
        c = self.card(self.tab_set, fill="both", expand=True, pady=12)
        ttk.Label(c, text="Algemeen", style="H.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(c, text="Pc-naam (zichtbaar in de app)", style="Muted.TLabel").grid(row=1, column=0, sticky="w", pady=6)
        self.name_entry = ttk.Entry(c, width=30)
        self.name_entry.insert(0, self.agent.config.get("pc_name"))
        self.name_entry.grid(row=1, column=1, sticky="w", padx=8)
        ttk.Button(c, text="Opslaan", command=self._save_name).grid(row=1, column=2, sticky="w")
        try:
            on = autostart.is_enabled()
        except Exception:  # noqa: BLE001
            on = False
        self.auto_var = tk.BooleanVar(value=on)
        ttk.Checkbutton(c, text="Automatisch starten met Windows (geminimaliseerd)", variable=self.auto_var,
                        command=self._toggle_autostart).grid(row=2, column=0, columnspan=3, sticky="w", pady=6)
        self.upd_var = tk.BooleanVar(value=bool(self.agent.config.get("check_updates")))
        ttk.Checkbutton(c, text="Controleren op updates", variable=self.upd_var,
                        command=lambda: self.agent.config.set("check_updates", self.upd_var.get())).grid(row=3, column=0, columnspan=3, sticky="w")
        ttk.Button(c, text="Datamap openen", command=lambda: os.startfile(data_dir())).grid(row=4, column=0, sticky="w", pady=12)
        ttk.Label(c, text="Poort: %d (WebSocket over TLS) · discovery UDP 47810\nCertificaat-vingerafdruk:\n%s"
                  % (self.agent.port, self._fmt_fp()), style="Muted.TLabel").grid(row=5, column=0, columnspan=3, sticky="w")
        ttk.Button(c, text="Agent afsluiten", style="Danger.TButton", command=self.quit).grid(row=6, column=0, sticky="w", pady=16)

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

    def _save_ai(self):
        vals = {"provider": self.ai_provider.get()}
        for k, e in self.ai_fields.items():
            v = e.get().strip()
            if k.endswith("api_key") and not v:
                continue
            vals[k] = v
        self.agent.config.update_ai(vals)
        for c in self.agent.clients:
            c.session.reset()
        messagebox.showinfo("DeskBuddy", "AI-instellingen opgeslagen.")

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
        self.pause_btn.configure(text="▶  Hervat DeskBuddy" if paused else "⏸  Pauzeer DeskBuddy",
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
                elif kind in ("devices", "pair_rotated"):
                    self._refresh_devices()
                    self._qr_code = ""
                elif kind == "server":
                    if data.get("running"):
                        self.status_lbl.configure(text="● Server actief", fg=GREEN)
                    else:
                        self.status_lbl.configure(text="● " + (data.get("error") or "Server gestopt"), fg=RED)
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
            img = img.resize((240, 240))
            self._qr_img = ImageTk.PhotoImage(img)
            self.qr_lbl.configure(image=self._qr_img)
        except Exception as e:  # noqa: BLE001
            self.qr_lbl.configure(text="QR niet beschikbaar: %s" % e)

    def _show_status(self, s):
        def put(key, pct, text):
            bar, lbl = self.bars[key]
            bar["value"] = pct or 0
            lbl.configure(text=text)
        put("cpu", s["cpu"], "%d%%" % round(s["cpu"]))
        put("ram", s["ram"], "%d%%  (%.1f / %.0f GB)" % (round(s["ram"]), s["ram_used_gb"], s["ram_total_gb"]))
        if s.get("disk"):
            put("disk", s["disk"]["percent"], "%.0f GB vrij van %.0f GB" % (s["disk"]["free_gb"], s["disk"]["total_gb"]))
        put("temp", s["temp"] or 0, ("%.0f °C" % s["temp"]) if s.get("temp") is not None else "niet beschikbaar")
        n = len(self.agent.clients_info())
        names = ", ".join(c["name"] for c in self.agent.clients_info())
        self.conn_lbl.configure(text=("%d apparaat verbonden: %s" % (n, names)) if n else "Geen apparaten verbonden")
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
        self.root.mainloop()
