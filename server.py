"""
PoE1 Kill Tracker — Backend Server
Monitors client.txt, auto-sends /kills, persists all data to SQLite.
"""

import os
import re
import time
import json
import sqlite3
import threading
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

from flask import Flask, jsonify, send_file, request

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
APP_DIR = os.path.dirname(os.path.abspath(__file__))
_cfg_path = os.path.join(APP_DIR, "config.json")
_cfg = json.load(open(_cfg_path)) if os.path.exists(_cfg_path) else {}

DB_PATH = os.path.join(APP_DIR, "kill_data.db")
DASHBOARD_PATH = os.path.join(APP_DIR, "dashboard.html")
LOGS_DIR = os.path.join(APP_DIR, "logs")
_fights = _cfg.get("fights_dir", "fights")
FIGHTS_DIR = _fights if os.path.isabs(_fights) else os.path.join(APP_DIR, _fights)
POLL_INTERVAL = 1.0
KILLS_CMD_INTERVAL = 30.0
HOST = "127.0.0.1"
PORT = _cfg.get("server_port", 5555)
FIGHT_RECORD_EXTRA_SEC = 2
RECORDING_FPS = str(_cfg.get("recording_fps", 24))
RECORDING_QP = str(_cfg.get("recording_quality", 23))
RECORDING_PRESET = _cfg.get("recording_preset", "p4")

# ---------------------------------------------------------------------------
# Globals (shared with watcher thread)
# ---------------------------------------------------------------------------
state = {
    "current_character": None,
    "current_class": None,
    "current_level": None,
    "current_area": None,
    "current_area_id": None,
    "current_area_level": None,
    "area_entered_at": None,
    "session_id": None,
    "area_visit_id": None,
    "area_kills": 0,
    "last_kills_total": None,   # last raw /kills number for this area
    "session_start": None,
    "log_path": None,
    "log_offset": 0,
    "running": True,
    "last_kills_cmd_time": 0,
    "poe_running": False,
    "_last_kill_types": {},       # track previous by_type to detect new kills
    "_last_notable_count": 0,     # track notable kills count
}
state_lock = threading.Lock()

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS characters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            class TEXT,
            league TEXT,
            first_seen TEXT NOT NULL,
            last_seen TEXT NOT NULL,
            current_level INTEGER DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            character_id INTEGER,
            start_time TEXT NOT NULL,
            end_time TEXT,
            total_kills INTEGER DEFAULT 0,
            total_deaths INTEGER DEFAULT 0,
            total_areas INTEGER DEFAULT 0,
            FOREIGN KEY (character_id) REFERENCES characters(id)
        );

        CREATE TABLE IF NOT EXISTS area_visits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER,
            character_id INTEGER,
            area_name TEXT,
            area_id TEXT,
            area_level INTEGER,
            entered_at TEXT NOT NULL,
            left_at TEXT,
            kills INTEGER DEFAULT 0,
            kills_per_hour REAL DEFAULT 0,
            FOREIGN KEY (session_id) REFERENCES sessions(id),
            FOREIGN KEY (character_id) REFERENCES characters(id)
        );

        CREATE TABLE IF NOT EXISTS kill_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            area_visit_id INTEGER,
            timestamp TEXT NOT NULL,
            total_kills_reported INTEGER,
            delta_kills INTEGER DEFAULT 0,
            FOREIGN KEY (area_visit_id) REFERENCES area_visits(id)
        );

        CREATE TABLE IF NOT EXISTS level_ups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            character_id INTEGER,
            session_id INTEGER,
            level INTEGER,
            area_name TEXT,
            timestamp TEXT NOT NULL,
            FOREIGN KEY (character_id) REFERENCES characters(id),
            FOREIGN KEY (session_id) REFERENCES sessions(id)
        );

        CREATE TABLE IF NOT EXISTS kills (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER,
            character_id INTEGER,
            area_visit_id INTEGER,
            timestamp TEXT NOT NULL,
            monster_name TEXT NOT NULL,
            monster_rarity TEXT DEFAULT 'normal',
            monster_variety TEXT,
            area_name TEXT,
            area_level INTEGER,
            FOREIGN KEY (session_id) REFERENCES sessions(id),
            FOREIGN KEY (character_id) REFERENCES characters(id),
            FOREIGN KEY (area_visit_id) REFERENCES area_visits(id)
        );

        CREATE TABLE IF NOT EXISTS notable_kills (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kill_id INTEGER,
            session_id INTEGER,
            character_id INTEGER,
            timestamp TEXT NOT NULL,
            monster_name TEXT NOT NULL,
            monster_rarity TEXT,
            monster_variety TEXT,
            area_name TEXT,
            area_level INTEGER,
            max_hp INTEGER,
            max_es INTEGER,
            fight_duration_sec REAL,
            mods TEXT,
            stats TEXT,
            video_file TEXT,
            FOREIGN KEY (kill_id) REFERENCES kills(id),
            FOREIGN KEY (session_id) REFERENCES sessions(id),
            FOREIGN KEY (character_id) REFERENCES characters(id)
        );

        CREATE INDEX IF NOT EXISTS idx_kills_timestamp ON kills(timestamp);
        CREATE INDEX IF NOT EXISTS idx_kills_rarity ON kills(monster_rarity);
        CREATE INDEX IF NOT EXISTS idx_kills_session ON kills(session_id);
        CREATE INDEX IF NOT EXISTS idx_kills_area ON kills(area_name);
    """)
    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# Character / Session helpers
# ---------------------------------------------------------------------------

def upsert_character(conn, name, char_class=None, level=None):
    now = datetime.now().isoformat()
    row = conn.execute("SELECT id, current_level FROM characters WHERE name = ?", (name,)).fetchone()
    if row:
        updates = ["last_seen = ?"]
        params = [now]
        if char_class:
            updates.append("class = ?")
            params.append(char_class)
        if level:
            updates.append("current_level = ?")
            params.append(level)
        params.append(row["id"])
        conn.execute(f"UPDATE characters SET {', '.join(updates)} WHERE id = ?", params)
        conn.commit()
        return row["id"]
    else:
        cur = conn.execute(
            "INSERT INTO characters (name, class, first_seen, last_seen, current_level) VALUES (?,?,?,?,?)",
            (name, char_class, now, now, level or 1),
        )
        conn.commit()
        return cur.lastrowid


def start_session(conn, character_id):
    now = datetime.now().isoformat()
    cur = conn.execute(
        "INSERT INTO sessions (character_id, start_time) VALUES (?,?)",
        (character_id, now),
    )
    conn.commit()
    return cur.lastrowid


def end_current_area_visit(conn):
    """Close out the current area visit with final stats."""
    if not state["area_visit_id"]:
        return
    now = datetime.now().isoformat()
    entered = state["area_entered_at"]
    kills = state["area_kills"]
    kph = 0
    if entered:
        try:
            dt = datetime.fromisoformat(entered)
            elapsed_h = max((datetime.now() - dt).total_seconds() / 3600, 0.001)
            kph = round(kills / elapsed_h, 1)
        except Exception:
            pass
    conn.execute(
        "UPDATE area_visits SET left_at=?, kills=?, kills_per_hour=? WHERE id=?",
        (now, kills, kph, state["area_visit_id"]),
    )
    # update session totals
    if state["session_id"]:
        conn.execute(
            "UPDATE sessions SET total_kills = total_kills + ?, total_areas = total_areas + 1 WHERE id = ?",
            (kills, state["session_id"]),
        )
    conn.commit()


def export_session_log(conn, session_id):
    """Export a session to a JSON log file in the logs/ folder."""
    if not session_id:
        return
    os.makedirs(LOGS_DIR, exist_ok=True)
    session = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
    if not session:
        return
    areas = conn.execute(
        "SELECT * FROM area_visits WHERE session_id = ? ORDER BY entered_at", (session_id,)
    ).fetchall()
    char = None
    if session["character_id"]:
        char = conn.execute("SELECT * FROM characters WHERE id = ?", (session["character_id"],)).fetchone()
    level_ups = conn.execute(
        "SELECT * FROM level_ups WHERE session_id = ? ORDER BY timestamp", (session_id,)
    ).fetchall()
    snapshots = []
    for a in areas:
        snaps = conn.execute(
            "SELECT * FROM kill_snapshots WHERE area_visit_id = ? ORDER BY timestamp", (a["id"],)
        ).fetchall()
        snapshots.extend([dict(s) for s in snaps])

    log_data = {
        "session": dict(session),
        "character": dict(char) if char else None,
        "areas": [dict(a) for a in areas],
        "level_ups": [dict(l) for l in level_ups],
        "kill_snapshots": snapshots,
        "exported_at": datetime.now().isoformat(),
    }

    # Filename: YYYY-MM-DD_HHmmss_CharName.json
    ts = session["start_time"].replace(":", "").replace("-", "").replace("T", "_")[:15]
    char_name = char["name"] if char else "unknown"
    safe_name = re.sub(r'[^\w\-]', '_', char_name)
    filename = f"{ts}_{safe_name}.json"
    filepath = os.path.join(LOGS_DIR, filename)

    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(log_data, f, indent=2, ensure_ascii=False)
    print(f"[log] Exported session {session_id} -> {filepath}")
    return filepath


def start_area_visit(conn, area_name, area_id=None, area_level=None):
    end_current_area_visit(conn)
    now = datetime.now().isoformat()
    char_id = None
    if state["current_character"]:
        char_id = upsert_character(conn, state["current_character"], state["current_class"], state["current_level"])
    if not state["session_id"] and char_id:
        state["session_id"] = start_session(conn, char_id)
    elif not state["session_id"]:
        state["session_id"] = start_session(conn, None)

    cur = conn.execute(
        "INSERT INTO area_visits (session_id, character_id, area_name, area_id, area_level, entered_at) VALUES (?,?,?,?,?,?)",
        (state["session_id"], char_id, area_name, area_id, area_level, now),
    )
    conn.commit()
    state["area_visit_id"] = cur.lastrowid
    state["area_entered_at"] = now
    state["area_kills"] = 0
    state["last_kills_total"] = None
    state["current_area"] = area_name
    state["current_area_id"] = area_id
    state["current_area_level"] = area_level


# ---------------------------------------------------------------------------
# Log Parsing
# ---------------------------------------------------------------------------

# Regex patterns for client.txt
RE_ENTERED = re.compile(r"You have entered (.+)\.")
RE_GENERATING = re.compile(r"Generating level (\d+) area \"([^\"]+)\" with seed (\d+)")
RE_KILLED = re.compile(r"You have killed (\d+) monsters? in this area")
RE_LEVEL_UP = re.compile(r"(.+?) \((.+?)\) is now level (\d+)")
RE_WHOIS = re.compile(r"(\S+) is a level (\d+) (.+?) in the (.+)")
RE_DEATH = re.compile(r"has been slain|You have been slain|has died")
RE_TIMESTAMP = re.compile(r"^(\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2})")


def parse_line(line, conn):
    line = line.strip()
    if not line:
        return

    # Area entered
    m = RE_ENTERED.search(line)
    if m:
        area_name = m.group(1)
        # We might get a Generating line right before, use stored values
        start_area_visit(conn, area_name, state.get("_pending_area_id"), state.get("_pending_area_level"))
        state["_pending_area_id"] = None
        state["_pending_area_level"] = None
        return

    # Generating level (comes before "You have entered")
    m = RE_GENERATING.search(line)
    if m:
        state["_pending_area_level"] = int(m.group(1))
        state["_pending_area_id"] = m.group(2)
        return

    # Kill count from /kills command
    m = RE_KILLED.search(line)
    if m:
        total_reported = int(m.group(1))
        if state["last_kills_total"] is None:
            # First reading in this area — this IS the kill count
            delta = total_reported
        else:
            delta = max(0, total_reported - state["last_kills_total"])
        state["last_kills_total"] = total_reported
        state["area_kills"] = total_reported  # /kills reports area total
        # Save snapshot
        if state["area_visit_id"]:
            now = datetime.now().isoformat()
            conn.execute(
                "INSERT INTO kill_snapshots (area_visit_id, timestamp, total_kills_reported, delta_kills) VALUES (?,?,?,?)",
                (state["area_visit_id"], now, total_reported, delta),
            )
            conn.execute(
                "UPDATE area_visits SET kills = ? WHERE id = ?",
                (total_reported, state["area_visit_id"]),
            )
            conn.commit()
        return

    # Level up
    m = RE_LEVEL_UP.search(line)
    if m:
        char_name = m.group(1).strip()
        char_class = m.group(2).strip()
        level = int(m.group(3))
        state["current_character"] = char_name
        state["current_class"] = char_class
        state["current_level"] = level
        char_id = upsert_character(conn, char_name, char_class, level)
        if state["session_id"]:
            conn.execute(
                "INSERT INTO level_ups (character_id, session_id, level, area_name, timestamp) VALUES (?,?,?,?,?)",
                (char_id, state["session_id"], level, state["current_area"], datetime.now().isoformat()),
            )
            # Update session character if needed
            conn.execute("UPDATE sessions SET character_id = ? WHERE id = ? AND character_id IS NULL", (char_id, state["session_id"]))
            conn.commit()
        return

    # Death
    m = RE_DEATH.search(line)
    if m:
        if state["session_id"]:
            conn.execute("UPDATE sessions SET total_deaths = total_deaths + 1 WHERE id = ?", (state["session_id"],))
            conn.commit()
        return


# ---------------------------------------------------------------------------
# Client.txt finder
# ---------------------------------------------------------------------------

def find_client_txt():
    """Try to find PoE's client.txt from running process or common paths."""
    # Try to find from running process
    try:
        result = subprocess.run(
            ["powershell", "-Command",
             "(Get-Process -Name 'PathOfExile','PathOfExileSteam','PathOfExile_x64','PathOfExileSteam_x64' -ErrorAction SilentlyContinue | Select-Object -First 1).Path"],
            capture_output=True, text=True, timeout=5
        )
        exe_path = result.stdout.strip()
        if exe_path:
            game_dir = os.path.dirname(exe_path)
            log_path = os.path.join(game_dir, "logs", "Client.txt")
            if os.path.exists(log_path):
                return log_path
    except Exception:
        pass

    # Common paths
    common = [
        r"C:\Program Files (x86)\Grinding Gear Games\Path of Exile\logs\Client.txt",
        r"C:\Program Files\Grinding Gear Games\Path of Exile\logs\Client.txt",
        r"C:\Program Files (x86)\Steam\steamapps\common\Path of Exile\logs\Client.txt",
        r"D:\SteamLibrary\steamapps\common\Path of Exile\logs\Client.txt",
        r"E:\SteamLibrary\steamapps\common\Path of Exile\logs\Client.txt",
    ]
    for p in common:
        if os.path.exists(p):
            return p

    # Search Steam library folders
    try:
        result = subprocess.run(
            ["powershell", "-Command",
             r"Get-ChildItem -Path 'C:\','D:\','E:\' -Recurse -Filter 'Client.txt' -ErrorAction SilentlyContinue | Where-Object { $_.DirectoryName -match 'Path of Exile.*logs' } | Select-Object -First 1 -ExpandProperty FullName"],
            capture_output=True, text=True, timeout=15
        )
        path = result.stdout.strip()
        if path and os.path.exists(path):
            return path
    except Exception:
        pass

    return None


# ---------------------------------------------------------------------------
# ExileApi data reader
# ---------------------------------------------------------------------------
EXILEAPI_DATA_PATH = os.path.join(APP_DIR, "exileapi_data.json")

def read_exileapi_data():
    """Read kill/entity data written by our ExileApi plugin."""
    if not os.path.exists(EXILEAPI_DATA_PATH):
        return None
    try:
        mtime = os.path.getmtime(EXILEAPI_DATA_PATH)
        # Only read if file was updated in last 10 seconds (ExileApi is running)
        if time.time() - mtime > 10:
            state["poe_running"] = False
            return None
        state["poe_running"] = True
        with open(EXILEAPI_DATA_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"[exileapi] Error reading data: {e}")
        return None


def process_exileapi_data(data, conn):
    """Process kill data from ExileApi plugin output."""
    if not data:
        return

    # Update character info
    player = data.get("player", {})
    if player.get("name") and player["name"] != state["current_character"]:
        state["current_character"] = player["name"]
        state["current_class"] = player.get("class")
        state["current_level"] = player.get("level")
        char_id = upsert_character(conn, player["name"], player.get("class"), player.get("level"))
        if state["session_id"]:
            conn.execute("UPDATE sessions SET character_id = ? WHERE id = ? AND character_id IS NULL",
                        (char_id, state["session_id"]))
            conn.commit()
    elif player.get("level") and player["level"] != state["current_level"]:
        old_level = state["current_level"]
        state["current_level"] = player["level"]
        if state["current_character"]:
            char_id = upsert_character(conn, state["current_character"], state["current_class"], player["level"])
            if state["session_id"] and old_level and player["level"] > old_level:
                conn.execute(
                    "INSERT INTO level_ups (character_id, session_id, level, area_name, timestamp) VALUES (?,?,?,?,?)",
                    (char_id, state["session_id"], player["level"], state["current_area"], datetime.now().isoformat()),
                )
                conn.commit()

    # Update area info
    area = data.get("area", {})
    area_name = area.get("name")
    if area_name and area_name != state["current_area"]:
        start_area_visit(conn, area_name, area.get("id"), area.get("level"))

    # Update kill count from ExileApi
    kills = data.get("kills", {})
    area_kills = kills.get("area_total", 0)
    if area_kills != state["area_kills"] and area_kills > 0:
        old_kills = state["area_kills"]
        state["area_kills"] = area_kills
        # Save snapshot
        if state["area_visit_id"]:
            now = datetime.now().isoformat()
            conn.execute(
                "INSERT INTO kill_snapshots (area_visit_id, timestamp, total_kills_reported, delta_kills) VALUES (?,?,?,?)",
                (state["area_visit_id"], now, area_kills, area_kills - old_kills),
            )
            conn.execute("UPDATE area_visits SET kills = ? WHERE id = ?", (area_kills, state["area_visit_id"]))
            conn.commit()

    # Store recent kills detail (monster types) for the dashboard
    state["recent_kill_types"] = kills.get("by_type", {})
    state["session_kill_types"] = kills.get("session_by_type", {})
    state["session_kill_total"] = kills.get("session_total", 0)
    state["area_by_rarity"] = kills.get("area_by_rarity", {})
    state["session_by_rarity"] = kills.get("session_by_rarity", {})
    state["notable_kills_area"] = data.get("notable_kills_area", [])
    state["notable_kills_session"] = data.get("notable_kills_session", [])
    state["active_fights"] = data.get("active_fights", [])
    state["completed_fights"] = data.get("completed_fights", [])

    # --- Save individual kills to DB by diffing session_by_type ---
    current_types = kills.get("session_by_type", {})
    prev_types = state.get("_last_kill_types", {})
    now = datetime.now().isoformat()
    area_name = data.get("area", {}).get("name", "")
    area_level = data.get("area", {}).get("level", 0)
    char_id = None
    if state["current_character"]:
        char_id = conn.execute("SELECT id FROM characters WHERE name = ?", (state["current_character"],)).fetchone()
        char_id = char_id["id"] if char_id else None

    new_kills_inserted = False
    for monster_name, count in current_types.items():
        prev_count = prev_types.get(monster_name, 0)
        if count > prev_count:
            delta = count - prev_count
            # Determine rarity from the label
            rarity = "normal"
            clean_name = monster_name
            if monster_name.startswith("[officer] "):
                rarity = "officer"
                clean_name = monster_name[10:]
            elif monster_name.startswith("[general] "):
                rarity = "general"
                clean_name = monster_name[10:]
            elif monster_name.startswith("[unique] "):
                rarity = "unique"
                clean_name = monster_name[9:]

            for _ in range(delta):
                conn.execute(
                    "INSERT INTO kills (session_id, character_id, area_visit_id, timestamp, monster_name, monster_rarity, area_name, area_level) VALUES (?,?,?,?,?,?,?,?)",
                    (state["session_id"], char_id, state["area_visit_id"], now, clean_name, rarity, area_name, area_level),
                )
                new_kills_inserted = True

    if new_kills_inserted:
        conn.commit()
    state["_last_kill_types"] = dict(current_types)

    # --- Save notable kills (generals/uniques) with full stats ---
    notable_session = data.get("notable_kills_session", [])
    prev_notable_count = state.get("_last_notable_count", 0)
    if len(notable_session) > prev_notable_count:
        for nk in notable_session[prev_notable_count:]:
            mods_json = json.dumps(nk.get("mods", []))
            stats_json = json.dumps(nk.get("stats", {}))
            # Find matching video file
            video_file = None
            safe_name = re.sub(r'[^\w\-]', '_', nk.get("name", ""))[:40]
            for f in os.listdir(FIGHTS_DIR) if os.path.exists(FIGHTS_DIR) else []:
                if safe_name in f and f.endswith(".mp4"):
                    video_file = f

            conn.execute(
                "INSERT INTO notable_kills (session_id, character_id, timestamp, monster_name, monster_rarity, monster_variety, area_name, area_level, max_hp, max_es, fight_duration_sec, mods, stats, video_file) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (state["session_id"], char_id, now, nk.get("name", ""), nk.get("rarity", ""), nk.get("variety", ""),
                 area_name, area_level, nk.get("max_hp"), nk.get("max_es"), nk.get("fight_duration_sec"),
                 mods_json, stats_json, video_file),
            )
        conn.commit()
    state["_last_notable_count"] = len(notable_session)


# ---------------------------------------------------------------------------
# Fight Recorder (ffmpeg screen capture)
# ---------------------------------------------------------------------------
fight_recorder = {
    "recording": False,
    "process": None,
    "fight_name": None,
    "output_path": None,
    "stop_timer": None,       # time.time() when we should stop
    "tracked_fights": set(),  # fight_start timestamps we've already handled
    "completed_index": 0,     # how many completed fights we've processed
}


def start_fight_recording(fight_name, fight_rarity):
    """Start recording the screen with ffmpeg."""
    if fight_recorder["recording"]:
        fight_recorder["stop_timer"] = None
        fight_recorder["fight_name"] = fight_name
        return

    os.makedirs(FIGHTS_DIR, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    char_name = state.get("current_character") or "unknown"
    safe_char = re.sub(r'[^\w\-]', '_', char_name)[:20]
    safe_name = re.sub(r'[^\w\-]', '_', fight_name)[:40]
    filename = f"{ts}_{safe_char}_{fight_rarity}_{safe_name}.mp4"
    filepath = os.path.join(FIGHTS_DIR, filename)

    try:
        # Full screen capture with NVIDIA hardware encoding
        # 24fps, QP 23 (high quality), preset p4 (balanced)
        cmd = [
            "ffmpeg", "-y",
            "-f", "gdigrab",
            "-framerate", RECORDING_FPS,
            "-i", "desktop",
            "-c:v", "h264_nvenc",
            "-preset", RECORDING_PRESET,
            "-rc", "constqp",
            "-qp", RECORDING_QP,
            "-pix_fmt", "yuv420p",
            filepath,
        ]
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        fight_recorder["recording"] = True
        fight_recorder["process"] = proc
        fight_recorder["fight_name"] = fight_name
        fight_recorder["output_path"] = filepath
        fight_recorder["stop_timer"] = None
        print(f"[recorder] Started recording: {filename}")
    except Exception as e:
        print(f"[recorder] Failed to start: {e}")


def stop_fight_recording():
    """Stop the ffmpeg recording gracefully."""
    if not fight_recorder["recording"] or not fight_recorder["process"]:
        return
    try:
        # Send 'q' to ffmpeg stdin to stop gracefully
        fight_recorder["process"].stdin.write(b"q")
        fight_recorder["process"].stdin.flush()
        fight_recorder["process"].wait(timeout=5)
    except Exception:
        try:
            fight_recorder["process"].kill()
        except Exception:
            pass

    filepath = fight_recorder["output_path"]
    print(f"[recorder] Stopped recording: {filepath}")

    # Save fight metadata alongside the video
    if filepath and os.path.exists(filepath):
        meta = {
            "fight_name": fight_recorder["fight_name"],
            "character": state.get("current_character", "unknown"),
            "video_file": os.path.basename(filepath),
            "recorded_at": datetime.now().isoformat(),
            "size_mb": round(os.path.getsize(filepath) / 1024 / 1024, 2),
        }
        meta_path = filepath.replace(".mp4", ".json")
        with open(meta_path, "w") as f:
            json.dump(meta, f, indent=2)

    fight_recorder["recording"] = False
    fight_recorder["process"] = None
    fight_recorder["output_path"] = None
    fight_recorder["fight_name"] = None
    fight_recorder["stop_timer"] = None


def check_fight_recording():
    """Called every tick — start/stop recording based on active fights."""
    active = state.get("active_fights", [])
    completed = state.get("completed_fights", [])

    # If there are active general/unique fights, start recording
    if active and not fight_recorder["recording"]:
        f = active[0]
        start_fight_recording(f.get("name", "Unknown"), f.get("rarity", "general"))
        fight_recorder["stop_timer"] = None

    # If recording and fights are still active, cancel any stop timer
    if active and fight_recorder["recording"]:
        fight_recorder["stop_timer"] = None

    # Check for newly completed fights — schedule stop after 2 seconds
    new_completed = len(completed)
    if new_completed > fight_recorder["completed_index"]:
        fight_recorder["completed_index"] = new_completed
        if fight_recorder["recording"] and not active:
            # No more active fights — schedule stop in 2 seconds
            fight_recorder["stop_timer"] = time.time() + FIGHT_RECORD_EXTRA_SEC

    # If stop timer expired, stop recording
    if fight_recorder["stop_timer"] and time.time() >= fight_recorder["stop_timer"]:
        stop_fight_recording()


# ---------------------------------------------------------------------------
# Watcher Thread
# ---------------------------------------------------------------------------

def watcher_loop():
    """Main loop: tail client.txt for area/level events + read ExileApi for kills."""
    conn = get_db()

    # Find client.txt
    while state["running"]:
        log_path = find_client_txt()
        if log_path:
            state["log_path"] = log_path
            print(f"[watcher] Found client.txt: {log_path}")
            break
        print("[watcher] client.txt not found, retrying in 5s...")
        time.sleep(5)

    if not state["running"]:
        return

    # Seek to end of file (only process new lines)
    try:
        state["log_offset"] = os.path.getsize(state["log_path"])
    except Exception:
        state["log_offset"] = 0

    # Start a session
    state["session_start"] = datetime.now().isoformat()

    print(f"[watcher] Monitoring from offset {state['log_offset']}")
    print(f"[watcher] ExileApi data file: {EXILEAPI_DATA_PATH}")

    while state["running"]:
        try:
            # Read new lines from client.txt (area transitions, level ups, deaths)
            current_size = os.path.getsize(state["log_path"])
            if current_size > state["log_offset"]:
                with open(state["log_path"], "r", encoding="utf-8", errors="replace") as f:
                    f.seek(state["log_offset"])
                    new_data = f.read()
                    state["log_offset"] = f.tell()

                for line in new_data.split("\n"):
                    parse_line(line, conn)

            elif current_size < state["log_offset"]:
                # File was truncated (new session?), reset
                state["log_offset"] = 0

            # Read ExileApi data (kills, monster types, player stats)
            exileapi_data = read_exileapi_data()
            if exileapi_data:
                process_exileapi_data(exileapi_data, conn)

            # Check if we need to start/stop fight recording
            check_fight_recording()

        except Exception as e:
            print(f"[watcher] Error: {e}")

        time.sleep(POLL_INTERVAL)

    # Cleanup: close current area and session, export log
    end_current_area_visit(conn)
    if state["session_id"]:
        conn.execute("UPDATE sessions SET end_time = ? WHERE id = ?",
                     (datetime.now().isoformat(), state["session_id"]))
        conn.commit()
        export_session_log(conn, state["session_id"])
    conn.close()


# ---------------------------------------------------------------------------
# Flask App
# ---------------------------------------------------------------------------

app = Flask(__name__)


@app.route("/")
def index():
    response = send_file(DASHBOARD_PATH)
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return response


@app.route("/api/live")
def api_live():
    """Current live state."""
    with state_lock:
        kph = 0
        time_in_area = 0
        if state["area_entered_at"]:
            try:
                dt = datetime.fromisoformat(state["area_entered_at"])
                elapsed = (datetime.now() - dt).total_seconds()
                time_in_area = int(elapsed)
                if elapsed > 0:
                    kph = round(state["area_kills"] / (elapsed / 3600), 1)
            except Exception:
                pass

        session_time = 0
        if state["session_start"]:
            try:
                dt = datetime.fromisoformat(state["session_start"])
                session_time = int((datetime.now() - dt).total_seconds())
            except Exception:
                pass

        return jsonify({
            "character": state["current_character"],
            "char_class": state["current_class"],
            "level": state["current_level"],
            "area": state["current_area"],
            "area_id": state["current_area_id"],
            "area_level": state["current_area_level"],
            "area_kills": state["area_kills"],
            "time_in_area": time_in_area,
            "kills_per_hour": kph,
            "session_time": session_time,
            "log_path": state["log_path"],
            "poe_running": state["poe_running"],
            "kill_types": state.get("recent_kill_types", {}),
            "session_kill_types": state.get("session_kill_types", {}),
            "session_kill_total": state.get("session_kill_total", 0),
            "area_by_rarity": state.get("area_by_rarity", {}),
            "session_by_rarity": state.get("session_by_rarity", {}),
            "notable_kills_area": state.get("notable_kills_area", []),
            "notable_kills_session": state.get("notable_kills_session", []),
            "exileapi_connected": os.path.exists(EXILEAPI_DATA_PATH) and (time.time() - os.path.getmtime(EXILEAPI_DATA_PATH) < 60) if os.path.exists(EXILEAPI_DATA_PATH) else False,
            "recording": fight_recorder["recording"],
            "recording_fight": fight_recorder["fight_name"],
            "active_fights": state.get("active_fights", []),
        })


@app.route("/api/session")
def api_session():
    """Current session stats."""
    conn = get_db()
    session_id = state["session_id"]
    if not session_id:
        conn.close()
        return jsonify({"areas": [], "total_kills": 0, "total_areas": 0, "total_deaths": 0})

    session = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
    areas = conn.execute(
        "SELECT * FROM area_visits WHERE session_id = ? ORDER BY entered_at DESC",
        (session_id,)
    ).fetchall()
    conn.close()

    return jsonify({
        "session": dict(session) if session else None,
        "areas": [dict(a) for a in areas],
        "total_kills": (session["total_kills"] if session else 0) + state["area_kills"],
        "total_areas": (session["total_areas"] if session else 0) + (1 if state["current_area"] else 0),
        "total_deaths": session["total_deaths"] if session else 0,
    })


@app.route("/api/characters")
def api_characters():
    """All characters with all-time stats."""
    conn = get_db()
    chars = conn.execute("""
        SELECT c.*,
            COALESCE(SUM(s.total_kills), 0) as total_kills,
            COALESCE(SUM(s.total_deaths), 0) as total_deaths,
            COALESCE(SUM(s.total_areas), 0) as total_areas,
            COUNT(s.id) as total_sessions
        FROM characters c
        LEFT JOIN sessions s ON s.character_id = c.id
        GROUP BY c.id
        ORDER BY c.last_seen DESC
    """).fetchall()
    conn.close()
    return jsonify([dict(c) for c in chars])


@app.route("/api/alltime")
def api_alltime():
    """Grand totals across all characters."""
    conn = get_db()
    row = conn.execute("""
        SELECT
            COALESCE(SUM(total_kills), 0) as total_kills,
            COALESCE(SUM(total_deaths), 0) as total_deaths,
            COALESCE(SUM(total_areas), 0) as total_areas,
            COUNT(*) as total_sessions
        FROM sessions
    """).fetchone()
    char_count = conn.execute("SELECT COUNT(*) as c FROM characters").fetchone()["c"]

    # Top areas by kills
    top_areas = conn.execute("""
        SELECT area_name, SUM(kills) as total_kills, COUNT(*) as visits, ROUND(AVG(kills_per_hour),1) as avg_kph
        FROM area_visits WHERE area_name IS NOT NULL AND kills > 0
        GROUP BY area_name ORDER BY total_kills DESC LIMIT 20
    """).fetchall()

    # Recent sessions
    recent = conn.execute("""
        SELECT s.*, c.name as char_name, c.class as char_class
        FROM sessions s LEFT JOIN characters c ON c.id = s.character_id
        ORDER BY s.start_time DESC LIMIT 20
    """).fetchall()

    conn.close()
    return jsonify({
        "total_kills": dict(row)["total_kills"],
        "total_deaths": dict(row)["total_deaths"],
        "total_areas": dict(row)["total_areas"],
        "total_sessions": dict(row)["total_sessions"],
        "total_characters": char_count,
        "top_areas": [dict(a) for a in top_areas],
        "recent_sessions": [dict(s) for s in recent],
    })


@app.route("/api/fights")
def api_fights():
    """List all recorded fight videos."""
    os.makedirs(FIGHTS_DIR, exist_ok=True)
    fights = []
    for f in sorted(os.listdir(FIGHTS_DIR), reverse=True):
        if f.endswith(".mp4"):
            fp = os.path.join(FIGHTS_DIR, f)
            meta_path = fp.replace(".mp4", ".json")
            meta = {}
            if os.path.exists(meta_path):
                try:
                    with open(meta_path) as mf:
                        meta = json.load(mf)
                except Exception:
                    pass
            fights.append({
                "filename": f,
                "size_mb": round(os.path.getsize(fp) / 1024 / 1024, 2),
                "date": meta.get("recorded_at", ""),
                "fight_name": meta.get("fight_name", f),
            })
    return jsonify(fights)


@app.route("/api/fights/<filename>")
def api_fight_video(filename):
    """Serve a fight video."""
    filepath = os.path.join(FIGHTS_DIR, filename)
    if not os.path.exists(filepath):
        return jsonify({"error": "not found"}), 404
    return send_file(filepath, mimetype="video/mp4")


@app.route("/api/daily_stats")
def api_daily_stats():
    """Kills per day, with rarity breakdown."""
    conn = get_db()
    rows = conn.execute("""
        SELECT DATE(timestamp) as day,
            COUNT(*) as total_kills,
            SUM(CASE WHEN monster_rarity='normal' THEN 1 ELSE 0 END) as normals,
            SUM(CASE WHEN monster_rarity='officer' THEN 1 ELSE 0 END) as officers,
            SUM(CASE WHEN monster_rarity='general' THEN 1 ELSE 0 END) as generals,
            SUM(CASE WHEN monster_rarity='unique' THEN 1 ELSE 0 END) as uniques
        FROM kills
        GROUP BY DATE(timestamp)
        ORDER BY day DESC
        LIMIT 90
    """).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/character_stats/<char_name>")
def api_character_stats(char_name):
    """Per-character kill history — daily breakdown, top monsters, notable kills."""
    conn = get_db()
    char = conn.execute("SELECT id FROM characters WHERE name = ?", (char_name,)).fetchone()
    if not char:
        conn.close()
        return jsonify({"error": "character not found"}), 404
    cid = char["id"]

    totals = conn.execute("""
        SELECT COUNT(*) as total_kills,
            SUM(CASE WHEN monster_rarity='officer' THEN 1 ELSE 0 END) as officers,
            SUM(CASE WHEN monster_rarity='general' THEN 1 ELSE 0 END) as generals,
            SUM(CASE WHEN monster_rarity='unique' THEN 1 ELSE 0 END) as uniques
        FROM kills WHERE character_id = ?
    """, (cid,)).fetchone()

    daily = conn.execute("""
        SELECT DATE(timestamp) as day, COUNT(*) as kills,
            SUM(CASE WHEN monster_rarity='general' THEN 1 ELSE 0 END) as generals,
            SUM(CASE WHEN monster_rarity='unique' THEN 1 ELSE 0 END) as uniques
        FROM kills WHERE character_id = ?
        GROUP BY DATE(timestamp) ORDER BY day DESC LIMIT 30
    """, (cid,)).fetchall()

    top_monsters = conn.execute("""
        SELECT monster_name, monster_rarity, COUNT(*) as kills
        FROM kills WHERE character_id = ?
        GROUP BY monster_name, monster_rarity ORDER BY kills DESC LIMIT 20
    """, (cid,)).fetchall()

    notables = conn.execute("""
        SELECT * FROM notable_kills WHERE character_id = ? ORDER BY timestamp DESC LIMIT 50
    """, (cid,)).fetchall()

    conn.close()
    return jsonify({
        "totals": dict(totals) if totals else {},
        "daily": [dict(d) for d in daily],
        "top_monsters": [dict(m) for m in top_monsters],
        "notable_kills": [dict(n) for n in notables],
    })


@app.route("/api/notable_history")
def api_notable_history():
    """All generals and uniques ever killed, with full details."""
    conn = get_db()
    rows = conn.execute("""
        SELECT nk.*, c.name as char_name
        FROM notable_kills nk
        LEFT JOIN characters c ON c.id = nk.character_id
        ORDER BY nk.timestamp DESC
        LIMIT 500
    """).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/history")
def api_history():
    """Kill rate over time (snapshots)."""
    conn = get_db()
    # Last 200 snapshots
    snaps = conn.execute("""
        SELECT ks.timestamp, ks.total_kills_reported, ks.delta_kills, av.area_name
        FROM kill_snapshots ks
        JOIN area_visits av ON av.id = ks.area_visit_id
        ORDER BY ks.timestamp DESC LIMIT 200
    """).fetchall()
    conn.close()
    return jsonify([dict(s) for s in reversed(snaps)])


@app.route("/api/kill_types")
def api_kill_types():
    """Get monster type breakdown from ExileApi."""
    return jsonify(state.get("recent_kill_types", {}))


@app.route("/api/logs")
def api_logs():
    """List all exported session logs."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    files = []
    for f in sorted(os.listdir(LOGS_DIR), reverse=True):
        if f.endswith(".json"):
            fp = os.path.join(LOGS_DIR, f)
            size = os.path.getsize(fp)
            files.append({"filename": f, "size": size})
    return jsonify(files)


@app.route("/api/logs/<filename>")
def api_log_detail(filename):
    """Get contents of a specific session log."""
    filepath = os.path.join(LOGS_DIR, filename)
    if not os.path.exists(filepath):
        return jsonify({"error": "not found"}), 404
    return send_file(filepath, mimetype="application/json")


@app.route("/api/export_session", methods=["POST"])
def api_export_session():
    """Export current session to log file now."""
    if not state["session_id"]:
        return jsonify({"error": "no active session"}), 400
    conn = get_db()
    end_current_area_visit(conn)
    path = export_session_log(conn, state["session_id"])
    conn.close()
    return jsonify({"exported": path})


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    init_db()
    os.makedirs(LOGS_DIR, exist_ok=True)
    os.makedirs(FIGHTS_DIR, exist_ok=True)
    print(f"[server] Database: {DB_PATH}")
    print(f"[server] Logs dir: {LOGS_DIR}")
    print(f"[server] Fights dir: {FIGHTS_DIR}")
    print(f"[server] Starting watcher thread...")

    watcher = threading.Thread(target=watcher_loop, daemon=True)
    watcher.start()

    print(f"[server] Dashboard: http://{HOST}:{PORT}")
    app.run(host=HOST, port=PORT, debug=False, use_reloader=False)
