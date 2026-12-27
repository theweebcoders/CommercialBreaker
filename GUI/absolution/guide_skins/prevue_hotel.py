"""
Prevue / hotel lobby — the auto-rolling 90s cable grid, done properly.

Canon (tedium.co, prevueguide.com): split screen — the top half runs the
picture beside a rotating information panel (welcome ident, LOCAL WEATHER,
dining & room service, now/next), the bottom half is the post-1993
embossed navy grid that rolls one screenful, HOLDS about four seconds,
then rolls again. Amiga character-generator typography: chunky, all-caps,
hard shadows, zero blur. You don't drive this guide; you wait for your
channel to roll past, like it's 1994 and the remote is across the room.

The weather panel is WeatherStar 4000-styled (navy gradient, gold header,
station line) and fed by real NWS observations via weather.py; when data
is unavailable it degrades to an era-appropriate apology card.

Everything periodic is phased to wall-clock (negative animation-delay),
so the panel document's 60s refresh lands mid-roll instead of snapping
the grid back to the top.
"""

import os
from datetime import datetime, timezone

import config
from ..guide import grid, timebar
from ..html import esc
from .. import weather
from . import _retro_fx as fx

_ROW_PX = 44          # fixed row height — the step math depends on it
_ROWS_PER_SCREEN = 6
_CAROUSEL_PERIOD = 32
_CAROUSEL_PANELS = 4

_DINING_DEFAULT = [
    ("CLYDE'S DINER", 'DECK 4', 'OPEN 24 HRS', 'EXT 4949'),
    ('THE VINDICATION LOUNGE', 'DECK 7', '5PM - 2AM', 'EXT 7001'),
    ("S.A.R.A.'S SYNTH-RAMEN", 'DECK 2', 'LATE NIGHT', 'EXT 2222'),
    ('ROOM SERVICE', 'ALL DECKS', 'ALWAYS', 'DIAL 0'),
]


def _wx_glyph(conditions):
    """Original chunky weather glyphs, keyed on condition keywords."""
    text = (conditions or '').upper()
    if 'THUNDER' in text or 'STORM' in text:
        art = ('<path d="M 20 34 h 32 a 10 10 0 0 0 0 -20 a 14 14 0 0 0 -27 -3 '
               'a 9 9 0 0 0 -5 23 z" fill="#c0c0c0"/>'
               '<path d="M 34 36 L 26 50 h 7 l -5 12 12 -16 h -7 l 6 -10 z" fill="#ffff00"/>')
    elif 'SNOW' in text or 'FLURR' in text:
        art = ('<path d="M 20 32 h 32 a 10 10 0 0 0 0 -20 a 14 14 0 0 0 -27 -3 '
               'a 9 9 0 0 0 -5 23 z" fill="#e8e8e8"/>'
               + ''.join(f'<circle cx="{x}" cy="{y}" r="3" fill="#ffffff"/>'
                         for x, y in ((26, 42), (36, 48), (46, 42), (31, 54), (41, 56))))
    elif 'RAIN' in text or 'SHOWER' in text or 'DRIZZLE' in text:
        art = ('<path d="M 20 32 h 32 a 10 10 0 0 0 0 -20 a 14 14 0 0 0 -27 -3 '
               'a 9 9 0 0 0 -5 23 z" fill="#a8b8c8"/>'
               + ''.join(f'<line x1="{x}" y1="40" x2="{x - 4}" y2="52" '
                         'stroke="#00ffff" stroke-width="3"/>'
                         for x in (28, 38, 48)))
    elif 'CLOUD' in text or 'OVERCAST' in text or 'FOG' in text:
        art = ('<circle cx="26" cy="26" r="11" fill="#ffff00"/>'
               '<path d="M 24 44 h 34 a 10 10 0 0 0 0 -20 a 14 14 0 0 0 -27 -3 '
               'a 9 9 0 0 0 -7 23 z" fill="#d8d8d8"/>')
    else:  # clear / sunny / unknown
        art = ('<circle cx="36" cy="34" r="13" fill="#ffff00"/>'
               + ''.join(f'<line x1="36" y1="34" x2="{36 + dx}" y2="{34 + dy}" '
                         'stroke="#ffff00" stroke-width="3" stroke-linecap="round"/>'
                         for dx, dy in ((0, -24), (0, 24), (-24, 0), (24, 0),
                                        (-17, -17), (17, -17), (-17, 17), (17, 17))))
    return f'<svg viewBox="0 0 72 72" class="pv-wx-glyph" role="img">{art}</svg>'


def _dining_rows():
    configured = getattr(config, 'ABSOLUTION_HOTEL_DINING',
                         os.environ.get('ABSOLUTION_HOTEL_DINING'))
    entries = configured if isinstance(configured, (list, tuple)) else _DINING_DEFAULT
    rows = []
    for entry in entries[:6]:
        if isinstance(entry, str):
            cells = f'<td colspan="4">{esc(entry.upper())}</td>'
        else:
            cells = ''.join(f'<td>{esc(str(part).upper())}</td>' for part in entry)
        rows.append(f'<tr>{cells}</tr>')
    return ''.join(rows)


def _panel_welcome():
    return ('<div class="pv-panel pv-welcome">'
            '<div class="pv-panel-title">WELCOME ABOARD</div>'
            '<div class="pv-big">THE ABSOLUTION</div>'
            '<div class="pv-line">GUEST SERVICES CHANNEL</div>'
            '<div class="pv-line pv-cyan">TOONAMI &middot; ALL NIGHT &middot; EVERY NIGHT</div>'
            '<div class="pv-line pv-dim">FRONT DESK: DIAL 0</div>'
            '</div>')


def _panel_weather():
    observed = weather.current()
    if observed is None:
        return ('<div class="pv-panel pv-ws">'
                '<div class="pv-ws-head">LOCAL FORECAST</div>'
                '<div class="pv-ws-body"><div class="pv-big">&nbsp;</div>'
                '<div class="pv-line">WEATHER DATA TEMPORARILY UNAVAILABLE</div>'
                '<div class="pv-line pv-dim">PLEASE ENJOY THE PROGRAMMING</div>'
                '<div class="pv-line pv-dim">SET ABSOLUTION_WEATHER_LATLON FOR CONDITIONS</div>'
                '</div></div>')
    humidity = (f'<div class="pv-ws-row"><span>HUMIDITY</span>'
                f'<span>{observed["humidity"]}%</span></div>'
                if observed.get('humidity') is not None else '')
    station = (f'<div class="pv-ws-station">CONDITIONS AT {esc(observed["station"])}</div>'
               if observed.get('station') else '')
    forecast = weather.extended() or []
    extended_rows = ''.join(
        f'<div class="pv-ws-row"><span>{esc(period["name"][:9])}</span>'
        f'<span>{esc(str(period["temp"]))}&deg;{esc(period["unit"])}</span></div>'
        for period in forecast[:3]
    )
    return (
        '<div class="pv-panel pv-ws">'
        '<div class="pv-ws-head">CURRENT CONDITIONS</div>'
        '<div class="pv-ws-body">'
        f'{station}'
        '<div class="pv-ws-main">'
        f'{_wx_glyph(observed["conditions"])}'
        f'<div class="pv-ws-temp">{observed["temp_f"]}&deg;</div>'
        '</div>'
        f'<div class="pv-line">{esc(observed["conditions"])}</div>'
        f'<div class="pv-ws-row"><span>WIND</span><span>{observed["wind_mph"]} MPH</span></div>'
        f'{humidity}'
        f'{extended_rows}'
        '</div></div>'
    )


def _panel_dining():
    return ('<div class="pv-panel pv-dining">'
            '<div class="pv-panel-title">DINING &amp; ROOM SERVICE</div>'
            f'<table class="pv-dining-table">{_dining_rows()}</table>'
            '<div class="pv-line pv-dim">CHARGES BILLED TO YOUR QUARTERS</div>'
            '</div>')


def _panel_now_next(channel, guide):
    airing, upcoming = None, None
    for entry in guide['channels']:
        if entry['number'] == str(channel):
            programmes = entry['programmes']
            airing = next((p for p in programmes if p['airing']), None)
            future = [p for p in programmes if not p['airing']]
            upcoming = future[0] if future else None
            break
    now_title = esc(airing['title'].upper()) if airing else 'STAND BY'
    next_title = esc(upcoming['title'].upper()) if upcoming else 'MORE TOONAMI'
    return ('<div class="pv-panel pv-promo">'
            f'<div class="pv-panel-title">YOU ARE WATCHING CH {esc(channel)}</div>'
            f'<div class="pv-line pv-cyan">NOW</div><div class="pv-big pv-small-big">{now_title}</div>'
            f'<div class="pv-line pv-cyan">NEXT</div><div class="pv-line">{next_title}</div>'
            f'<a class="pv-exit" href="/watch/{esc(channel)}">RETURN TO PROGRAM</a>'
            '</div>')


def _render(ctx, channel, guide):
    # Clock and animation phases come from FRESH wall-clock, never from the
    # guide dict — the guide is TTL-cached, and a frozen 'now' would hand
    # consecutive panel refreshes identical phases (visible scroll snap)
    # and a clock up to 15 seconds slow.
    now = datetime.now(timezone.utc)
    now_epoch = now.timestamp()
    clock = now.astimezone().strftime('%I:%M %p').lstrip('0')

    delays = fx.carousel_delays(_CAROUSEL_PANELS, _CAROUSEL_PERIOD, now_epoch)
    panels = [_panel_welcome(), _panel_weather(), _panel_dining(),
              _panel_now_next(channel, guide)]
    carousel = ''.join(
        panel.replace('class="pv-panel',
                      f'style="animation-delay: {delay:.2f}s" class="pv-panel', 1)
        for panel, delay in zip(panels, delays)
    )

    rows = grid(guide, include_timebar=False)
    row_count = len(guide['channels'])
    scroll_style = fx.stepped_scroll_style(
        'pv-roll', '.pv-scroll', rows=row_count, row_height_px=_ROW_PX,
        rows_per_screen=_ROWS_PER_SCREEN, now_epoch=now_epoch)

    observed = weather.current()
    bar_wx = (f'<span class="pv-bar-wx">{_wx_glyph(observed["conditions"])}'
              f'{observed["temp_f"]}&deg;</span>') if observed else ''

    return f"""
{scroll_style}
<div class="pv">
  <div class="pv-top">
    <div class="gv-slot pv-slot"></div>
    <div class="pv-carousel">{carousel}</div>
  </div>
  <div class="pv-bar">
    <span class="pv-clock">{esc(clock)}</span>
    {bar_wx}
    {timebar(guide)}
  </div>
  <div class="pv-window">
    <div class="pv-scroll">
      {rows}
      {rows}
    </div>
  </div>
</div>"""


_CSS = f"""
/* Prevue / hotel-lobby guide skin — generated from Python */

.pv {{
  position: fixed;
  inset: 0;
  display: flex;
  flex-direction: column;
  background: #00007c;
  font-family: 'Consolas', 'Menlo', 'Courier New', monospace;
  color: #ffffff;
}}

/* --- top half: picture hole + rotating info panel --------------------------- */

.pv-top {{
  position: relative;
  height: 44vh;
  flex: none;
  background: #000000;
  border-bottom: 4px solid #c0c0c0;
  display: flex;
}}

/* the see-through hole; parent's .gv-video sits at identical coordinates */
.pv-slot {{ position: fixed; top: 0; left: 0; width: 56vw; height: 44vh; }}
body.gv-parent .gv-video {{
  top: 0; left: 0; width: 56vw; height: 44vh; object-fit: contain;
}}

.pv-carousel {{
  position: absolute;
  top: 0; right: 0; bottom: 0;
  width: 44vw;
  background: #000068;
  border-left: 4px solid #c0c0c0;
  overflow: hidden;
}}

.pv-panel {{
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  padding: 18px;
  text-align: center;
  opacity: 0;
  animation: pv-carousel {_CAROUSEL_PERIOD}s linear infinite;
  {fx.dither('#000068', '#000060', 3)}
}}

{fx.carousel_keyframes('pv-carousel', _CAROUSEL_PANELS, _CAROUSEL_PERIOD)}

.pv-panel-title {{
  color: #ffff00;
  font-weight: 700;
  font-size: 1.15rem;
  letter-spacing: 0.14em;
  {fx.hard_shadow(2, 2)}
  border-bottom: 2px solid #c0c0c0;
  padding-bottom: 6px;
}}

.pv-big {{
  font-size: 2rem;
  font-weight: 700;
  color: #ffff00;
  letter-spacing: 0.1em;
  {fx.hard_shadow(3, 3)}
}}

.pv-small-big {{ font-size: 1.4rem; }}
.pv-line {{ color: #ffffff; font-weight: 700; letter-spacing: 0.1em; font-size: 0.95rem; }}
.pv-cyan {{ color: #00ffff; }}
.pv-dim  {{ color: #9a9ad0; font-size: 0.75rem; }}

.pv-exit {{
  margin-top: 8px;
  color: #ffff00;
  text-decoration: none;
  border: 2px solid #ffff00;
  padding: 6px 14px;
  font-weight: 700;
  letter-spacing: 0.1em;
}}

.pv-exit:hover {{ background: #ffff00; color: #00007c; }}

/* --- WeatherStar 4000 panel -------------------------------------------------- */

.pv-ws {{
  background: linear-gradient(180deg, #101070 0%, #1838a8 55%, #2048c0 100%);
  justify-content: flex-start;
  gap: 6px;
}}

.pv-ws-head {{
  width: 100%;
  font-size: 1.25rem;
  font-weight: 700;
  letter-spacing: 0.12em;
  color: #ffd200;
  {fx.hard_shadow(2, 2)}
  background: linear-gradient(180deg, #602800 0%, #904000 100%);
  border-bottom: 3px solid #ffd200;
  padding: 8px 0;
}}

.pv-ws-body {{ display: flex; flex-direction: column; gap: 8px; width: 100%; padding: 4px 18px; }}
.pv-ws-station {{ color: #ffffff; font-size: 0.7rem; letter-spacing: 0.08em; {fx.hard_shadow(1, 1)} }}
.pv-ws-main {{ display: flex; align-items: center; justify-content: center; gap: 18px; }}
.pv-ws-temp {{ font-size: 3.4rem; font-weight: 700; color: #ffffff; {fx.hard_shadow(4, 4)} }}
.pv-wx-glyph {{ width: 64px; height: 64px; filter: drop-shadow(3px 3px 0 #000000); }}

.pv-ws-row {{
  display: flex;
  justify-content: space-between;
  color: #00ffff;
  font-weight: 700;
  font-size: 0.9rem;
  border-bottom: 1px solid rgba(255,255,255,0.25);
  padding: 2px 0;
}}

/* --- dining ------------------------------------------------------------------ */

.pv-dining-table {{ border-collapse: collapse; width: 100%; }}
.pv-dining-table td {{
  color: #ffffff;
  font-weight: 700;
  font-size: 0.8rem;
  padding: 6px 8px;
  border-bottom: 2px solid #000000;
  background: #000082;
  text-align: left;
}}
.pv-dining-table td:first-child {{ color: #ffff00; }}

/* --- timebar ------------------------------------------------------------------ */

.pv-bar {{
  position: relative;
  height: 34px;
  flex: none;
  background: linear-gradient(180deg, #6a6a6a 0%, #3a3a3a 100%);
  border-bottom: 2px solid #c0c0c0;
  display: flex;
  align-items: center;
}}

.pv-clock {{
  width: 110px;
  text-align: center;
  color: #ffff00;
  font-weight: 700;
  font-size: 1rem;
  {fx.hard_shadow(2, 2)}
}}

.pv-bar-wx {{ display: flex; align-items: center; gap: 4px; color: #00ffff; font-weight: 700; }}
.pv-bar-wx .pv-wx-glyph {{ width: 24px; height: 24px; }}

.pv-bar .g-timebar {{ position: relative; flex: 1; height: 100%; margin-left: 24px; }}
.pv-bar .g-timeslot {{
  position: absolute;
  top: 7px;
  color: #ffff00;
  font-size: 0.85rem;
  font-weight: 700;
  {fx.hard_shadow(1, 1)}
}}

/* --- the embossed 1993 grid ----------------------------------------------------- */

.pv-window {{ flex: 1; overflow: hidden; position: relative; }}

.pv .g-guide {{ padding: 0; }}

.pv .g-row {{ display: flex; height: {_ROW_PX}px; padding: 3px 8px 3px 8px; box-sizing: border-box; }}

.pv .g-chan {{
  flex: 0 0 132px;
  background: linear-gradient(180deg, #ffff40 0%, #d8d800 100%);
  color: #00007c;
  font-weight: 700;
  padding: 8px 8px;
  {fx.bevel_out('#ffffa0', '#606000', 2)}
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}}

.pv .g-chan a {{ color: #00007c; text-decoration: none; pointer-events: none; }}

.pv .g-lane {{
  position: relative;
  flex: 1;
  margin-left: 6px;
  background: #000058;
  {fx.bevel_in('#4040c0', '#000030', 2)}
  overflow: hidden;
}}

.pv .g-cell {{
  position: absolute;
  top: 0; bottom: 0;
  background: linear-gradient(180deg, #2828a0 0%, #181880 100%);
  {fx.bevel_out('#5050d0', '#000040', 2)}
  padding: 8px 8px;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  color: #ffffff;
  font-weight: 700;
  font-size: 0.9rem;
  {fx.hard_shadow(1, 1)}
}}

.pv .g-cell.now {{
  background: linear-gradient(180deg, #00a0a0 0%, #007878 100%);
  color: #ffff00;
}}
"""

SKIN = {
    'slug': 'prevue_hotel',
    'name': 'Prevue / Hotel Lobby',
    'default': False,
    'render': _render,
    'css': _CSS,
    'refresh': 60,
    'window_hours': 1.5,
    'video_mode': 'overlay',  # opaque navy field — video rides above the iframe
}
