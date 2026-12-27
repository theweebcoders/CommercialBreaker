"""
Program-guide engine — shared data model and grid renderer for guide skins.

The engine owns the boring, correct parts: fetching XMLTV from the
ComBreakDirect server (stdlib urllib + xml.etree, keeping the project's
no-requests streak), windowing programmes to the visible timespan, and
emitting a neutral grid DOM. Skins own everything the viewer actually
sees: chrome, colors, fonts, video placement, and their canonical
entrance animation — all CSS.

Grid DOM contract (what skin CSS targets):

  .g-guide                     the grid wrapper
    .g-timebar > .g-timeslot   half-hour tick labels
    .g-row                     one channel row
      .g-chan                  channel number + name cell
      .g-lane                  the programme lane (position: relative)
        .g-cell                one programme, absolutely positioned with
                               left/width percentages; .g-cell.now = airing
          .g-cell-title
"""

import json
import threading
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from http.client import HTTPException

import config
from API.utils.ErrorManager import get_error_manager
from .html import esc

_TIMEOUT_SECONDS = 4

# Status and programme data tolerate short-lived snapshots. Channel discovery
# must see a create or wipe on the very next request, even from another client.
_STATUS_TTL = 3.0
_GUIDE_TTL = 15.0
_cache_lock = threading.Lock()
_cache = {}  # key -> (expires_at, value)


def _cached(key, ttl, loader):
    now = time.monotonic()
    with _cache_lock:
        entry = _cache.get(key)
        if entry and entry[0] > now:
            return entry[1]
    value = loader()
    with _cache_lock:
        _cache[key] = (now + ttl, value)
    return value


def channel_sort_key(value):
    """Numeric-first channel ordering: '2' before '10', text channels last."""
    text = str(value)
    digits = ''.join(ch for ch in text if ch.isdigit())
    return (0, int(digits)) if digits else (1, text)

# ComBreakDirect is (almost always) on this machine. System proxy env vars
# must never intercept these server-to-server calls — urllib's no_proxy
# handling can't parse CIDR entries like 127.0.0.0/8, so an injected
# HTTP_PROXY would silently black-hole localhost. Bypass proxies entirely.
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def cbd_base_url():
    return getattr(config, 'CBDIRECT_BASE_URL', 'http://127.0.0.1:8083').rstrip('/')


def _fetch_json(path):
    try:
        with _opener.open(f'{cbd_base_url()}{path}', timeout=_TIMEOUT_SECONDS) as response:
            return json.loads(response.read().decode('utf-8'))
    except (HTTPException, OSError, ValueError):
        return None


def fetch_status():
    """Server-side read of ComBreakDirect /status (TTL-cached). None = offline."""
    return _cached('status', _STATUS_TTL, lambda: _fetch_json('/status'))


def fetch_lineup():
    """Read the current tuner lineup, including channels without active studios."""
    return _fetch_json('/lineup.json')


def _parse_xmltv_time(value):
    # XMLTV: "20260710120000 +0000" (offset optional)
    value = value.strip()
    try:
        if ' ' in value:
            return datetime.strptime(value, '%Y%m%d%H%M%S %z')
        return datetime.strptime(value, '%Y%m%d%H%M%S').replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def fetch_guide(hours=3.0):
    """Fetch + window the EPG. Returns
    {'now', 'span_hours', 'channels': [{'number','name','programmes': [...]}]}
    or None when the server is unreachable / has no guide."""
    return _cached(f'guide:{hours}', _GUIDE_TTL, lambda: _fetch_guide_uncached(hours))


def _fetch_guide_uncached(hours):
    try:
        with _opener.open(f'{cbd_base_url()}/api/xmltv.xml', timeout=_TIMEOUT_SECONDS) as response:
            raw = response.read()
    except (urllib.error.URLError, OSError):
        return None

    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        get_error_manager().send_warning(
            source="Absolution", operation="fetch_guide",
            message="ComBreakDirect returned an unparseable XMLTV guide",
            details=str(exc),
        )
        return None

    now = datetime.now(timezone.utc)
    window_end = now + timedelta(hours=hours)
    span_seconds = (window_end - now).total_seconds()

    names = {}
    for channel in root.findall('channel'):
        display = channel.findtext('display-name') or channel.get('id', '?')
        names[channel.get('id')] = display

    lanes = {channel_id: [] for channel_id in names}
    for programme in root.findall('programme'):
        channel_id = programme.get('channel')
        if channel_id not in lanes:
            continue
        start = _parse_xmltv_time(programme.get('start', ''))
        stop = _parse_xmltv_time(programme.get('stop', ''))
        if start is None or stop is None or stop <= now or start >= window_end:
            continue
        visible_start = max(start, now)
        visible_stop = min(stop, window_end)
        lanes[channel_id].append({
            'title': programme.findtext('title') or 'Unknown',
            'start': start,
            'stop': stop,
            'airing': start <= now < stop,
            'left_pct': (visible_start - now).total_seconds() / span_seconds * 100,
            'width_pct': (visible_stop - visible_start).total_seconds() / span_seconds * 100,
        })

    channels = []
    for channel_id, name in sorted(names.items(), key=lambda item: channel_sort_key(item[0])):
        number = ''.join(ch for ch in str(channel_id) if ch.isdigit()) or str(channel_id)
        channels.append({
            'id': channel_id,
            'number': number,
            'name': name,
            'programmes': sorted(lanes[channel_id], key=lambda p: p['start']),
        })
    return {'now': now, 'span_hours': hours, 'channels': channels}


def timebar(guide, slots_per_hour=2):
    """Half-hour tick labels across the window, aligned to the grid."""
    now = guide['now'].astimezone()
    total = int(guide['span_hours'] * slots_per_hour)
    # first tick: next half-hour boundary
    first = now.replace(minute=0 if now.minute < 30 else 30, second=0, microsecond=0)
    ticks = []
    span_seconds = guide['span_hours'] * 3600
    for i in range(total + 1):
        tick = first + timedelta(minutes=30 * i)
        offset = (tick - now).total_seconds()
        if offset < 0 or offset > span_seconds:
            continue
        # %I then strip the leading zero — %-I is a glibc/BSD extension that
        # raises ValueError on Windows, and Windows is a supported platform.
        label = tick.strftime('%I:%M %p').lstrip('0')
        ticks.append(
            f'<span class="g-timeslot" style="left: {offset / span_seconds * 100:.2f}%;">'
            f'{label}</span>'
        )
    return f'<div class="g-timebar">{"".join(ticks)}</div>'


def grid(guide, link_channels=True, include_timebar=True):
    """Neutral grid rows — skins style, never restructure."""
    rows = []
    for channel in guide['channels']:
        cells = ''.join(
            f'<div class="g-cell{" now" if p["airing"] else ""}" '
            f'style="left: {p["left_pct"]:.2f}%; width: {max(p["width_pct"], 1.5):.2f}%;" '
            f'title="{esc(p["title"])}">'
            f'<span class="g-cell-title">{esc(p["title"])}</span></div>'
            for p in channel['programmes']
        )
        chan_label = f'{esc(channel["number"])} {esc(channel["name"])}'
        if link_channels:
            chan_label = f'<a href="/watch/{esc(channel["number"])}">{chan_label}</a>'
        rows.append(
            '<div class="g-row">'
            f'<div class="g-chan">{chan_label}</div>'
            f'<div class="g-lane">{cells}</div>'
            '</div>'
        )
    bar = timebar(guide) if include_timebar else ''
    return f'<div class="g-guide">{bar}{"".join(rows)}</div>'
