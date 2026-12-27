# Watch — the in-browser TV

Absolution is not just the wizard. Absolution is a television.

`python3 main.py --webui` → `http://localhost:8081/watch`. Native `<video>`. No JavaScript player. No Video.js. No HLS.js. ffmpeg, which we already owned, copy-remuxes ComBreakDirect's live MPEG-TS into something a browser will eat, and then a cable-box skin sits on top of the still-playing picture like it is 1994 and the remote is across the room.

TOM does not have this. Clydes does not have this. ComBreakDirect's own landing page on port **8083** is copy-paste tuner / M3U / XMLTV URLs for Plex and Jellyfin. That is the *tower*. Port **8081** `/watch` is the *set*. Two websites. Do not confuse them. If you came here from the ComBreakDirect docs looking for a player on `:8083/`, you are in the wrong building.

This page is the whole crime. The short version lives in the [User Guides](User-Guides.md#watch-the-tv). Config knobs are in the [Configuration Reference](Configuration-Reference.md). How the tower itself works is [ComBreakDirect](ComBreakDirect.md).

---

## What you actually get

A navbar link that says **Watch**. A sibling that says **Theme**.

**Watch** (`/watch`) lists configured ComBreakDirect channels in numeric order, including idle channels. Watch reads `GuideNumber` from `CBDIRECT_BASE_URL/lineup.json` on each discovery or playback check, so the next request sees a newly created or wiped lineup. Each row has a numbered channel button and a Guide button, plus a Guide Provider picker so you can put on a different cable box without restarting anything.

**Watch a channel** (`/watch/<number>`) is a full-bleed `<video>` with a tiny chrome bar: channel number, Guide, Channels. Immersive. No wizard shell. No status dock. It is supposed to feel like a set, not a web app.

**Guide** (`/watch/<number>/guide`) is the program guide *with the live picture still playing*. The video lives in the parent document. The skin lives in a transparent full-viewport iframe that meta-refreshes so the clock, the weather, and the scrolling grid can move without bouncing the stream. That split is load-bearing. If you "simplify" it into one document, every weather refresh kills playback. Do not.

If ComBreakDirect is down, `/watch` says **Broadcast Tower Offline** and points you at Page 1 / Page 6. If the tower is up but you have not created a channel yet, it says **No Channels** and points you at Page 6. A hotel TV that shows a stack trace is worse than one that tells you to look out the window.

---

## How to turn it on

1. `python3 main.py --webui` (Docker already does this).
2. Page 1: pick **ComBreakDirect**. Start the server if the chip is not already green. Keep this Python process alive — the tower *is* this process.
3. Page 6: create a channel. Cutless is forced on. Infinite is the default.
4. Navbar: **Watch**. Or just go to `http://localhost:8081/watch`.
5. Pick a channel. Optionally pick a Guide Provider first.
6. Sit down.

Docker: publish **8081** (this) *and* **8083** (the tuner). TOM’s “Open Web UI” opens the ComBreakDirect tuner page (default `:8083`). To watch in your browser, run Absolution (`python3 main.py --webui`, or use Docker) and open `http://localhost:8081/watch` on the server.

Safari, Chrome, Firefox, and "I opened it on my phone" are all supposed to work. Safari is the reason HLS exists. See Playback.

---

## Playback (there is no player library)

`GUI/absolution/routes/watch.py` and `GUI/absolution/hls.py`.

The `<video>` tag offers two sources, in this order:

```html
<source src="/hls/<ch>/live.m3u8" type="application/vnd.apple.mpegurl">
<source src="/video/<ch>.mp4"     type="video/mp4">
```

Safari demands HLS for live video and will throw its "Video can't be played" overlay at a chunked fragmented-MP4 stream. Chrome and Firefox play progressive fMP4 just fine and skip the HLS source. Each browser takes the one it can stand. We do not detect browsers. We offer both.

**`/video/<n>.mp4`** — one ffmpeg process *per viewer*. It pulls `http://127.0.0.1:8083/video/channel/<n>` (or whatever `CBDIRECT_BASE_URL` is) and copy-remuxes MPEG-TS into fragmented MP4, streamed chunked. Close the tab, the process dies. `_FFmpegStream.close()` always kills it. If ffmpeg wedges past SIGKILL, the viewer is released anyway and ErrorManager gets a note to go hunt the stray.

**`/hls/<n>/live.m3u8`** — one ffmpeg process *per channel*, not per viewer. Rolling 2-second MPEG-TS segments in a temp dir, playlist of 6, `delete_segments`. First playlist request starts the lane. A reaper retires any lane nobody has asked about for a minute. Shared across Safari tabs on the same channel, because HLS files are files.

Nothing re-encodes. `-c copy` both paths. Same stream-copy discipline as the BroadcastTower. ffmpeg path comes from `ExecutableUtils.get_executable_path`, the same resolver ComBreakDirect uses, so we do not have two opinions about where ffmpeg lives.

Localhost pulls bypass `HTTP_PROXY` / `HTTPS_PROXY` / `ALL_PROXY`. urllib's `no_proxy` cannot parse CIDR, and an injected proxy that black-holes 127.0.0.1 would look like "the TV is broken" for a week. We learned this the ugly way. `guide.py` does the same trick.

VLC fallback if the remux dies: the raw ComBreakDirect URL. ErrorManager says so.

---

## The guide split (do not collapse this)

`/watch/<channel>/guide` is two documents on purpose.

**Parent** holds `<video class="gv-video">` plus `<iframe class="gv-panel" src=".../guide/panel">`. The video **never** reloads. The parent survives a transient EPG outage. The panel is allowed to 404-retry on a 5 second refresh without touching playback.

**Panel** (`/watch/<channel>/guide/panel`) is the skin's document. Video-free. Transparent hole. `meta-refresh` at the skin's interval (or `ABSOLUTION_GUIDE_REFRESH` if you overrode it). This is the thing that updates the clock and the weather and the rolling grid.

Geometry contract, from `GUI/absolution/guide_skins/__init__.py`, load-bearing:

```
body.gv-parent .gv-video { position: fixed; ...coords... }   /* the picture */
.gv-slot                   { position: fixed; ...same coords... }  /* the hole */
```

The skin's CSS positions **both** sides. The skin's `render()` emits a `.gv-slot` (transparent, optionally a bezel) instead of any `<video>` tag. Some skins set `video_mode: 'overlay'` so the video paints above the iframe (opaque chrome — Prevue navy, DirecTV glass). Some leave the video behind a rising or sliding panel (i-Guide, FiOS).

Periodic animations are phased to wall-clock with negative `animation-delay` (`_retro_fx.carousel_delays`, `stepped_scroll_style`) so a 60 second panel refresh lands *mid-roll* instead of snapping the grid back to the top. If your new skin's scroll restarts on every refresh, you forgot this.

EPG data is ComBreakDirect's `/api/xmltv.xml`, parsed with stdlib `xml.etree`, TTL-cached in `guide.py`. The platform page uses cached `/status` for server health, not channel discovery. When the guide is empty the panel shows `.gv-offline` and tries again in 5 seconds. The parent does not care.

---

## Era themes (the wizard's clothes)

Themes paint Absolution itself — wizard pages, Watch home, the lot. They do **not** paint the guide overlay. That is skins.

A theme is one `.py` file in `GUI/absolution/themes/` exporting a `THEME` dict. Drop a file in, restart, it appears in `/theme`. No core edits. Exactly one theme should set `'default': True`.

| Slug | Name | Era | The bit you will remember |
|------|------|-----|---------------------------|
| `tom1_industrial` | TOM 1 — Industrial | 1999 | Rust, rivets, amber warning lights, Breaker Bars. The first Absolution bridge. |
| `tom2_absolution` | TOM 2 — Absolution | 2000-2003 | **Default.** Deep navy, cyan hologram, angular cut-corner panels, the slow diagonal grid. This *is* the ship the UI is named after. |
| `tom3_2003` | TOM 3 — Refit | 2003-2004 | Blue-silver plating, green telemetry, the Intruder-era cleanup. The show got slicker and so did the ship. |
| `tom5_adultswim` | TOM 5 — Revival | 2013+ | Near-black, hard neon, no scanlines, no nostalgia filter. Adult Swim night shift. |
| `toonami_web_2001` | toonami.com (2001) | 2001-2002 | Wayback Machine receipts. Pure `#000000` void, link blue `#3366FF`, beveled GIF-button chrome, a fake banner-ad crawl, a monitor-wall nav, and a **real** hit counter in `app_data` that says YOU ARE VISITOR 000047 SINCE 2001. |

`/theme` is the picker. `/theme.css?t=<slug>` is compiled from the active theme's token dict on first request and cached per slug for the life of the process. `css.py` owns the token contract. `font_faces` pull from `GUI/absolution/fonts/` and emit `@font-face` rules. `extra_css` is for keyframes and flourishes you do not want in the token table.

`toonami_web_2001` sets `wants_hit_counter: True`. The shell then renders an odometer from `app_data.hit_counter` and increments it on every page. It is a real count. It is also a joke. Both can be true.

---

## Guide skins (the TV's clothes)

Skins paint `/watch/<channel>/guide` only. One `.py` file in `GUI/absolution/guide_skins/` exporting a `SKIN` dict. Drop a file in, restart, it appears in the Watch home **Guide Provider** picker. `_retro_fx.py` is underscored so it is never discovered as a skin; it is bevels, hard shadows, dither, glass sheen, stepped-scroll and carousel math. Use it.

Picker POSTs `/api/guide-skin`. It sticks on the context.

| Slug | Name | What it is |
|------|------|------------|
| `prevue_hotel` | Prevue / Hotel Lobby | 1994 cable grid. Top half is picture plus a rotating info panel (welcome ident, LOCAL WEATHER, dining & room service, now/next). Bottom half is the post-1993 embossed navy grid that rolls one screenful, holds about four seconds, rolls again. Amiga character-generator type: chunky, all-caps, hard shadows, zero blur. **You do not drive this guide.** You wait for your channel to scroll past. Weather is WeatherStar 4000-styled and fed by real NWS (Open-Meteo fallback) if you set `ABSOLUTION_WEATHER_LATLON`. Dining rows are `ABSOLUTION_HOTEL_DINING` or Clyde's Diner on Deck 4. Refresh 60s, window 1.5 hours, `video_mode: overlay`. |
| `tivo` | TiVo | Series 1/2 TiVo Central. Green field, sweeping curve, yellow selection bar, live picture tucked top-right. The mascot is an original black anthropomorphic TV whose face says **TOOM** (in-universe, per 先輩). Antennae wiggle out of phase. A conveyor of tiny TOOMs rolls across the bottom. Bloops live in your heart; we do not ship JavaScript audio. |
| `directv` | DirecTV | Advanced Program Guide, aqua-glass era. White sheen over saturated receiver blue, embossed silver cell bevels, yellow selection **box** (outline, never a fill — the navy has to read through), italic channel numbers, picture in a preview quadrant. Fades in like the receiver switching modes. `video_mode: overlay`. |
| `fios_verizon` | FiOS (Verizon) | Late-2000s black glass, red accents. Guide slides in as a left sidebar. Picture stays live on the right. The sleek one. |
| `iguide_comcast` | i-Guide (Comcast) | Mid-2000s. Picture keeps playing full screen while the purple-blue grid slides up over the bottom third. Yellow selection accents. Pressing Guide never stopped the show. |

Default skin is whichever file sets `'default': True`. If none do, the picker still works, you just have to pick.

---

## Purity rules (the 100% Python bit)

From `GUI/absolution/__init__.py`, sanctioned 2026-07-11, "wasm is the goat":

Every byte of HTML, CSS, SVG, **and WebAssembly** this package serves is generated from Python source. There are no `.html` / `.css` / `.js` / `.svg` / `.wasm` files in the repo. Fonts are the only binaries, and binaries do not count on the GitHub language bar, so it still reads 100% Python.

Live updates are Netscape-era server push: forever-frame streaming iframes (`routes/streams.py`). Behavior is forms plus server-side state. Animation is CSS. `html.py` is not allowed to emit a `<script>` tag.

The two sanctioned script snippets both come from `wasm.py`:

1. The wasm boop loader, because wasm cannot instantiate itself. `/boops.wasm` is assembled from Python on first request. No `.wasm` file exists.
2. A one-line bfcache guard that exorcises Safari's zombie video layers (`GHOST_BUSTER`).

If you are about to add a third snippet, stop. If you are about to add a `.js` file, stop harder.

---

## Fonts

`GUI/absolution/fonts/FONTS.md` describes the original CC0 Breaker font family
and its editable Python sources. Both web interfaces serve the checked-in fonts
at `/fonts/<file>` without a font service or third-party runtime package.

Breaker Bars supplies striped TOM 1 headings; Breaker Display supplies angular
TOM 2 and TOM 3 headings; Breaker Wide supplies TOM 5 revival headings. Breaker
Text supplies body text and guide typography in Regular, Medium, SemiBold, and
Bold weights. The 2001 web theme uses installed system fonts for its own text.

The complete public-domain dedication is `fonts/CC0-1.0.txt`. Font builds use the
development-only toolchain in `fonts/source/`; application users receive the
ready-to-serve TTF files.

---

## Config knobs that actually touch the TV

All optional. Commented out in `example-config.py` on purpose. Uncomment if you want the hotel-channel guide to stop lying.

```python
# Real local weather for the Prevue skin (NWS, keyless; Open-Meteo fallback).
# "lat,lon" — leave unset for the era-accurate fallback card.
ABSOLUTION_WEATHER_LATLON = "33.7490,-84.3880"

# Hotel guide dining panel rows: (name, location, hours, extension) tuples.
ABSOLUTION_HOTEL_DINING = [
    ("CLYDE'S DINER", "DECK 4", "OPEN 24 HRS", "EXT 4949"),
]

# Override any guide skin's panel self-refresh interval (seconds).
ABSOLUTION_GUIDE_REFRESH = 90
```

`ABSOLUTION_WEATHER_LATLON` can also be an env var. We do not geolocate you. No location, no network, or any failure at all → `weather.py` returns `None` and the panel says **WEATHER DATA TEMPORARILY UNAVAILABLE**. NWS is US-only (`api.weather.gov`). Open-Meteo is the worldwide fallback. Cache TTL is 10 minutes for observations, 6 hours for the NWS points lookup.

`CBDIRECT_BASE_URL` is how Absolution finds the tower (default `http://127.0.0.1:8083`). If you bound ComBreakDirect somewhere else, set this or the TV stares at a dark socket.

Full list: [Configuration Reference](Configuration-Reference.md).

---

## Adding a theme

`GUI/absolution/themes/__init__.py` is the contract. Copy `tom2_absolution.py`. Change the slug. Fill `tokens` (see `css.py` for the full set — background, surfaces, accents, fonts, radii, the lot). Optionally `font_faces`, optionally `extra_css`. Set `'default': True` on exactly one theme in the folder. Restart Absolution. It shows up in `/theme`.

Do not edit `css.py` to add a theme. Do not edit `html.py` to add a theme. Drop the file in.

---

## Adding a skin

`GUI/absolution/guide_skins/__init__.py` is the contract. Copy a simple one (`fios_verizon.py`) if you want a sidebar, `prevue_hotel.py` if you want overlay + weather, `tivo.py` if you want to suffer beautifully.

Required:

```python
SKIN = {
    'slug': 'my_skin',
    'name': 'Display Name',
    'default': False,
    'render': callable(ctx, channel, guide) -> str,  # panel body HTML
    'css': ' ... ',   # chrome, including .gv-slot AND body.gv-parent .gv-video
}
```

Optional: `refresh` (seconds), `window_hours` (EPG width, default 3.0), `video_mode: 'overlay'`.

`render()` must emit a `.gv-slot`. It must not emit a `<video>`. The parent owns the video. Helpers: `guide.grid`, `guide.timebar`, `_retro_fx`. Phase anything periodic to wall-clock.

Restart. It shows up in the Watch home picker. No core edits.

---

## Failure modes, because everything breaks

**Tower down.** `/watch` shows Broadcast Tower Offline. Start ComBreakDirect from Page 1. Keep the Python process running.

**No channels.** Tower is up, lineup is empty. Go to Page 6.

**Video element, black picture.** ComBreakDirect process died after the page loaded, or ffmpeg cannot find the source. Check `:8083/status`. Check that `CBDIRECT_BASE_URL` is actually this machine. Safari: confirm `/hls/<n>/live.m3u8` 200s. Chrome: confirm `/video/<n>.mp4` streams.

**Safari overlay, "Video can't be played."** HLS lane did not start. First playlist request should spawn ffmpeg. Look at ErrorManager. Confirm ffmpeg is the same binary ComBreakDirect uses.

**Guide chrome, no picture.** Skin CSS `.gv-slot` and `body.gv-parent .gv-video` coordinates drifted apart. They have to be identical. Overlay skins need `video_mode: 'overlay'` or the video paints *under* opaque chrome.

**Guide snap-resets every minute.** You forgot negative `animation-delay`. Wall-clock phase, or the 60s meta-refresh restarts the show.

**Weather card says WEATHER DATA TEMPORARILY UNAVAILABLE.** Check `ABSOLUTION_WEATHER_LATLON` and your network connection. The guide does not guess your location if it cannot reach a weather service.

**Hit counter is 000000.** Theme is not `toonami_web_2001`, or `app_data` is a fresh database. It increments per page load on that theme only.

**You added a `.js` file.** Delete it. See Purity rules.

---

## Related

- [User Guides](User-Guides.md#watch-the-tv) — the short version
- [Platform Integration](Platform-Integration.md) — how the tower gets built
- [ComBreakDirect](ComBreakDirect.md) — Studio → FIFO → Broadcast FFmpeg → BroadcastTower
- [Configuration Reference](Configuration-Reference.md) — the knobs
- `GUI/absolution/fonts/FONTS.md` — CC0 font sources and builds

Until next time, Space Cowboy.
