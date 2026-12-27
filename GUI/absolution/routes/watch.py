"""
/watch — the TV.

Playback is a native <video> pointed at /video/<n>.mp4: a per-viewer
ffmpeg copy-remux of ComBreakDirect's live MPEG-TS into fragmented MP4,
streamed chunked. No JavaScript player, no re-encode — ffmpeg (already
this project's core external tool) just rewraps the container into
something every browser plays natively.

The guide is rendered by the active provider skin (guide_skins/), each
with its canonical chrome and entrance animation. The player and guide
pages are immersive full-bleed documents outside the normal wizard shell.
"""

import os
import re
import shutil
import subprocess

from API.utils.WebRuntime import (Blueprint, Response, abort, redirect, request,
                                  send_from_directory, streaming_head_response)

import config
from API.utils.ErrorManager import get_error_manager
from ComBreakDirect.utilities.ExecutableUtils import get_executable_path
from .. import hls
from ..context import get_context
from ..guide import cbd_base_url, channel_sort_key, fetch_guide, fetch_lineup
from ..html import card, esc, form, link_button, shell, submit_button
from ..wasm import GHOST_BUSTER

bp = Blueprint('watch', __name__)

_CHUNK_BYTES = 64 * 1024


class _FFmpegStream:
    """Iterator that owns one viewer's remux process and always cleans it up."""

    def __init__(self, process, channel, source):
        self.process = process
        self.channel = channel
        self.source = source
        self.closed = False

    def __iter__(self):
        return self

    def __next__(self):
        chunk = self.process.stdout.read(_CHUNK_BYTES)
        if chunk:
            return chunk
        self.close()
        raise StopIteration

    def close(self):
        if self.closed:
            return
        self.closed = True
        died_on_its_own = self.process.poll() is not None
        if died_on_its_own and self.process.returncode != 0:
            stderr_tail = b''
            try:
                stderr_tail = self.process.stderr.read(2048) or b''
            except (OSError, ValueError):
                pass
            get_error_manager().send_error_level(
                source="Absolution", operation="video_remux",
                message=f"ffmpeg remux for channel {self.channel} failed "
                        f"(exit {self.process.returncode})",
                details=stderr_tail.decode('utf-8', 'replace').strip() or None,
                suggestion="Check that ComBreakDirect is still streaming; "
                           f"VLC fallback: {self.source}",
            )
        if self.process.poll() is None:
            self.process.kill()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            # close() runs on the serving worker, from the response writer's
            # finally — an ffmpeg wedged past SIGKILL (stuck reading a dead
            # source) would otherwise hold that worker forever, and raising
            # here would mask whatever actually ended the stream.
            self.process.poll()  # reap it if it died while we were waiting
            get_error_manager().send_error_level(
                source="Absolution", operation="video_remux",
                message=f"ffmpeg remux for channel {self.channel} would not exit",
                details="Still running 5s after kill; the viewer was released anyway",
                suggestion="End the stray ffmpeg process manually if it lingers; "
                           f"VLC fallback: {self.source}",
            )


def _ffmpeg_path():
    # Same resolver ComBreakDirect's broadcast pipeline uses — one verdict
    # about where ffmpeg lives, not two.
    try:
        return get_executable_path('ffmpeg', getattr(config, 'ffmpeg_path', None))
    except Exception:
        return shutil.which('ffmpeg')


def _channels():
    """None = lineup unavailable; only an empty list means no channels."""
    lineup = fetch_lineup()
    if not isinstance(lineup, list):
        return None
    # The tuner streams /video/channel/<int:channel_number>. Never turn
    # arbitrary metadata or a lineup-provided URL into a playback path.
    numbers = {}
    for entry in lineup:
        if isinstance(entry, dict):
            number = str(entry.get('GuideNumber', ''))
            if number.isascii() and number.isdecimal():
                numbers[number] = None
    if lineup and not numbers:
        return None
    return sorted(numbers, key=channel_sort_key)


_OFFLINE_COPY = (
    '<p><b>ComBreakDirect is not streaming.</b></p>'
    '<p>Unlike DizqueTV and Tunarr (which run independently), ComBreakDirect is part '
    'of CommercialBreaker — channels only stream while the app is running. Start the '
    'server from <a href="/page/1?platform=combreakdirect">Choose Your Platform</a>, '
    'or create a channel first on <a href="/page/6">Create Your Toonami Channel</a>.</p>'
)


@bp.route('/watch')
def watch_home():
    ctx = get_context()
    channels = _channels()

    if channels is None:
        body = card(_OFFLINE_COPY, title='Broadcast Tower Offline')
        return shell(ctx, 'Watch', body, subtitle='Television, Remembered')
    if not channels:
        body = card(
            '<p>The tower is powered on, but no channels exist yet. Create one on '
            '<a href="/page/6">Create Your Toonami Channel</a>.</p>',
            title='No Channels',
        )
        return shell(ctx, 'Watch', body, subtitle='Television, Remembered')

    rows = ''.join(
        '<div class="btn-row">'
        + link_button(f'Channel {esc(number)}', f'/watch/{esc(number)}', kind='primary')
        + link_button('Guide', f'/watch/{esc(number)}/guide', kind='utility')
        + '</div>'
        for number in channels
    )

    active_skin = ctx.active_guide_skin()
    skin_options = ''.join(
        f'<option value="{esc(slug)}"'
        + (' selected' if active_skin and slug == active_skin['slug'] else '')
        + f'>{esc(skin.get("name", slug))}</option>'
        for slug, skin in sorted(ctx.guide_skins.items())
    )
    skin_picker = card(
        form('/api/guide-skin',
             '<label class="field-label" for="skin">Guide Provider</label>'
             f'<select id="skin" name="skin">{skin_options}</select>'
             f'<div class="btn-row">{submit_button("Switch Provider", kind="utility")}</div>'),
        title='Guide Skin',
    ) if ctx.guide_skins else ''

    body = card(rows, title='Channels') + skin_picker
    return shell(ctx, 'Watch', body, subtitle='Television, Remembered')


@bp.route('/api/guide-skin', methods=['POST'])
def set_guide_skin():
    ctx = get_context()
    ctx.set_guide_skin(request.form.get('skin', ''))
    return redirect(request.referrer or '/watch')


def _video_tag(channel, css_class=''):
    """Dual-source live video: Safari takes the HLS lane (it refuses chunked
    fMP4), Chrome/Firefox skip HLS and take the progressive fMP4 remux."""
    class_attr = f' class="{esc(css_class)}"' if css_class else ''
    return (f'<video{class_attr} autoplay muted playsinline>'
            f'<source src="/hls/{esc(channel)}/live.m3u8" '
            f'type="application/vnd.apple.mpegurl">'
            f'<source src="/video/{esc(channel)}.mp4" type="video/mp4">'
            f'</video>')


def _tv_document(ctx, title, body, extra_css_href=None, meta_refresh=None,
                 body_class='tv', extra_head=''):
    """Immersive full-bleed page — no wizard shell, no stream dock."""
    theme = ctx.active_theme()
    skin_link = f'<link rel="stylesheet" href="{esc(extra_css_href)}">' if extra_css_href else ''
    refresh = (f'<meta http-equiv="refresh" content="{esc(meta_refresh)}">'
               if meta_refresh else '')
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{refresh}
<title>{esc(title)} — Absolution</title>
<link rel="icon" href="/favicon.ico">
<link rel="stylesheet" href="/theme.css?t={esc(theme['slug'])}">
{GHOST_BUSTER}
{skin_link}
{extra_head}
</head>
<body class="{esc(body_class)}">
{body}
</body>
</html>"""


@bp.route('/watch/<channel>')
def watch_channel(channel):
    ctx = get_context()
    channels = _channels()
    if channels is None or channel not in channels:
        return redirect('/watch')

    body = f"""
<div class="tv-stage">
  {_video_tag(channel)}
  <div class="tv-chrome">
    <span class="tv-chan">CH {esc(channel)}</span>
    <a href="/watch/{esc(channel)}/guide">Guide</a>
    <a href="/watch">Channels</a>
  </div>
</div>"""
    return _tv_document(ctx, f'Channel {channel}', body)


@bp.route('/watch/<channel>/guide')
def watch_guide(channel):
    """Parent guide page: holds the live <video> (which NEVER reloads) plus
    a transparent iframe carrying the skin's panel document, which is the
    thing that meta-refreshes to keep clock/weather/grid current.

    Geometry contract: the skin's CSS styles `.gv-video` (this parent-side
    video element) and leaves a transparent `.gv-slot` hole in its panel
    layout at the same coordinates, so the video shows through.
    """
    ctx = get_context()
    skin = ctx.active_guide_skin()
    if skin is None:
        return redirect(f'/watch/{channel}')

    # Guide availability is the PANEL's problem (it retries on a 5s refresh);
    # the parent only needs the video and the frame, and must survive a
    # transient EPG outage without bouncing the viewer.
    overlay = ' gv-overlay' if skin.get('video_mode') == 'overlay' else ''
    body = f"""
{_video_tag(channel, css_class='gv-video')}
<iframe class="gv-panel" src="/watch/{esc(channel)}/guide/panel"
        allowtransparency="true" title="program guide"></iframe>"""
    return _tv_document(ctx, f'Guide — Channel {channel}', body,
                        extra_css_href=f'/guide-skin.css?s={esc(skin["slug"])}',
                        body_class=f'tv gv-parent{overlay}')


@bp.route('/watch/<channel>/guide/panel')
def watch_guide_panel(channel):
    """The skin's document — self-refreshing, video-free (transparent hole)."""
    ctx = get_context()
    skin = ctx.active_guide_skin()
    if skin is None:
        abort(404)
    guide = fetch_guide(skin.get('window_hours', 3.0))
    if guide is None or not guide['channels']:
        # Parent stays up (video keeps playing); panel tries again shortly.
        return _tv_document(ctx, 'Guide', '<div class="gv-offline"></div>',
                            extra_css_href=f'/guide-skin.css?s={esc(skin["slug"])}',
                            meta_refresh='5', body_class='tv gv-panel-doc')

    refresh = skin.get('refresh')
    refresh = getattr(config, 'ABSOLUTION_GUIDE_REFRESH',
                      os.environ.get('ABSOLUTION_GUIDE_REFRESH', refresh))
    body = skin['render'](ctx, channel, guide)
    return _tv_document(ctx, f'Guide — Channel {channel}', body,
                        extra_css_href=f'/guide-skin.css?s={esc(skin["slug"])}',
                        meta_refresh=refresh, body_class='tv gv-panel-doc',
                        extra_head=skin.get('extra_head', ''))


# --- HLS lane routes (the Safari path) ------------------------------------------------

@bp.route('/hls/<channel>/live.m3u8')
def hls_playlist(channel):
    channels = _channels()
    if channels is None or channel not in channels:
        abort(404)
    ffmpeg = _ffmpeg_path()
    if not ffmpeg:
        abort(503)
    lane = hls.lane_dir(channel, f'{cbd_base_url()}/video/channel/{channel}', ffmpeg)
    if lane is None:
        abort(503)
    return send_from_directory(lane, 'live.m3u8',
                               mimetype='application/vnd.apple.mpegurl',
                               max_age=0)


@bp.route('/hls/<channel>/<segment>')
def hls_segment(channel, segment):
    # Segments are ffmpeg-named seg%05d.ts — accept exactly that shape.
    if not re.fullmatch(r'seg\d{5}\.ts', segment):
        abort(404)
    lane = hls.touch(channel)
    if lane is None:
        abort(404)
    return send_from_directory(lane, segment, mimetype='video/mp2t', max_age=0)


@bp.route('/guide-skin.css')
def guide_skin_css():
    """Serve the named skin's CSS (?s=slug), falling back to the active one.
    Honoring the slug keeps a long-lived parent document self-consistent even
    if the active skin changes underneath it."""
    ctx = get_context()
    requested = request.args.get('s', '')
    skin = ctx.guide_skins.get(requested) or ctx.active_guide_skin()
    if skin is None:
        abort(404)
    return Response(skin.get('css', ''), mimetype='text/css',
                    headers={'Cache-Control': 'no-cache'})


@bp.route('/video/<channel>.mp4')
def video(channel):
    """Per-viewer live remux: MPEG-TS in, fragmented MP4 out, chunked."""
    ffmpeg = _ffmpeg_path()
    if not ffmpeg:
        get_error_manager().send_error_level(
            source="Absolution", operation="video_remux",
            message="ffmpeg was not found",
            details="Checked config.ffmpeg_path and PATH",
            suggestion="Install ffmpeg or fix ffmpeg_path in config.py; you can still "
                       f"watch with VLC at {cbd_base_url()}/video/channel/" + str(channel),
        )
        abort(503)

    channels = _channels()
    if channels is None or channel not in channels:
        abort(404)

    source = f'{cbd_base_url()}/video/channel/{channel}'
    command = [
        ffmpeg, '-hide_banner', '-loglevel', 'error',
        '-i', source,
        '-c', 'copy',
        # The tuner sends ADTS AAC. Wait for its first packet before writing
        # the MP4 header so it includes the decoder's AudioSpecificConfig.
        '-bsf:a', 'aac_adtstoasc',
        '-f', 'mp4', '-movflags', 'frag_keyframe+delay_moov+default_base_moof',
        'pipe:1',
    ]

    stream_headers = {'Cache-Control': 'no-store', 'X-Accel-Buffering': 'no'}
    if request.method == 'HEAD':
        return streaming_head_response(mimetype='video/mp4', headers=stream_headers)

    # ffmpeg honors http_proxy env vars; this is a localhost pull that a
    # system proxy must never intercept — scrub them from the child env.
    child_env = {key: value for key, value in os.environ.items()
                 if key.lower() not in ('http_proxy', 'https_proxy', 'all_proxy')}
    try:
        process = subprocess.Popen(command, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, env=child_env)
    except OSError as exc:
        get_error_manager().send_error_level(
            source="Absolution", operation="video_remux",
            message=f"Could not start ffmpeg for channel {channel}",
            details=str(exc),
            suggestion="Check that ffmpeg_path is executable and system process "
                       f"limits allow a new viewer; VLC fallback: {source}",
        )
        abort(503)

    return Response(_FFmpegStream(process, channel, source), mimetype='video/mp4',
                    headers=stream_headers)
