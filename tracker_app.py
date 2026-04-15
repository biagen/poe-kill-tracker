"""
PoE Kill Tracker — Desktop App
Mouse-clickable UI with tabs, live updates, fight library.
"""
import os
import json
import time
import threading
import tkinter as tk
from tkinter import ttk
from datetime import datetime

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(APP_DIR, "exileapi_data.json")
_cfg_path = os.path.join(APP_DIR, "config.json")
_cfg = json.load(open(_cfg_path)) if os.path.exists(_cfg_path) else {}
_fights = _cfg.get("fights_dir", "fights")
FIGHTS_DIR = _fights if os.path.isabs(_fights) else os.path.join(APP_DIR, _fights)

# Dark theme colors
BG = "#0a0a0f"
BG2 = "#12121a"
BG3 = "#1a1a26"
BORDER = "#2a2a3a"
TEXT = "#c8c8d4"
TEXT2 = "#888898"
ACCENT = "#c4a34a"
ACCENT2 = "#e8c960"
RED = "#dd4444"
GREEN = "#44aa44"
BLUE = "#4488ff"
YELLOW_C = "#ffdd44"
ORANGE_C = "#ff8833"
WHITE = "#ffffff"


class KillTrackerApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("PoE Kill Tracker")
        self.root.geometry("900x700")
        self.root.configure(bg=BG)
        self.root.minsize(700, 500)

        # Try to set icon
        try:
            ico = os.path.join(APP_DIR, "killtracker.ico")
            if os.path.exists(ico):
                self.root.iconbitmap(ico)
        except Exception:
            pass

        self.session_start = time.time()
        self.data = {}

        self._build_ui()
        self._start_updater()

    def _build_ui(self):
        # Style
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(".", background=BG, foreground=TEXT, font=("Segoe UI", 10))
        style.configure("TNotebook", background=BG2, borderwidth=0)
        style.configure("TNotebook.Tab", background=BG3, foreground=TEXT2, padding=[16, 8], font=("Segoe UI", 11))
        style.map("TNotebook.Tab", background=[("selected", BG2)], foreground=[("selected", ACCENT2)])
        style.configure("TFrame", background=BG)
        style.configure("TLabel", background=BG, foreground=TEXT)
        style.configure("TLabelframe", background=BG2, foreground=ACCENT)
        style.configure("TLabelframe.Label", background=BG2, foreground=ACCENT, font=("Segoe UI", 10, "bold"))
        style.configure("Treeview", background=BG3, foreground=TEXT, fieldbackground=BG3, borderwidth=0, font=("Consolas", 10))
        style.configure("Treeview.Heading", background=BG2, foreground=ACCENT, font=("Segoe UI", 9, "bold"))
        style.map("Treeview", background=[("selected", BORDER)])

        # Header
        header = tk.Frame(self.root, bg=BG2, height=50)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="POE KILL TRACKER", font=("Segoe UI", 16, "bold"), fg=ACCENT2, bg=BG2).pack(side="left", padx=16)
        self.status_label = tk.Label(header, text="Connecting...", font=("Segoe UI", 10), fg=TEXT2, bg=BG2)
        self.status_label.pack(side="right", padx=16)
        self.status_dot = tk.Label(header, text="●", font=("Segoe UI", 12), fg=RED, bg=BG2)
        self.status_dot.pack(side="right")

        # Character filter bar
        filter_bar = tk.Frame(self.root, bg=BG2, height=36)
        filter_bar.pack(fill="x")
        filter_bar.pack_propagate(False)
        tk.Label(filter_bar, text="Character:", font=("Segoe UI", 10), fg=TEXT2, bg=BG2).pack(side="left", padx=(16, 6))
        self.char_filter_var = tk.StringVar(value="All Characters")
        self.char_filter = ttk.Combobox(filter_bar, textvariable=self.char_filter_var, state="readonly", width=25,
                                         values=["All Characters"])
        self.char_filter.pack(side="left", padx=4)
        self.char_filter.bind("<<ComboboxSelected>>", lambda e: self._on_char_filter_change())
        self.selected_char = None  # None means all

        # Notebook (tabs)
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=4, pady=4)

        self.tab_live = tk.Frame(self.notebook, bg=BG)
        self.tab_monsters = tk.Frame(self.notebook, bg=BG)
        self.tab_notable = tk.Frame(self.notebook, bg=BG)
        self.tab_fights = tk.Frame(self.notebook, bg=BG)

        self.notebook.add(self.tab_live, text="  Live  ")
        self.notebook.add(self.tab_monsters, text="  Monsters  ")
        self.notebook.add(self.tab_notable, text="  Generals & Uniques  ")
        self.notebook.add(self.tab_fights, text="  Fights  ")

        self._build_live_tab()
        self._build_monsters_tab()
        self._build_notable_tab()
        self._build_fights_tab()

    def _stat_card(self, parent, row, col, label_text, var_name, color=ACCENT2, big=False):
        frame = tk.Frame(parent, bg=BG2, highlightbackground=BORDER, highlightthickness=1, padx=12, pady=8)
        frame.grid(row=row, column=col, padx=4, pady=4, sticky="nsew")
        tk.Label(frame, text=label_text, font=("Segoe UI", 8), fg=TEXT2, bg=BG2).pack()
        font_size = 28 if big else 20
        lbl = tk.Label(frame, text="0", font=("Segoe UI", font_size, "bold"), fg=color, bg=BG2)
        lbl.pack()
        setattr(self, var_name, lbl)
        return frame

    def _build_live_tab(self):
        # Player info
        self.player_label = tk.Label(self.tab_live, text="", font=("Segoe UI", 12), fg=WHITE, bg=BG)
        self.player_label.pack(pady=(10, 2))
        self.area_label = tk.Label(self.tab_live, text="", font=("Segoe UI", 10), fg=ACCENT, bg=BG)
        self.area_label.pack(pady=(0, 10))

        # HP / Mana bars
        bars = tk.Frame(self.tab_live, bg=BG)
        bars.pack(pady=(0, 10))
        tk.Label(bars, text="HP", fg=RED, bg=BG, font=("Segoe UI", 9, "bold")).grid(row=0, column=0, padx=(0, 5))
        self.hp_bar = ttk.Progressbar(bars, length=250, mode="determinate", maximum=100)
        self.hp_bar.grid(row=0, column=1, padx=5)
        self.hp_label = tk.Label(bars, text="", fg=TEXT2, bg=BG, font=("Consolas", 9))
        self.hp_label.grid(row=0, column=2, padx=5)
        tk.Label(bars, text="MP", fg=BLUE, bg=BG, font=("Segoe UI", 9, "bold")).grid(row=0, column=3, padx=(20, 5))
        self.mp_bar = ttk.Progressbar(bars, length=150, mode="determinate", maximum=100)
        self.mp_bar.grid(row=0, column=4, padx=5)
        self.mp_label = tk.Label(bars, text="", fg=TEXT2, bg=BG, font=("Consolas", 9))
        self.mp_label.grid(row=0, column=5, padx=5)

        # Stats grid
        grid = tk.Frame(self.tab_live, bg=BG)
        grid.pack(padx=16, pady=4)
        for i in range(4):
            grid.columnconfigure(i, weight=1, uniform="stats")

        self._stat_card(grid, 0, 0, "AREA KILLS", "lbl_area_kills", GREEN, big=True)
        self._stat_card(grid, 0, 1, "SESSION KILLS", "lbl_session_kills", GREEN, big=True)
        self._stat_card(grid, 0, 2, "KILLS / HOUR", "lbl_kph", ACCENT2)
        self._stat_card(grid, 0, 3, "SESSION TIME", "lbl_session_time", ACCENT2)

        # Rarity grid
        rarity_frame = tk.LabelFrame(self.tab_live, text=" Rarity Breakdown ", bg=BG2, fg=ACCENT, font=("Segoe UI", 10, "bold"))
        rarity_frame.pack(fill="x", padx=16, pady=8)
        rg = tk.Frame(rarity_frame, bg=BG2)
        rg.pack(padx=8, pady=8)
        for i in range(4):
            rg.columnconfigure(i, weight=1, uniform="rarity")
        self._stat_card(rg, 0, 0, "NORMAL", "lbl_normals", TEXT)
        self._stat_card(rg, 0, 1, "OFFICERS (Blue)", "lbl_officers", BLUE)
        self._stat_card(rg, 0, 2, "GENERALS (Yellow)", "lbl_generals", YELLOW_C)
        self._stat_card(rg, 0, 3, "UNIQUES (Orange)", "lbl_uniques", ORANGE_C)

        # Active fight indicator
        self.fight_label = tk.Label(self.tab_live, text="", font=("Segoe UI", 12, "bold"), fg=RED, bg=BG)
        self.fight_label.pack(pady=4)

    @staticmethod
    def _clean_monster_name(name):
        """Clean up internal monster names like EyePart2@63 -> Eye Part"""
        import re
        # Strip [officer]/[general]/[unique] prefix for cleaning, re-add after
        prefix = ""
        for tag in ("[officer] ", "[general] ", "[unique] "):
            if name.startswith(tag):
                prefix = tag
                name = name[len(tag):]
                break
        # Strip @XX level suffix
        name = re.sub(r'@\d+$', '', name)
        # Strip trailing underscores and numbers from internal names
        name = re.sub(r'_+$', '', name)
        # Insert spaces before capitals in CamelCase: "EyePart2" -> "Eye Part 2"
        # But only if name has no spaces (internal name)
        if ' ' not in name and any(c.isupper() for c in name[1:]):
            name = re.sub(r'([a-z])([A-Z])', r'\1 \2', name)
            name = re.sub(r'([A-Z]+)([A-Z][a-z])', r'\1 \2', name)
        # Strip trailing numbers like "Part2" -> "Part"
        name = re.sub(r'(\D)\d+$', r'\1', name).strip()
        # Remove common internal prefixes
        name = re.sub(r'^(Metadata/Monsters/)', '', name)
        return prefix + name

    def _build_monsters_tab(self):
        # Split into two panes: normals on left, officers/generals/uniques on right
        pane = tk.PanedWindow(self.tab_monsters, orient="horizontal", bg=BG, sashwidth=4, sashrelief="flat")
        pane.pack(fill="both", expand=True, padx=4, pady=4)

        # Left: Normal monsters
        left = tk.Frame(pane, bg=BG)
        tk.Label(left, text="Normal Monsters", font=("Segoe UI", 10, "bold"), fg=TEXT, bg=BG).pack(pady=(4, 0))
        cols = ("monster", "level", "kills")
        self.monster_tree = ttk.Treeview(left, columns=cols, show="headings", height=25)
        self.monster_tree.heading("monster", text="Monster")
        self.monster_tree.heading("level", text="Lvl")
        self.monster_tree.heading("kills", text="Kills")
        self.monster_tree.column("monster", width=220)
        self.monster_tree.column("level", width=40, anchor="center")
        self.monster_tree.column("kills", width=50, anchor="center")
        scroll_l = ttk.Scrollbar(left, orient="vertical", command=self.monster_tree.yview)
        self.monster_tree.configure(yscrollcommand=scroll_l.set)
        self.monster_tree.pack(side="left", fill="both", expand=True, padx=(4, 0), pady=4)
        scroll_l.pack(side="right", fill="y", pady=4)
        pane.add(left, stretch="always")

        # Right: Officers, Generals, Uniques
        right = tk.Frame(pane, bg=BG)
        tk.Label(right, text="Officers & Generals", font=("Segoe UI", 10, "bold"), fg=ACCENT, bg=BG).pack(pady=(4, 0))
        self.elite_tree = ttk.Treeview(right, columns=cols, show="headings", height=25)
        self.elite_tree.heading("monster", text="Monster")
        self.elite_tree.heading("level", text="Lvl")
        self.elite_tree.heading("kills", text="Kills")
        self.elite_tree.column("monster", width=220)
        self.elite_tree.column("level", width=40, anchor="center")
        self.elite_tree.column("kills", width=50, anchor="center")
        scroll_r = ttk.Scrollbar(right, orient="vertical", command=self.elite_tree.yview)
        self.elite_tree.configure(yscrollcommand=scroll_r.set)
        self.elite_tree.pack(side="left", fill="both", expand=True, padx=(4, 0), pady=4)
        scroll_r.pack(side="right", fill="y", pady=4)
        pane.add(right, stretch="always")

        self.elite_tree.tag_configure("officer", foreground=BLUE)
        self.elite_tree.tag_configure("general", foreground=YELLOW_C)
        self.elite_tree.tag_configure("unique", foreground=ORANGE_C)

    def _build_notable_tab(self):
        # Sort bar
        sort_bar = tk.Frame(self.tab_notable, bg=BG2)
        sort_bar.pack(fill="x", padx=4, pady=(4, 0))
        tk.Label(sort_bar, text="Sort by:", font=("Segoe UI", 9), fg=TEXT2, bg=BG2).pack(side="left", padx=(8, 4))
        self.notable_sort_var = tk.StringVar(value="Newest First")
        sorts = ["Newest First", "Oldest First", "Highest HP", "Highest Level", "Longest Fight", "Rarity (Unique > General)"]
        self.notable_sort = ttk.Combobox(sort_bar, textvariable=self.notable_sort_var, state="readonly", width=25, values=sorts)
        self.notable_sort.pack(side="left", padx=4)
        self.notable_sort.bind("<<ComboboxSelected>>", lambda e: self._force_notable_refresh())

        self.notable_frame = tk.Frame(self.tab_notable, bg=BG)
        # Scrollable
        canvas = tk.Canvas(self.tab_notable, bg=BG, highlightthickness=0)
        scrollbar = ttk.Scrollbar(self.tab_notable, orient="vertical", command=canvas.yview)
        self.notable_inner = tk.Frame(canvas, bg=BG)
        self.notable_inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self.notable_inner, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True, padx=8, pady=8)
        scrollbar.pack(side="right", fill="y", pady=8)
        # Mouse wheel scroll
        canvas.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(-1 * (e.delta // 120), "units"))

    def _build_fights_tab(self):
        self.fights_list = tk.Frame(self.tab_fights, bg=BG)
        self.fights_list.pack(fill="both", expand=True, padx=8, pady=8)
        self.fights_label = tk.Label(self.fights_list, text="No fights recorded yet.", font=("Segoe UI", 11), fg=TEXT2, bg=BG)
        self.fights_label.pack(pady=20)

    def _update_live(self, data):
        player = data.get("player", {})
        area = data.get("area", {})
        kills = data.get("kills", {})
        active = data.get("active_fights", [])

        current_char = player.get("name", "?")
        viewing_other = self.selected_char and self.selected_char != current_char

        if viewing_other:
            # Show historical DB stats for selected character
            db_stats = self._get_db_stats(self.selected_char)
            if not db_stats:
                return
            info = db_stats.get("char_info", {})
            self.player_label.config(text=f"{self.selected_char}  —  Level {info.get('current_level', '?')}  (Historical)")
            self.area_label.config(text=f"Last seen: {info.get('last_seen', '?')[:19]}")
            self.hp_bar["value"] = 0
            self.hp_label.config(text="-")
            self.mp_bar["value"] = 0
            self.mp_label.config(text="-")

            t = db_stats["totals"]
            self.lbl_area_kills.config(text="-")
            self.lbl_session_kills.config(text=f"{t.get('total', 0):,}")
            self.lbl_kph.config(text="-")
            self.lbl_session_time.config(text="ALL TIME")
            self.lbl_normals.config(text=f"{t.get('normals', 0):,}")
            self.lbl_officers.config(text=f"{t.get('officers', 0):,}")
            self.lbl_generals.config(text=f"{t.get('generals', 0):,}")
            self.lbl_uniques.config(text=f"{t.get('uniques', 0):,}")
            self.fight_label.config(text="")
        else:
            # Show live data
            by_rarity = kills.get("session_by_rarity", {})
            name = current_char
            level = player.get("level", "?")
            self.player_label.config(text=f"{name}  —  Level {level}")
            self.area_label.config(text=f"{area.get('name', '?')}")

            life = player.get("life", 0)
            max_life = max(player.get("max_life", 1), 1)
            mana = player.get("mana", 0)
            max_mana = max(player.get("max_mana", 1), 1)
            self.hp_bar["value"] = life / max_life * 100
            self.hp_label.config(text=f"{life:,}/{max_life:,}")
            self.mp_bar["value"] = mana / max_mana * 100
            self.mp_label.config(text=f"{mana:,}/{max_mana:,}")

            area_kills = kills.get("area_total", 0)
            session_kills = kills.get("session_total", 0)
            elapsed = time.time() - self.session_start
            kph = int(session_kills / (elapsed / 3600)) if elapsed > 60 else 0

            self.lbl_area_kills.config(text=f"{area_kills:,}")
            self.lbl_session_kills.config(text=f"{session_kills:,}")
            self.lbl_kph.config(text=f"{kph:,}")
            h = int(elapsed) // 3600
            m = (int(elapsed) % 3600) // 60
            s = int(elapsed) % 60
            self.lbl_session_time.config(text=f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}")

            self.lbl_normals.config(text=f"{by_rarity.get('normal', 0):,}")
            self.lbl_officers.config(text=f"{by_rarity.get('officer', 0):,}")
            self.lbl_generals.config(text=f"{by_rarity.get('general', 0):,}")
            self.lbl_uniques.config(text=f"{by_rarity.get('unique', 0):,}")

            if active:
                f = active[0]
                self.fight_label.config(text=f"⚔ FIGHTING: {f.get('name', '?')}  HP: {f.get('hp_pct', 0):.0f}%")
            else:
                self.fight_label.config(text="")

        # Status
        age = time.time() - os.path.getmtime(DATA_PATH) if os.path.exists(DATA_PATH) else 999
        if age < 60:
            self.status_dot.config(fg=GREEN)
            self.status_label.config(text="ExileApi: Connected")
        else:
            self.status_dot.config(fg=RED)
            self.status_label.config(text="ExileApi: Offline")

    def _update_monsters(self, data):
        player = data.get("player", {})
        current_char = player.get("name", "?")
        viewing_other = self.selected_char and self.selected_char != current_char

        # Get level info per monster from DB
        monster_levels = {}
        try:
            import sqlite3
            db = os.path.join(APP_DIR, "kill_data.db")
            if os.path.exists(db):
                conn = sqlite3.connect(db)
                conn.row_factory = sqlite3.Row
                where = "WHERE character_id = (SELECT id FROM characters WHERE name = ?)" if (viewing_other or self.selected_char) else ""
                params = (self.selected_char or current_char,) if where else ()
                rows = conn.execute(f"SELECT monster_name, monster_rarity, MAX(area_level) as max_level FROM kills {where} GROUP BY monster_name, monster_rarity", params).fetchall()
                for r in rows:
                    key = r["monster_name"]
                    if r["monster_rarity"] != "normal":
                        key = f"[{r['monster_rarity']}] {r['monster_name']}"
                    monster_levels[key] = r["max_level"] or ""
                conn.close()
        except Exception:
            pass

        # Fallback: use current area level for live data
        area_level = data.get("area", {}).get("level", "")

        if viewing_other:
            db_stats = self._get_db_stats(self.selected_char)
            by_type = db_stats["by_type"] if db_stats else {}
        else:
            kills = data.get("kills", {})
            by_type = kills.get("session_by_type", {})

        # Split into normals and elites, clean names
        normals = {}
        normals_levels = {}
        elites = {}
        elites_levels = {}
        for name, count in by_type.items():
            clean = self._clean_monster_name(name)
            lvl = monster_levels.get(name, area_level)
            if name.startswith("[officer]") or name.startswith("[general]") or name.startswith("[unique]"):
                elites[clean] = elites.get(clean, 0) + count
                elites_levels[clean] = lvl
            else:
                normals[clean] = normals.get(clean, 0) + count
                normals_levels[clean] = lvl

        # Left tree: normals
        self.monster_tree.delete(*self.monster_tree.get_children())
        for name, count in sorted(normals.items(), key=lambda x: x[1], reverse=True):
            self.monster_tree.insert("", "end", values=(name, normals_levels.get(name, ""), f"{count:,}"))

        # Right tree: elites
        self.elite_tree.delete(*self.elite_tree.get_children())
        for name, count in sorted(elites.items(), key=lambda x: x[1], reverse=True):
            tag = ""
            if name.startswith("[officer]"): tag = "officer"
            elif name.startswith("[general]"): tag = "general"
            elif name.startswith("[unique]"): tag = "unique"
            self.elite_tree.insert("", "end", values=(name, elites_levels.get(name, ""), f"{count:,}"), tags=(tag,))

    def _update_notable(self, data):
        player = data.get("player", {})
        current_char = player.get("name", "?")
        viewing_other = self.selected_char and self.selected_char != current_char

        if viewing_other:
            db_stats = self._get_db_stats(self.selected_char)
            notable = db_stats.get("notables", []) if db_stats else []
            # Convert DB format to match live format
            for n in notable:
                if "mods" in n and isinstance(n["mods"], str):
                    try: n["mods"] = json.loads(n["mods"])
                    except: n["mods"] = []
                n.setdefault("name", n.get("monster_name", "?"))
                n.setdefault("rarity", n.get("monster_rarity", "general"))
                n.setdefault("variety", n.get("monster_variety", ""))
                n.setdefault("time", n.get("timestamp", "")[:19])
                n.setdefault("character", self.selected_char)
        else:
            notable = data.get("notable_kills_session", [])

        for w in self.notable_inner.winfo_children():
            w.destroy()

        if not notable:
            tk.Label(self.notable_inner, text="No generals or uniques killed yet.", fg=TEXT2, bg=BG, font=("Segoe UI", 11)).pack(pady=20)
            return

        # Sort
        sort_mode = self.notable_sort_var.get()
        rarity_order = {"unique": 0, "general": 1, "officer": 2, "normal": 3}
        if sort_mode == "Newest First":
            sorted_notable = list(reversed(notable[-50:]))
        elif sort_mode == "Oldest First":
            sorted_notable = list(notable[-50:])
        elif sort_mode == "Highest HP":
            sorted_notable = sorted(notable[-50:], key=lambda x: x.get("max_hp", 0) or 0, reverse=True)
        elif sort_mode == "Longest Fight":
            sorted_notable = sorted(notable[-50:], key=lambda x: x.get("fight_duration_sec", 0) or 0, reverse=True)
        elif sort_mode == "Rarity (Unique > General)":
            sorted_notable = sorted(notable[-50:], key=lambda x: (rarity_order.get(x.get("rarity", "normal"), 3), -(x.get("max_hp", 0) or 0)))
        elif sort_mode == "Highest Level":
            sorted_notable = sorted(notable[-50:], key=lambda x: x.get("level", 0) or x.get("area_level", 0) or 0, reverse=True)
        else:
            sorted_notable = list(reversed(notable[-50:]))

        for k in sorted_notable:
            rarity = k.get("rarity", "general")
            border_color = YELLOW_C if rarity == "general" else ORANGE_C
            tag = "[GENERAL]" if rarity == "general" else "[UNIQUE]"

            card = tk.Frame(self.notable_inner, bg=BG2, highlightbackground=border_color, highlightthickness=2, padx=12, pady=8)
            card.pack(fill="x", pady=3, padx=4)

            # Header row
            header = tk.Frame(card, bg=BG2)
            header.pack(fill="x")
            # Show unique name if available, otherwise type name
            display = k.get('name', '?')
            type_name = k.get('type_name', '')
            unique_name = k.get('unique_name', '')
            if unique_name and unique_name != display:
                display = f"{unique_name} ({type_name})"
            tk.Label(header, text=f"{tag} {display}", font=("Segoe UI", 12, "bold"), fg=border_color, bg=BG2).pack(side="left")
            char_killed = k.get("character", "")
            time_str = k.get("time", "")
            right_text = f"[{char_killed}]  {time_str}" if char_killed else time_str
            tk.Label(header, text=right_text, font=("Consolas", 9), fg=TEXT2, bg=BG2).pack(side="right")

            # Variety
            variety = k.get("variety", "")
            if variety:
                short = "/".join(variety.split("/")[-2:])
                tk.Label(card, text=short, font=("Consolas", 9), fg=TEXT2, bg=BG2, anchor="w").pack(fill="x")

            # Stats row
            stats = tk.Frame(card, bg=BG2)
            stats.pack(fill="x", pady=(4, 0))
            if k.get("max_hp"):
                tk.Label(stats, text=f"HP: {k['max_hp']:,}", font=("Consolas", 9), fg=TEXT, bg=BG2).pack(side="left", padx=(0, 16))
            if k.get("fight_duration_sec"):
                tk.Label(stats, text=f"Fight: {k['fight_duration_sec']}s", font=("Consolas", 9), fg=TEXT, bg=BG2).pack(side="left", padx=(0, 16))
            if k.get("level"):
                tk.Label(stats, text=f"Level: {k['level']}", font=("Consolas", 9), fg=TEXT, bg=BG2).pack(side="left", padx=(0, 16))

            # Mods
            mods = k.get("mods", [])
            if mods:
                tk.Label(card, text=f"Mods: {', '.join(mods[:4])}", font=("Consolas", 9), fg="#88aacc", bg=BG2, anchor="w", wraplength=800).pack(fill="x", pady=(4, 0))

    def _update_fights(self):
        for w in self.fights_list.winfo_children():
            w.destroy()

        os.makedirs(FIGHTS_DIR, exist_ok=True)
        fights = sorted([f for f in os.listdir(FIGHTS_DIR) if f.endswith(".mp4")], reverse=True)

        if not fights:
            tk.Label(self.fights_list, text="No fights recorded yet.\nFight generals/uniques and recordings will appear here.", font=("Segoe UI", 11), fg=TEXT2, bg=BG, justify="center").pack(pady=30)
            return

        tk.Label(self.fights_list, text=f"Fight Library — {len(fights)} recordings", font=("Segoe UI", 12, "bold"), fg=ACCENT, bg=BG).pack(pady=(8, 4))

        for f in fights[:20]:
            fp = os.path.join(FIGHTS_DIR, f)
            size_mb = round(os.path.getsize(fp) / 1024 / 1024, 2)

            meta = {}
            meta_path = fp.replace(".mp4", ".json")
            if os.path.exists(meta_path):
                try:
                    with open(meta_path) as mf:
                        meta = json.load(mf)
                except Exception:
                    pass

            char = meta.get("character", "")

            # Filter by selected character
            if self.selected_char and char != self.selected_char:
                continue

            card = tk.Frame(self.fights_list, bg=BG2, highlightbackground=BORDER, highlightthickness=1, padx=12, pady=8)
            card.pack(fill="x", pady=3)

            name = meta.get("fight_name", f)
            date = meta.get("recorded_at", "")
            if date:
                try:
                    date = datetime.fromisoformat(date).strftime("%Y-%m-%d %H:%M")
                except Exception:
                    pass

            header = tk.Frame(card, bg=BG2)
            header.pack(fill="x")
            tk.Label(header, text=name, font=("Segoe UI", 11, "bold"), fg=ACCENT2, bg=BG2).pack(side="left")
            char_label = f"  [{char}]" if char else ""
            tk.Label(header, text=f"{char_label}  {size_mb} MB  |  {date}", font=("Consolas", 9), fg=TEXT2, bg=BG2).pack(side="right")

            # Open button
            path_copy = fp
            def open_vlc(p=path_copy):
                vlc_paths = [r"C:\Program Files\VideoLAN\VLC\vlc.exe", r"C:\Program Files (x86)\VideoLAN\VLC\vlc.exe"]
                vlc = next((v for v in vlc_paths if os.path.exists(v)), None)
                if vlc:
                    os.system(f'start "" "{vlc}" "{p}"')
                else:
                    os.startfile(p)
            btn = tk.Button(card, text="▶ Play in VLC", font=("Segoe UI", 9), bg=BG3, fg=ACCENT2,
                           activebackground=ACCENT, activeforeground=BG, bd=0, padx=8, pady=2,
                           command=open_vlc)
            btn.pack(anchor="w", pady=(4, 0))

    def _force_notable_refresh(self):
        if hasattr(self, 'data') and self.data:
            self._update_notable(self.data)

    def _on_char_filter_change(self):
        val = self.char_filter_var.get()
        self.selected_char = None if val == "All Characters" else val
        # Force immediate refresh
        if hasattr(self, 'data') and self.data:
            self._update_live(self.data)
            self._update_monsters(self.data)
            self._update_notable(self.data)
            self._update_fights()

    def _get_db_stats(self, char_name=None):
        """Pull historical stats from SQLite for a character or all."""
        import sqlite3
        db = os.path.join(APP_DIR, "kill_data.db")
        if not os.path.exists(db):
            return None
        try:
            conn = sqlite3.connect(db)
            conn.row_factory = sqlite3.Row
            where = "WHERE character_id = (SELECT id FROM characters WHERE name = ?)" if char_name else ""
            params = (char_name,) if char_name else ()

            totals = conn.execute(f"""
                SELECT COUNT(*) as total,
                    SUM(CASE WHEN monster_rarity='normal' THEN 1 ELSE 0 END) as normals,
                    SUM(CASE WHEN monster_rarity='officer' THEN 1 ELSE 0 END) as officers,
                    SUM(CASE WHEN monster_rarity='general' THEN 1 ELSE 0 END) as generals,
                    SUM(CASE WHEN monster_rarity='unique' THEN 1 ELSE 0 END) as uniques
                FROM kills {where}
            """, params).fetchone()

            by_type = conn.execute(f"""
                SELECT
                    CASE WHEN monster_rarity != 'normal' THEN '[' || monster_rarity || '] ' || monster_name
                         ELSE monster_name END as labeled_name,
                    COUNT(*) as kills
                FROM kills {where}
                GROUP BY labeled_name ORDER BY kills DESC
            """, params).fetchall()

            notables = conn.execute(f"""
                SELECT * FROM notable_kills
                {'WHERE character_id = (SELECT id FROM characters WHERE name = ?)' if char_name else ''}
                ORDER BY timestamp DESC LIMIT 50
            """, params).fetchall()

            char_info = None
            if char_name:
                char_info = conn.execute("SELECT * FROM characters WHERE name = ?", (char_name,)).fetchone()

            conn.close()
            return {
                "totals": dict(totals) if totals else {},
                "by_type": {r["labeled_name"]: r["kills"] for r in by_type},
                "notables": [dict(n) for n in notables],
                "char_info": dict(char_info) if char_info else None,
            }
        except Exception as e:
            print(f"DB error: {e}")
            return None

    def _update_char_dropdown(self, data):
        """Update character dropdown with known characters."""
        current = data.get("player", {}).get("name", "")
        # Get characters from DB
        chars = ["All Characters"]
        try:
            import sqlite3
            db = os.path.join(APP_DIR, "kill_data.db")
            if os.path.exists(db):
                conn = sqlite3.connect(db)
                conn.row_factory = sqlite3.Row
                rows = conn.execute("SELECT DISTINCT name FROM characters ORDER BY last_seen DESC").fetchall()
                for r in rows:
                    if r["name"] and r["name"] not in chars:
                        chars.append(r["name"])
                conn.close()
        except Exception:
            pass
        if current and current not in chars:
            chars.append(current)
        self.char_filter["values"] = chars

    def _updater_loop(self):
        while True:
            try:
                if os.path.exists(DATA_PATH):
                    with open(DATA_PATH, "r", encoding="utf-8") as f:
                        self.data = json.load(f)
                    self.root.after(0, self._update_live, self.data)
                    self.root.after(0, self._update_monsters, self.data)
                    self.root.after(0, self._update_notable, self.data)
                    self.root.after(50, self._update_fights)
                    self.root.after(100, self._update_char_dropdown, self.data)
            except json.JSONDecodeError:
                pass
            except Exception as e:
                print(f"Update error: {e}")
            time.sleep(2)

    def _start_updater(self):
        t = threading.Thread(target=self._updater_loop, daemon=True)
        t.start()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    app = KillTrackerApp()
    app.run()
