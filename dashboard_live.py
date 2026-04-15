"""
PoE Kill Tracker — Live Terminal Dashboard
No browser needed. Shows live stats right in the console.
"""
import os
import sys
import json
import time
from datetime import datetime

DATA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "exileapi_data.json")

# ANSI colors
RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
RED = "\033[91m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
BLUE = "\033[94m"
ORANGE = "\033[38;5;208m"
CYAN = "\033[96m"
WHITE = "\033[97m"
BG_DARK = "\033[40m"
CLEAR = "\033[2J\033[H"

def fmt_num(n):
    if n is None: return "-"
    return f"{int(n):,}"

def fmt_time(seconds):
    h = int(seconds) // 3600
    m = (int(seconds) % 3600) // 60
    s = int(seconds) % 60
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"

def fmt_bar(current, maximum, width=20):
    if maximum <= 0: return "?" * width
    pct = min(current / maximum, 1.0)
    filled = int(pct * width)
    return f"{GREEN}{'█' * filled}{DIM}{'░' * (width - filled)}{RESET}"

def rarity_color(rarity):
    if "officer" in rarity: return BLUE
    if "general" in rarity: return YELLOW
    if "unique" in rarity: return ORANGE
    return WHITE

def draw(data, session_start, last_data):
    player = data.get("player", {})
    area = data.get("area", {})
    kills = data.get("kills", {})
    by_rarity = kills.get("session_by_rarity", {})
    by_type = kills.get("session_by_type", {})
    notable = data.get("notable_kills_session", [])
    active_fights = data.get("active_fights", [])

    elapsed = time.time() - session_start
    area_kills = kills.get("area_total", 0)
    session_kills = kills.get("session_total", 0)
    kph = int(session_kills / (elapsed / 3600)) if elapsed > 60 else 0

    print(CLEAR, end="")

    # Header
    print(f"{BOLD}{ORANGE}╔══════════════════════════════════════════════════════════════╗{RESET}")
    print(f"{BOLD}{ORANGE}║            P O E   K I L L   T R A C K E R                  ║{RESET}")
    print(f"{BOLD}{ORANGE}╚══════════════════════════════════════════════════════════════╝{RESET}")
    print()

    # Player info
    name = player.get("name", "?")
    level = player.get("level", "?")
    life = player.get("life", 0)
    max_life = player.get("max_life", 1)
    mana = player.get("mana", 0)
    max_mana = player.get("max_mana", 1)
    area_name = area.get("name", "?")
    area_level = area.get("level", "?")

    print(f"  {BOLD}{WHITE}{name}{RESET}  {DIM}Level {level}{RESET}    {DIM}Area:{RESET} {CYAN}{area_name}{RESET}")
    print(f"  {RED}HP{RESET} {fmt_bar(life, max_life)} {fmt_num(life)}/{fmt_num(max_life)}    {BLUE}MP{RESET} {fmt_bar(mana, max_mana, 10)} {fmt_num(mana)}/{fmt_num(max_mana)}")
    print()

    # Active fights
    if active_fights:
        for f in active_fights:
            hp_pct = f.get("hp_pct", 0)
            dur = f.get("duration_sec", 0)
            color = rarity_color(f.get("rarity", ""))
            print(f"  {RED}{BOLD}⚔ FIGHTING:{RESET} {color}{BOLD}{f.get('name', '?')}{RESET}  HP: {hp_pct:.0f}%  {DIM}({dur:.0f}s){RESET}")
        print()

    # Kill stats
    print(f"  {BOLD}── Kill Stats ─────────────────────────────────────────────{RESET}")
    print(f"  {BOLD}{WHITE}Area Kills:{RESET}  {BOLD}{GREEN}{fmt_num(area_kills)}{RESET}     {BOLD}{WHITE}Session Kills:{RESET}  {BOLD}{GREEN}{fmt_num(session_kills)}{RESET}     {BOLD}{WHITE}Kills/h:{RESET} {CYAN}{fmt_num(kph)}{RESET}")
    print(f"  {DIM}Session Time: {fmt_time(elapsed)}{RESET}")
    print()

    # Rarity breakdown
    normals = by_rarity.get("normal", 0)
    officers = by_rarity.get("officer", 0)
    generals = by_rarity.get("general", 0)
    uniques = by_rarity.get("unique", 0)
    print(f"  {BOLD}── Rarity Breakdown ────────────────────────────────────────{RESET}")
    print(f"  {WHITE}Normal: {fmt_num(normals)}{RESET}   {BLUE}Officers: {fmt_num(officers)}{RESET}   {YELLOW}Generals: {fmt_num(generals)}{RESET}   {ORANGE}Uniques: {fmt_num(uniques)}{RESET}")
    print()

    # Top monster types (session)
    print(f"  {BOLD}── Monster Types (Session) ─────────────────────────────────{RESET}")
    sorted_types = sorted(by_type.items(), key=lambda x: x[1], reverse=True)[:15]
    for name_t, count in sorted_types:
        color = WHITE
        if name_t.startswith("[officer]"): color = BLUE
        elif name_t.startswith("[general]"): color = YELLOW
        elif name_t.startswith("[unique]"): color = ORANGE
        bar_len = min(int(count / max(1, session_kills) * 40), 40)
        print(f"    {color}{name_t:<40}{RESET} {fmt_num(count):>6}  {'█' * bar_len}")
    if not sorted_types:
        print(f"    {DIM}No kills yet...{RESET}")
    print()

    # Notable kills (generals/uniques)
    if notable:
        print(f"  {BOLD}── Generals & Uniques Killed ───────────────────────────────{RESET}")
        for k in notable[-5:]:  # last 5
            color = YELLOW if k.get("rarity") == "general" else ORANGE
            tag = "[GENERAL]" if k.get("rarity") == "general" else "[UNIQUE]"
            hp = fmt_num(k.get("max_hp", 0))
            dur = k.get("fight_duration_sec", "?")
            mods = k.get("mods", [])
            variety = k.get("variety", "")
            if variety:
                variety = "/".join(variety.split("/")[-2:])

            print(f"    {color}{BOLD}{tag} {k.get('name', '?')}{RESET}  {DIM}HP:{hp}  Fight:{dur}s  {k.get('time','')}{RESET}")
            if mods:
                print(f"      {DIM}Mods: {', '.join(mods[:4])}{RESET}")
            if variety:
                print(f"      {DIM}Variety: {variety}{RESET}")
        print()

    # Footer
    print(f"  {DIM}Press Ctrl+C to exit  |  Dashboard: http://localhost:5555  |  Updated: {datetime.now().strftime('%H:%M:%S')}{RESET}")


def main():
    # Enable ANSI on Windows
    os.system("")

    session_start = time.time()
    last_data = None

    print(f"{BOLD}PoE Kill Tracker — Terminal Dashboard{RESET}")
    print(f"Reading from: {DATA_PATH}")
    print(f"Waiting for ExileApi data...")

    while True:
        try:
            if os.path.exists(DATA_PATH):
                with open(DATA_PATH, "r", encoding="utf-8") as f:
                    data = json.load(f)
                draw(data, session_start, last_data)
                last_data = data
            else:
                print(f"\r{DIM}Waiting for ExileApi data file...{RESET}", end="")
        except json.JSONDecodeError:
            pass  # File being written
        except KeyboardInterrupt:
            print(f"\n{BOLD}Bye!{RESET}")
            break
        except Exception as e:
            print(f"\r{RED}Error: {e}{RESET}", end="")

        time.sleep(1)


if __name__ == "__main__":
    main()
