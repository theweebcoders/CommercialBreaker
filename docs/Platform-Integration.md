# Platform Integration

CommercialBreaker builds a marathon and then hands the marathon to something that *plays* it. That something is one of three platforms, plus Plex as the library / timestamp / (sometimes) tuner host, plus Jellyfin if you went the ComBreakDirect route and felt greedy.

It can also play the files itself. Absolution's `/watch` page is a browser TV pointed at ComBreakDirect: native `<video>`, era themes, hotel-lobby / TiVo / DirecTV / FiOS / i-Guide skins, the whole crime. That is not TOM and it is not Clydes. It is the web UI remembering it lives on a ship named Absolution.

If you just want to click buttons, the [User Guides](User-Guides.md) already walk the wizard. This page is the "why is my tuner not in Plex, and also where did the TV go" page.

---

## Pick a platform on Page 1

There are three buttons. Click one. This choice rewires the rest of the wizard.

| | DizqueTV | Tunarr | ComBreakDirect |
|---|---|---|---|
| What it is | External channel server | External channel server | Ours. Ships in this repo. |
| URL on Page 1 | Required (`http://host:8000` or whatever you mapped) | Required | None. It is already here. |
| Plex login | Yes | Yes | Skipped. Folders next. |
| Cutless | DizqueTV 1.7+, probed live | No. Traditional cuts only. | Forced on. Always. |
| Flex / commercial holes | FlexInjector after channel create | Flex is baked into "Create Toonami Channel with Flex" | Server-side pre-rendered breaks |
| Who keeps it on the air | DizqueTV's process | Tunarr's process | **This process.** Close TOM, the tower dies. |
| Channel lifespan | You hit Continue / Page 7 | Same | Infinite. Page 7 is hidden. |
| Plex / Jellyfin | Plex library + DizqueTV as a player source | Plex library + Tunarr | HDHomeRun tuner + M3U + XMLTV. Plex *and* Jellyfin at once. |

"dizquetv boo, tunarr bro, or self-hosting chad" is the README's taxonomy and we are not taking it back.

Cutless vs traditional is documented properly in [Cutless Mode](Cutless.md). ComBreakDirect is documented properly in [ComBreakDirect](ComBreakDirect.md). Do not try to run ComBreakDirect in traditional-cut mode. The code will not let you, and if you force it you get to keep both pieces.

---

## Plex

Plex is three different jobs depending on the platform:

1. **Library of record** for DizqueTV / Tunarr. We OAuth in, pick a server, pick the Anime library (intros / uncut lookups) and a Toonami library (cut files + bumps, which will be a mess, that is fine, Plex libraries are cheap).
2. **Skip Intro timestamps.** Optional, Plex Pass, highly recommended as a backup when chapters and silence/black-frame detection both shrug. ComBreakDirect skips this page because it does not need Plex to stream.
3. **Tuner host** for ComBreakDirect. Plex DVR talks HDHomeRun. We pretend to be one.

There is no `plexapi` package. `API/utils/PlexClient.py` does the PIN OAuth. `PlexServer.py` is a tiny Media Server client. `PlexConnectionHelper.py` tries local URLs, then direct, then relay, because Plex publishes four URLs and two of them are lying. Timeouts live in `config.py` (`PLEX_RETRY_ATTEMPTS`, `PLEX_SERVER_CONNECTION_TIMEOUT`, `PLEX_LIBRARY_FETCH_TIMEOUT`).

Manual-entry page (Skip on the Plex login screen) is for people who already have a token and would like to type it.

After traditional cutting, `PlexAutoSplitter` and `RenameSplitPlex` exist because Plex will merge your carefully cut Parts back into one item and then name every part the same thing. We PUT Plex's undocumented `/library/metadata/{ratingKey}/split` endpoint with the same headers the web UI sends. This is disgusting and it is also the only reason traditional mode works. Cutless mode does not need it, because we never created Part files.

---

## DizqueTV

Point CommercialBreaker at the URL you use in a browser. We talk HTTP. There is no DizqueTV Python package.

Cutless support is detected, not assumed. `FlagManager` fetches `/templates/program-config.html` and looks for `movieAdvancedOpen`. That's the 1.7+ advanced program options accordion, which is how start/end timestamps get onto a program. Stock older DizqueTV will fail that check and Cutless will turn itself off. You will get a status line. Read it.

Channel create is `PlexToDizqueTV`: walk the lineup table, look up each item in Plex (Toonami library for cut files, Anime library for uncut / cutless originals, then the other library if the first miss), POST a channel. Cutless mode adds start/end timestamps on each program so DizqueTV starts and stops inside the original file.

Then **FlexInjector** (DizqueTV only, last button on the page) walks the channel and inserts Flex between "to ads" and "back" bumps so the commercial hole is actually a hole. Tunarr and ComBreakDirect do not use this button.

EPG tips for Cutless + DizqueTV 1.7+ (from the Cutless guide, still true):

- Enable "Merge adjacent programs with same content" so five virtual parts look like one show in the guide.
- Drop "Minimum program duration to appear in the TV guide" to 60 seconds. Default 300 will hide intros.

`dizquetv_container_name` and `dizquetv_channel_number` in `config.py` are leftovers from when we SSH'd into Unraid and exec'd the container. The HTTP path does not read them. See [Configuration Reference](Configuration-Reference.md).

---

## Tunarr

Same idea as DizqueTV, worse handshake. `PlexToTunarr` POSTs at Tunarr the way a browser would, because that is what the API looked like when we wrote it. Flex duration is required up front (`M:SS`) and baked into "Create Toonami Channel with Flex." There is no separate FlexInjector step.

**Tunarr does not support Cutless.** The timestamp fields are not there. `FlagManager.evaluate_platform_compatibility('tunarr')` forces Cutless off. If you need virtual cuts, that is DizqueTV 1.7+ or ComBreakDirect. We would love Tunarr to grow the fields. That is a Tunarr feature request, not a checkbox we forgot.

---

## ComBreakDirect

This is the "we built a Gundam" option. No URL. No Plex login page. Folders, then the rest of the pipeline, then "Create ComBreakDirect Channel," which is `ComBreakToComBreakDirect` POSTing the cutless lineup at `http://127.0.0.1:8083/channels` (or whatever `CBDIRECT_BASE_URL` is).

What you get:

- A landing page at `http://localhost:8083/` with copy buttons
- `GET /playlist.m3u8` (and `/playlist.m3u` for people who cannot let go)
- `GET /api/xmltv.xml`
- `GET /video/channel/{N}` — continuous MPEG-TS, Studio → FIFO → Broadcast FFmpeg (`+genpts`) → BroadcastTower → one Antenna per client
- `GET /discover.json`, `/lineup.json`, `/lineup_status.json` — HDHomeRun cosplay so Plex DVR can find it
- A `LineupExtender` watchdog per channel that, three hours before the tape runs out, runs ShowScheduler again and stitches the next chunk on. Wall-clock, not playback. You can leave. It keeps going.

Desktop TOM: you have to hit **Start ComBreakDirect Server** on Page 1. After channel create, "Open Web UI" can minimize TOM to the taskbar / Dock so the process stays alive. Closing the window with background mode on minimizes. Use the actual quit path when you want the tower to go dark.

Docker: `start.sh` already launches `run_server.py` in the background and Absolution with `--docker --cutless`. Publish **8083** or Plex will stare at you.

Standalone: `python3 run_server.py` from the repo root. Not `python3 -m ComBreakDirect.run_server`. That module path is a ghost.

Keep this process running. DizqueTV and Tunarr are someone else's daemon. ComBreakDirect is *this* daemon. That is the trade.

Jellyfin: add the same HDHomeRun tuner URL. Both can be tuned at once. That is what the BroadcastTower is for.

You can also skip Plex and Jellyfin entirely and watch in Absolution. That is the next section.

Deep dive: [ComBreakDirect](ComBreakDirect.md). Ports, env, `channels.json` persistence: [Configuration Reference](Configuration-Reference.md) and [Docker Setup](Docker-Setup.md).

---

## Watch it in the browser (Absolution `/watch`)

This is the thing I documented like a rumor and then you said "didn't I make a player." You did. The long version — playback, the guide split, every theme, every skin, how to drop a new one in, the 100% Python purity rules, the failure modes — is **[Watch.md](Watch.md)**. Go there.

The one-paragraph version: Absolution (`python3 main.py --webui`, port **8081**) has a navbar link that says **Watch**. That is a television pointed at ComBreakDirect. Native `<video>`, no JavaScript player, Safari gets HLS, everyone else gets fragmented MP4, both are ffmpeg copy-remuxes so we do not re-encode. Guide skins (Prevue hotel lobby, TiVo Central with the TOOM guy, DirecTV, FiOS, i-Guide) overlay the still-playing picture. Era themes paint the rest of Absolution. Port **8083** is the tuner. Port **8081** `/watch` is the set. TOM does not have this. Clydes does not have this. The `:8083/` landing page is copy-paste URLs, not a TV.

---

## Jellyfin (and friends)

FAQ used to say "not directly." That was true when the only platforms were DizqueTV and Tunarr. ComBreakDirect speaks HDHomeRun and XMLTV. Jellyfin's Live TV stack will take the tuner. Emby has not been tested by us. If you make it work, tell Discord.

DizqueTV / Tunarr → Jellyfin is still "not our circus." Those products talk to Plex.

---

## What the wizard hides on purpose

ComBreakDirect skips:

- Plex login (Page 2)
- "Get Plex Timestamps"
- Move Files vs Prepopulate — it Prepopulates, because Cutless
- Page 7, "Let's Make Another Channel" — the channel extends itself
- FlexInjector

DizqueTV / Tunarr skip:

- "Start ComBreakDirect Server"
- Anything about M3U / XMLTV / HDHomeRun in the completion popup

If a button you expected is missing, you probably clicked a different platform than you think you did. S.A.R.A. (click any page title five times in two seconds) will tell you what `platform_type` is actually in `app_data`.

---

## Network switching vs platforms

Changing the network (Advanced → Validate → Apply & Restart) does not change the platform. It changes the bump prefix, the Wikipedia check, and the `{network}.db` filename. You can run Cartoon Network through ComBreakDirect. You can run Networkless through DizqueTV. You still have to name the files. See [File Naming Conventions](File-Naming-Conventions.md) and the FAQ entry "Does this only work for Toonami?"

---

## Related

- [Configuration Reference](Configuration-Reference.md)
- [Cutless Mode](Cutless.md)
- [ComBreakDirect](ComBreakDirect.md)
- [User Guides](User-Guides.md)
- [Troubleshooting](Troubleshooting.md)

Until next time, Space Cowboy.
