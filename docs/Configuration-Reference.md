# Configuration Reference

`config.py` is the one file you copy, fill in, and then immediately forget exists until something breaks at 2 AM. That's fine. That's what this page is for.

There is no `pip install`. There is no secret third-party Python stack hiding behind `requirements.txt`. That file is still in the repo on purpose, and it says, in so many words, that production code uses the Python standard library. Believe it. FFmpeg, FFprobe, FFplay, and curl are still *system executables*. Those are not Python packages. Do not try to `pip install ffmpeg`. We have all been that person.

Copy the example and get on with your life:

```bash
cp example-config.py config.py
```

If you're updating from an older checkout, delete the old `config.py` first and copy again. The file grows. Old copies miss new knobs, you get mysterious defaults, and then you blame the Clydes.

The UIs will rewrite a couple of lines for you (network name, mostly). Everything else is yours.

---

## The four places settings actually live

CommercialBreaker does not have one blessed config format. It has four, because of course it does.

**`config.py`** is the Python module every other module imports. Paths, detection knobs, show-name maps, ComBreakDirect bind addresses, the database filename, the Toonami version tables. If it's a default that should survive a restart, it probably lives here.

**Environment variables** override a handful of those defaults, and they are how Docker tells Absolution where the folders are. The in-container names are *not* the same as the compose bind-mount names. That has bitten people. Details below.

**CLI flags** on `main.py` pick the interface and a couple of runtime modes (`--cutless`, `--docker`). `run_server.py` has its own flags for hosting ComBreakDirect by itself.

**SQLite `app_data`** is the live session: Plex token, chosen libraries, folder paths you picked in TOM, which platform you clicked. Folder browse in TOM writes here. Docker's `AutoDockerFolders.py` writes here too. If you change `config.py` and the UI still points at last week's anime folder, this is why.

When these disagree, the rule of thumb is: flags and env win for the current process, `app_data` wins for "what did the user pick in the wizard," `config.py` wins for "what is this install."

---

## Identity: `network`

```python
network = "Toonami"
```

This one line does more than it has any right to.

- The SQLite file is named `{network}.db`. Change the network, you get a different database. That is the point.
- Bump filenames are expected to start with this word. `Toonami 2 0 Gundam back 4 red` is a Toonami bump. If you switch to Cartoon Network and leave the files named Toonami, the Clydes will revolt.
- ToonamiChecker uses it (via Wikipedia) to decide which shows "count" unless you pick Networkless.

You usually should not edit this by hand. Use Advanced settings:

- TOM, Page 1, Advanced
- Absolution, Page 1, bottom-right Advanced
- Clydes: `python3 main.py --clydes -- "Cartoon Network"`

The UI validates the name against Wikipedia (`List of programs broadcast by/on <Network>`), rewrites the `network = "..."` line in `config.py`, and re-execs the process so every import picks up the new universe. **Networkless** is the escape hatch: it skips Wikipedia and uses everything in the library. Bumps must then be named with a `Networkless` prefix or they will not match. See the FAQ.

`reset_network` in the Advanced dialog puts you back to Toonami.

---

## Paths and tools

```python
current_dir = __file__.rstrip('config.py')
tools_dir = current_dir + "Tools/"
icon_path = current_dir + "icon.ico"
ffmpeg_path = tools_dir + "ffmpeg.exe"
ffprobe_path = tools_dir + "ffprobe.exe"
ffplay_path = tools_dir + "ffplay.exe"
fpcalc_path = tools_dir + "fpcalc.exe"
mkvmerge_path = tools_dir + "mkvmerge.exe"
```

Yes, the defaults end in `.exe`. Yes, that looks Windows-brained. The code will also find FFmpeg on PATH, which is how Linux, macOS, and the Docker image actually work. The explicit paths exist because of one (1) apostrophe in a Windows username that used to break PATH, and because portable installs are still a thing. If your tools live somewhere weird, point these at them. If they're on PATH, you can leave the defaults alone.

`fpcalc` and `mkvmerge` ship in `Tools/` for the Windows crowd. You do not need them for the happy path. FFmpeg/FFprobe you *do* need. Curl you also need; `CurlHttpClient` in `API/utils/NetworkUtils.py` shells out to it. There is no Python `requests`. There is no `plexapi`. There is us, urllib, and a curl subprocess.

`icon_path` is the TOM window icon, assuming we remembered to use it. Check the README to-do list for the current state of that particular shame.

---

## Database

```python
DATABASE_DIR = os.environ.get("DB_DIR") or os.path.dirname(__file__)
DATABASE_PATH = os.environ.get("DB_PATH") or os.path.join(DATABASE_DIR, f'{network}.db')
```

Default on a native install: `Toonami.db` sitting next to `config.py`. Change `network` and the next launch opens `Cartoon Network.db` instead. Packaged Compose sets `DB_DIR=/data` and `DB_PATH=/data/Toonami.db` (set both explicitly for standalone Docker; otherwise check `/app/{network}.db`). Compose bind-mounts the host folder from `DB_FOLDER_PATH` (default `./data/database`) onto `/data`.

`DB_FOLDER_PATH` is a *compose interpolation*, not something the Python reads. The Python reads `DB_DIR` / `DB_PATH`. If you mix those up you will watch your database vanish every `docker compose down` and think Cutless Mode ate it.

---

## Cutless

```python
cutless_mode = True
```

That default is a wish. The live switch is `FlagManager`:

- `python3 main.py --tom --cutless` (or `--webui`, `--clydes`) sets `FlagManager.cutless_in_args`.
- `CUTLESS=true` in the environment also sets it. The Docker image does this.
- Picking **Tunarr** forces it off. Tunarr does not speak start/stop timestamps.
- Picking **ComBreakDirect** forces it on. ComBreakDirect *is* virtual cuts. There is no traditional-cut ComBreakDirect. Do not ask.
- Picking **DizqueTV** runs a compatibility probe: GET `{dizquetv}/templates/program-config.html` and look for `movieAdvancedOpen`. That's the DizqueTV 1.7+ advanced-options accordion. If it's there, cutless stays on. If it isn't, cutless turns off and you get a status line about it.

Destructive Mode and Cutless Mode are mutually exclusive in the UI. Checking one unchecks the other, because deleting the original files *and* not cutting them is a bit too much even for us.

See [Cutless Mode](Cutless.md).

---

## ComBreakDirect

```python
CBDIRECT_HOST = os.environ.get("CBDIRECT_HOST", "0.0.0.0")
CBDIRECT_PORT = int(os.environ.get("CBDIRECT_PORT", "8083"))
CBDIRECT_BASE_URL = os.environ.get("CBDIRECT_BASE_URL", f"http://127.0.0.1:{CBDIRECT_PORT}")
CBDIRECT_DATA_ROOT = os.environ.get("CBDIRECT_DATA_ROOT") or os.path.join(os.path.dirname(__file__), "combreak_direct_data")
CBDIRECT_STORAGE_PATH = os.environ.get("CBDIRECT_STORAGE_PATH") or os.path.join(CBDIRECT_DATA_ROOT, "channels.json")
INFINITE_EXTEND_LEAD_MS = int(os.environ.get("INFINITE_EXTEND_LEAD_MS", str(3 * 60 * 60 * 1000)))
```

| Knob | Default | What it actually does |
|------|---------|------------------------|
| `CBDIRECT_HOST` | `0.0.0.0` | Bind address for the streaming server |
| `CBDIRECT_PORT` | `8083` | TCP port. Absolution stays on `8081`. Do not collapse these in your head. |
| `CBDIRECT_BASE_URL` | `http://127.0.0.1:8083` | How *other* code on this machine talks to ComBreakDirect (Absolution's hotel guide, status probes). If Plex is on another box, this is not the URL you give Plex — that's whatever host the tuner is reachable on. |
| `CBDIRECT_DATA_ROOT` | `./combreak_direct_data` native, `/app/working/combreak_direct` in Docker | Channels, commercials cache, the junk drawer |
| `CBDIRECT_STORAGE_PATH` | `{DATA_ROOT}/channels.json` | The infinite lineup lives here. Lose this file, lose the marathon. |
| `INFINITE_EXTEND_LEAD_MS` | `10800000` (3 hours) | How long before the last program's stop time the `LineupExtender` watchdog fires ShowScheduler again |

The image sets `CBDIRECT_DOCKER=1` so `ComBreakDirect/utilities/configuration.py` selects the same store for `run_server.py` and the `--docker` fallback. Packaged Compose passes through `CBDIRECT_STORAGE_PATH` (a container file path) and `CBDIRECT_DATA_ROOT` (a container directory). The file override takes priority. Mount the containing directory. Without overrides, a lone `/app/combreak_direct_data/channels.json` is reused in place; if both stores exist, choose one explicitly. [Back up and verify before any container replacement](Docker-Setup.md#before-replacing-a-container).

`COMMERCIAL_FOLDER` is not in `example-config.py`. You can add it. Env `COMMERCIAL_FOLDER` and Docker's `/app/commercials` mount are the supported paths. That's where pre-rendered `_pre_rendered_breaks/*.ts` go.

Standalone launch from the repo root:

```bash
python3 run_server.py
python3 run_server.py --host 0.0.0.0 --port 8083
```

`--webui-port` and `--no-webui` are still on the parser. The WebUI is routes on the same WebRuntime as the tuner now, so those flags are leftover from when it was a second process. They do not start a second server.

Full architecture: [ComBreakDirect](ComBreakDirect.md).

---

## Audio language

```python
DEFAULT_LANGUAGE = 'english'
LANGUAGE_VARIATIONS = { 'english': [...], 'japanese': [...], ... }
ENGLISH_VARIATIONS = ['eng', 'english', 'english dub', ...]
```

ComBreakDirect's `AudioTrackSelector` walks FFprobe's audio tags and picks the track that looks most like `DEFAULT_LANGUAGE`. Toonami was a dub block. If you want the Japanese track, change it to `'japanese'`. `LANGUAGE_VARIATIONS` is the alias table so `jpn`, `ja`, and `日本語` all count. `ENGLISH_VARIATIONS` is the older flat list; leave it unless you're debugging something ancient.

---

## Detection knobs (CommercialBreaker)

These tune how aggressively we hunt for commercial-break-shaped holes in files that do not actually contain commercials. You probably do not need to touch them. If SilentBlackFrameDetection is lying to you, this is the drawer to rummage in.

| Name | Default | Meaning |
|------|---------|---------|
| `START_BUFFER` | `60` | Ignore candidate breaks in the first N seconds. Opening credits are not ads. |
| `END_BUFFER` | `30` | Ignore candidates in the last N seconds. Ending credits are also not ads. |
| `sleep_time` | `1` | Politeness delay in a few loops so we don't melt a potato. |
| `Levenshtein_threshold` | `0.8` | How close two show names have to be before we call them the same show. |
| `FRAME_RATE` | `24` | Assumed fps when we have to invent frame math. Anime. |
| `DOWNSCALE_HEIGHT` | `80` | Height of the tiny proxy we actually scan for black frames. Full-resolution black-frame detection is how you get "weeks." |
| `BLACK_FRAME_THRESHOLD` | `5` | How black is black. |
| `TIMESTAMP_THRESHOLD` | `120` | Clustering / spacing of accepted timestamps, in seconds. |
| `BATCH_SIZE` | `5` | How many files we chew in a batch. |
| `SILENCE_DURATION` | `0.3` | Minimum silence, seconds, before we bother looking at the picture. |
| `DECIBEL_THRESHOLD` | `-60` | What "silence" means to FFmpeg's silencedetect. |
| `SILENCE_GAP_MERGE_THRESHOLD` | `0.5` | Merge silence islands closer than this. |

Fast Mode / Low Power Mode / Destructive Mode are *not* in `config.py`. They are checkboxes (and `AUTO_RUN_DEFAULT_CONFIG` defaults) that live in the session. See [User Guides](User-Guides.md).

---

## Auto-run defaults

```python
AUTO_RUN_DEFAULT_CONFIG = {
    "anime_library_name": "Anime",
    "bumps_library_name": "Bumps",
    "low_power_mode": True,
    "fast_mode": False,
    "destructive_mode": False,
    "cutless_mode": True,
    "toonami_version": "Mixed",
    "channel_number": "69",
    "flex_duration": "3:00",
    "platform_type": "dizquetv"
}
```

These are the "just hit Continue" answers, not a second config file. `channel_number` being 69 is not a bug. `flex_duration` is `M:SS`. `platform_type` is `dizquetv`, `tunarr`, or `combreakdirect`.

---

## Toonami version tables

`TOONAMI_CONFIG` is the first-channel map. `TOONAMI_CONFIG_CONT` is the continuation map (Page 7 / infinite extension). Keys are what the dropdown shows: `OG`, `2`, `3`, `Mixed`, plus `Uncut OG`, `Uncut 2`, `Uncut 3`, `Uncut Mixed`.

The numbers in the table names will hurt your brain. Version 9 is OG because naming the original table `1` made SQLite and our regex sad. Version 8 is Mixed. Version 7 is the "custom bumps / future us" bucket. This is documented in the FAQ under "we are the ghosts of Toonami past." Do not "fix" the numbers.

Each entry names:

- `table` — lineup table we read
- `merger_bump_list` — which bump list Merger consumes
- `merger_out` — where the merged lineup lands (`*_cont` on the continuation map)
- `encoder_in` — `commercial_injector_final` for cut, `uncut_encoded_data` for uncut
- `uncut` — boolean

Infinite ComBreakDirect extensions write yet more tables named like `{merger_out}_inf_ch{channel}_ext{seq}` and a `_cutless` companion. You do not configure those. You stare at them in `sqlite3` when something's weird.

---

## Show name mapping

```python
show_name_mapping = { 'dbz': 'dragon ball z', 'fma': 'fullmetal alchemist', ... }
show_name_mapping_2 = { 'sword art online online': 'sword art online', ... }
show_name_mapping_3 = { }
```

Bump files and episode files do not agree on what a show is called. These dictionaries are applied in order by `ShowNameMapper`. Add your local heresy to `show_name_mapping`. `_2` exists to undo damage `_1` caused (`the the big o`). `_3` is empty on purpose; it is a trap for future us.

`VIDEO_QUALITY_TERMS` is the strip-list for junk at the end of titles (`1080p`, `Remux`, `REPACK`, ...). ComBreakDirect uses it so the XMLTV guide does not say `Naruto - Eat or Be Eaten Bluray-1080p Remux`.

`video_file_types` is the extension allow-list. If you invent a container, add it here or we will skip the file and you will think the namer is broken.

---

## Bump vocabulary

`keywords` (`Back`, `To Ads`, `Generic`, `Intro`, `Later`, `Now`, `Next`, `From`, `Next From`) and `colors` (`Blue`, `Red`, `Green`, `Orange`, both cases) are the tokens LineupPrep looks for in bump filenames. If you name a bump with a color we don't know, that color is not a color, it is a problem.

`generic_bumps` (`clydes`, `robot`, `robots`, ...) are the fallback bump identities when a show-specific "to ads" / "back" is missing. CommercialInjector walks show-specific → generic → Clydes/Robot and then shrugs.

`part_a`, `part_b`, `part_c` are the Eva-style random title fragments used when we need to name bonus / special-bump flavor. Bursting Hidden Aqua Field. You know, normal television.

---

## Lookups (ToonamiChecker)

```python
URLS = [
    'https://www.imdb.com/list/ls573256740/?sort=alpha,asc&st_dt=&mode=detail&page=1',
    'https://www.imdb.com/list/ls573256740/?sort=alpha,asc&st_dt=&mode=detail&page=2'
]
HEADERS = { 'User-Agent': 'Mozilla/5.0 ...' }
```

ToonamiChecker scrapes these to build the "was this actually on Toonami" list. We keep changing the source because APIs keep changing. Network validation itself is Wikipedia, not IMDB — see `NetworkManager`. If IMDB starts serving you a captcha wall, this is the list to update. `HEADERS` is a browser User-Agent because pretending to be Chrome is still the polite way to fetch a list page.

You need an internet connection for that step. Networkless mode is how you skip it.

---

## Plex timeouts

```python
PLEX_RETRY_ATTEMPTS = 3
PLEX_RETRY_DELAY = 2
PLEX_SERVER_CONNECTION_TIMEOUT = 30
PLEX_LIBRARY_FETCH_TIMEOUT = 120
```

The project-owned Plex client (`API/utils/PlexClient.py`, `PlexServer.py`, `PlexConnectionHelper.py`) uses these. Big libraries need the 120 second fetch. If your Plex is on the other side of a sad VPN, raise it. There is still no `plexapi` package.

---

## Absolution extras (all optional)

These are commented out in `example-config.py` on purpose. Uncomment if you want the hotel-channel guide to stop lying.

```python
# ABSOLUTION_WEATHER_LATLON = "33.7490,-84.3880"
# ABSOLUTION_HOTEL_DINING = [
#     ("CLYDE'S DINER", "DECK 4", "OPEN 24 HRS", "EXT 4949"),
# ]
# ABSOLUTION_GUIDE_REFRESH = 90
```

`ABSOLUTION_WEATHER_LATLON` can also be an env var. NWS (US, keyless) is primary; Open-Meteo is the fallback. No location, no network, or any failure → the era-accurate "look out the window" card. We do not geolocate you. A hotel TV that shows a stack trace is worse than one that tells you to look outside.

These knobs only matter if you are in Absolution, on `/watch/<channel>/guide`, with the Prevue / Hotel Lobby skin selected. The in-browser TV itself is documented in [Watch.md](Watch.md). TOM does not have a Watch page. Port 8083 is the tuner, not the TV.

---

## Docker environment: the names that are real

Absolution does not ask you to browse folders. Docker is supposed to already know. `AutoDockerFolders.py` reads these **in-container** names and writes them into `app_data`:

| Env var the Python reads | Default inside the container | What you should mount |
|--------------------------|------------------------------|------------------------|
| `ANIME_FOLDER` | `/app/anime` | Your anime library |
| `BUMP_FOLDER` | `/app/bump` | Bumps. Singular. Not `BUMPS_FOLDER`. |
| `SPECIAL_BUMP_FOLDER` | `/app/special_bump` | Music videos, game reviews, jump scares |
| `WORKING_FOLDER` | `/app/working` | Channel state + cutless metadata + scratch |
| `COMMERCIAL_FOLDER` | `/app/commercials` | Pre-rendered breaks |

`docker-compose.yml` bind-mounts from a *different* set of names on the host side:

| Compose variable (host path) | Container target |
|------------------------------|------------------|
| `ANIME_FOLDER_PATH` | `/app/anime` |
| `BUMP_FOLDER_PATH` | `/app/bump` |
| `SPECIAL_BUMP_FOLDER_PATH` | `/app/special_bump` |
| `WORKING_FOLDER_PATH` | `/app/working` |
| `COMMERCIAL_FOLDER_PATH` | `/app/commercials` |
| `DB_FOLDER_PATH` | `/data` |

The GitHub `.env` next to `docker-compose.yml` contains five placeholder paths. Replace them with your host directories. Add `DB_FOLDER_PATH` to choose a database directory. Remove an entry to use its Compose default under `./data/` (`./data/database` for the DB).

Also set by the image:

- `CUTLESS=true`
- `ENVIRONMENT=production`
- `DISABLE_TTK_THEMES=1` (there is no Tk in the container's job)
- `PYTHONUNBUFFERED=1`
- `CBDIRECT_HOST` / `CBDIRECT_PORT` if you override them

Ports: **8081** is Absolution. **8083** is ComBreakDirect. Publish both.

Older docs and some README examples said `BUMPS_FOLDER` / `SPECIAL_BUMPS_FOLDER`. Those names are not what `AutoDockerFolders.py` reads. If you set only the plural names, Absolution will cheerfully default to empty `/app/bump` and you will get a lineup of nothing. Use the table above.

See [Docker Setup](Docker-Setup.md).

---

## CLI flags (`main.py`)

```bash
python3 main.py --tom          # GUI. Default if you pass nothing.
python3 main.py --webui        # Absolution on :8081
python3 main.py --clydes       # Question-based CLI
python3 main.py --combreak     # Standalone Commercial Breaker GUI
python3 main.py --combreakcli  # Standalone Commercial Breaker CLI
python3 main.py --cutless      # Allow Cutless Mode (still subject to platform check)
python3 main.py --docker       # You are in the container. Do not set this on a laptop.
python3 main.py --clydes -- "Cartoon Network"
```

`--tom`, `--webui`, `--clydes`, `--combreak`, and `--combreakcli` are mutually exclusive. No interface flag means TOM. Extra args after `--` are forwarded to Clydes as the network name.

---

## Leftovers you can ignore

These are still in `config.py` because deleting them felt like touching a live wire:

```python
username="username"
password="password"
remote_host="192.168.255.255"
plex_internal_path="/mnt/user/Media/Plex/"
dizquetv_container_name = "dizquetv-1"
dizquetv_channel_number = "1"
```

They are from the era where we SSH'd into the Unraid box and poked the DizqueTV container by name. The current DizqueTV / Tunarr / ComBreakDirect path does not use them. You can leave the dummy values. You can delete them if you like living dangerously. Do not put a real password in here and then paste `config.py` into Discord.

---

## What is *not* configuration

- There are no third-party Python production packages. `requirements.txt`, `requirements/runtime.txt`, `requirements/pre_deps.txt`, and `requirements/tests.txt` are empty of package pins on purpose. Tests are `unittest`.
- Plex URL and token are not in `config.py`. You log in through the UI (or paste them on the manual-entry page) and they land in `app_data`.
- Folder paths on a native TOM install are picked with the Browse buttons, not typed into `config.py`.
- DizqueTV / Tunarr URLs are Page 1, not `config.py`.

---

## Related

- [Installation Guide](Installation-Guide.md)
- [Docker Setup](Docker-Setup.md)
- [Cutless Mode](Cutless.md)
- [ComBreakDirect](ComBreakDirect.md)
- [Platform Integration](Platform-Integration.md)
- [User Guides](User-Guides.md)

Until next time, Space Cowboy.
