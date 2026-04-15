# PoE Kill Tracker

A local desktop app that reads Path of Exile 1's game memory in real-time to track every monster kill with full details. Built with [ExileApi](https://github.com/exApiTools/ExileApi-Compiled) for memory reading, Python for data processing, and tkinter for the UI.

**Free and open source. Not affiliated with or endorsed by Grinding Gear Games.**

## Features

- **Real-time kill tracking** — every monster kill logged with timestamp, name, rarity, area, and character
- **Rarity classification** — Normal, Officers (blue/Magic), Generals (yellow/Rare), Uniques (orange)
- **Per-character stats** — switch between characters to see individual historical data
- **Fight auto-recording** — screen automatically recorded when fighting Generals or Uniques, saved as MP4 with NVIDIA NVENC hardware encoding
- **Fight library** — browse and replay fight recordings filtered by character, with VLC integration
- **Monster name cleanup** — internal codenames converted to readable names
- **Sorting** — sort Generals & Uniques by newest, HP, level, fight duration, or rarity
- **Split monster view** — Normal monsters on the left, Officers & Generals on the right with color coding
- **Permanent SQLite storage** — all kills saved forever, queryable by day/week/character
- **Auto-start** — automatically launches when PoE starts via Steam
- **Desktop app** — native Windows UI, no browser needed

## Requirements

- **Windows 10/11**
- **Path of Exile 1** (Steam version) — must run in **Windowed** or **Windowed Fullscreen** mode
- **Python 3.12+** (with tkinter)
- **NVIDIA GPU** (for NVENC hardware-accelerated fight recording)
- **.NET 10 SDK + Desktop Runtime**
- **.NET Framework 4.8.1 Developer Pack**
- **ffmpeg** (with NVENC support)
- **VLC** (optional, for watching fight recordings)

## Quick Setup

### 1. Install dependencies

Run `setup.bat` as administrator, or install manually:

```
winget install Python.Python.3.12
winget install Microsoft.DotNet.DesktopRuntime.10
winget install Microsoft.DotNet.SDK.10
winget install Microsoft.DotNet.Framework.DeveloperPack_4
winget install Gyan.FFmpeg
winget install VideoLAN.VLC
pip install flask
```

### 2. Download ExileApi

Download the latest release from [exApiTools/ExileApi-Compiled](https://github.com/exApiTools/ExileApi-Compiled) and extract it into the `ExileApi/` folder. The folder should contain `Loader.exe` and all the DLLs.

### 3. Build the KillExporter plugin

```bat
set PATH=C:\Program Files\dotnet;%PATH%
set exapiPackage=%cd%\ExileApi
cd ExileApi\Plugins\Source\KillExporter
dotnet build -c Release -o ..\..\Compiled\KillExporter
```

### 4. Disable unnecessary ExileApi plugins

Move all folders from `ExileApi/Plugins/Compiled/` to `ExileApi/Plugins/_disabled/` **except** `KillExporter`. This prevents overlay text on your game screen.

### 5. Configure ExileApi

After first run, edit `ExileApi/config/settings.json`:
- Set `DebugSettings.HideAllDebugging.Value` to `true`
- Set `LoggingSettings.MinimumLogLevel.Value` to `"Fatal"`

### 6. Create desktop shortcut

Create a shortcut to `launch_poe.cmd` on your desktop. Optional: use `killtracker.ico` as the icon.

### 7. Auto-start (optional)

Create a shortcut to `autostart.vbs` and place it in `shell:startup` (press Win+R, type `shell:startup`). This will auto-launch the tracker whenever PoE starts.

## Usage

1. Double-click **launch_poe.cmd** (or your desktop shortcut)
2. Click "Ignore" on the ExileApi SDK dialog if it appears
3. Play the game — kills are tracked automatically
4. Use the tracker app to browse stats across 4 tabs:
   - **Live** — current session kills, HP/MP, rarity breakdown
   - **Monsters** — split view of normal vs elite monsters with kill counts
   - **Generals & Uniques** — detailed cards with HP, mods, fight duration, sortable
   - **Fights** — video library with VLC playback, filtered by character

### Character switching
Use the dropdown at the top to switch between characters. Selecting a character that isn't currently playing shows their all-time historical stats from the database.

## Configuration

Edit `config.json` to customize:

```json
{
    "fights_dir": "fights",        // Where to save fight recordings (absolute or relative path)
    "exileapi_path": "ExileApi",   // Path to ExileApi installation
    "server_port": 5555,           // API server port
    "recording_fps": 24,           // Fight recording framerate
    "recording_quality": 23,       // Video quality (lower = better, 18-28 recommended)
    "recording_preset": "p4"       // NVENC preset (p1=fastest, p7=best quality)
}
```

To save recordings on a different drive (recommended if your C: drive is small):
```json
{
    "fights_dir": "E:\\PoE-Fights"
}
```

## How It Works

```
PoE Game --> ExileApi (memory reading) --> KillExporter plugin --> exileapi_data.json
                                                                        |
                                                              Python server (server.py)
                                                                   |          |
                                                              SQLite DB    ffmpeg recorder
                                                                   |
                                                          Tracker App (tracker_app.py)
```

1. **ExileApi** reads PoE's process memory — entity list, monster HP, rarity, death state
2. **KillExporter plugin** detects dead monsters each frame, writes JSON every second
3. **Python server** saves every kill to SQLite, triggers ffmpeg recording for boss fights
4. **Tracker app** reads the JSON directly for live display

### Rarity detection
- `MonsterRarity.White (0)` = Normal
- `MonsterRarity.Magic (1)` = Officer (blue pack leaders)
- `MonsterRarity.Rare (2)` = General (yellow rare monsters)
- `MonsterRarity.Unique (3)` = Unique (orange named uniques)

Note: In PoE, only pack **leaders** have Magic/Rare rarity. Regular blue-glowing pack members are still Normal rarity in memory.

## API Endpoints

The server exposes a REST API at `http://localhost:5555`:

| Endpoint | Description |
|----------|-------------|
| `GET /api/live` | Current live state, kills, rarity, active fights |
| `GET /api/session` | Current session stats + area history |
| `GET /api/characters` | All characters with totals |
| `GET /api/character_stats/<name>` | Per-character daily breakdown |
| `GET /api/daily_stats` | Kills per day with rarity breakdown |
| `GET /api/notable_history` | All generals/uniques ever killed |
| `GET /api/fights` | Fight video list |
| `GET /api/fights/<filename>` | Serve a fight video |
| `GET /api/alltime` | Grand totals across all characters |

## Known Issues

- **ExileApi SDK dialog** — appears on startup, click "Ignore". Do NOT click "Don't ask again" as it disables plugin compilation permanently
- **ExileApi needs PoE running first** — the game process must exist for ExileApi to attach
- **Generated rare names** — PoE's generated names like "Gutspewer the Vile" may not be captured; ExileApi returns the base type name instead
- **No audio in recordings** — requires a virtual audio cable (not included)
- **ExileApi breaks on PoE patches** — update ExileApi-Compiled when PoE updates

## Credits

- Built with [Claude Code](https://claude.ai/claude-code) by [Anthropic](https://anthropic.com) (Claude Opus)
- Memory reading powered by [ExileApi](https://github.com/exApiTools/ExileApi-Compiled)
- Screen recording via [ffmpeg](https://ffmpeg.org/) with NVIDIA NVENC

## License

MIT License — see [LICENSE](LICENSE)

## Disclaimer

This tool reads game memory, which may violate Path of Exile's Terms of Service. Use at your own risk. The authors are not responsible for any account actions taken by Grinding Gear Games.
