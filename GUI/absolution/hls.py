"""
Per-channel HLS lanes — the Safari path.

Safari will not play a chunked fragmented-MP4 stream (it demands HLS for
live video and shows its 'Video can't be played' overlay instead), while
Chrome/Firefox play progressive fMP4 but not native HLS. So the <video>
tag offers both sources and each browser takes the one it can eat:

    <source src="/hls/<ch>/live.m3u8" type="application/vnd.apple.mpegurl">
    <source src="/video/<ch>.mp4"     type="video/mp4">

A lane is one ffmpeg copy-remux per CHANNEL (not per viewer — HLS files
are shared) writing rolling 2-second MPEG-TS segments into a temp dir.
Lanes start on first playlist request and a reaper retires any lane
nobody has asked about for a minute, killing its ffmpeg and removing its
directory. Nothing here re-encodes; it is the same stream-copy discipline
as the fMP4 route.
"""

import os
import shutil
import subprocess
import tempfile
import threading
import time

from API.utils.ErrorManager import get_error_manager

_SEGMENT_SECONDS = 2
_LIST_SIZE = 6
_STARTUP_TIMEOUT_SECONDS = 12.0
_IDLE_REAP_SECONDS = 60.0
_REAPER_INTERVAL_SECONDS = 15.0

_lock = threading.Lock()
_lanes = {}  # channel -> {"dir", "process", "last_access"}
_reaper_started = False


def _scrubbed_env():
    # Same rule as the fMP4 route: a localhost pull must never be
    # intercepted by injected proxy env.
    return {key: value for key, value in os.environ.items()
            if key.lower() not in ('http_proxy', 'https_proxy', 'all_proxy')}


def _spawn(channel, source_url, lane_dir, ffmpeg):
    command = [
        ffmpeg, '-hide_banner', '-loglevel', 'error',
        '-i', source_url,
        '-c', 'copy',
        '-f', 'hls',
        '-hls_time', str(_SEGMENT_SECONDS),
        '-hls_list_size', str(_LIST_SIZE),
        '-hls_flags', 'delete_segments',
        '-hls_segment_filename', os.path.join(lane_dir, 'seg%05d.ts'),
        os.path.join(lane_dir, 'live.m3u8'),
    ]
    return subprocess.Popen(command, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, env=_scrubbed_env())


def _reaper_loop():
    while True:
        time.sleep(_REAPER_INTERVAL_SECONDS)
        now = time.monotonic()
        with _lock:
            expired = [channel for channel, lane in _lanes.items()
                       if now - lane['last_access'] > _IDLE_REAP_SECONDS]
            lanes = [(channel, _lanes.pop(channel)) for channel in expired]
        for channel, lane in lanes:
            _retire(lane)


def _retire(lane):
    try:
        lane['process'].kill()
        lane['process'].wait(timeout=5)
    except Exception:
        pass
    shutil.rmtree(lane['dir'], ignore_errors=True)


def _ensure_reaper():
    global _reaper_started
    with _lock:
        if not _reaper_started:
            threading.Thread(target=_reaper_loop, daemon=True).start()
            _reaper_started = True


def lane_dir(channel, source_url, ffmpeg):
    """Return the lane directory for a channel, starting its ffmpeg if
    needed and blocking briefly until the playlist exists. None on failure
    (the <video> then falls through to its next <source>)."""
    _ensure_reaper()
    with _lock:
        lane = _lanes.get(channel)
        if lane is not None and lane['process'].poll() is None:
            lane['last_access'] = time.monotonic()
            return lane['dir']
        if lane is not None:  # ffmpeg died — clean up and relaunch
            _lanes.pop(channel, None)
        stale = lane
    if stale is not None:
        _retire(stale)

    base = os.path.join(tempfile.gettempdir(), 'absolution_hls')
    os.makedirs(base, exist_ok=True)
    new_dir = tempfile.mkdtemp(prefix=f'ch{channel}_', dir=base)
    try:
        process = _spawn(channel, source_url, new_dir, ffmpeg)
    except OSError as exc:
        get_error_manager().send_error_level(
            source="Absolution", operation="hls_lane",
            message=f"Could not start the HLS lane for channel {channel}",
            details=str(exc),
            suggestion="Check that ffmpeg is installed and runnable",
        )
        shutil.rmtree(new_dir, ignore_errors=True)
        return None

    with _lock:
        _lanes[channel] = {'dir': new_dir, 'process': process,
                           'last_access': time.monotonic()}

    playlist = os.path.join(new_dir, 'live.m3u8')
    deadline = time.monotonic() + _STARTUP_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if os.path.exists(playlist):
            return new_dir
        if process.poll() is not None:
            break
        time.sleep(0.25)

    get_error_manager().send_warning(
        source="Absolution", operation="hls_lane",
        message=f"HLS lane for channel {channel} produced no playlist",
        details=f"ffmpeg exit code: {process.poll()}",
        suggestion="Check that ComBreakDirect is streaming this channel",
    )
    with _lock:
        lane = _lanes.pop(channel, None)
    if lane is not None:
        _retire(lane)
    return None


def touch(channel):
    """Keep a lane alive while its segments are being fetched."""
    with _lock:
        lane = _lanes.get(channel)
        if lane is not None:
            lane['last_access'] = time.monotonic()
            return lane['dir']
    return None


def shutdown():
    """Kill every lane (atexit)."""
    with _lock:
        lanes = list(_lanes.values())
        _lanes.clear()
    for lane in lanes:
        _retire(lane)
