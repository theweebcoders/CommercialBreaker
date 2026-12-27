"""
Forever-frame push streams — live updates with zero JavaScript.

Each endpoint is a chunked HTML document that never finishes loading.
Every broker message pushes a fixed-position <div class="push"> that
paints over the previous one (Netscape-era server push, the real thing).
Pages embed these as small iframes docked at the bottom of the shell.

One scaffold (_forever_frame) owns the lifecycle for every stream: one
broker queue per open iframe, a heartbeat comment to keep the pipe warm,
and unsubscribe in finally so queues never leak when a tab goes away.
Endpoints only supply their initial paint and per-message renderer.
"""

import queue

from API.utils.WebRuntime import Blueprint, Response

from API.utils.MessageBroker import get_message_broker
from ..context import get_context
from ..html import esc
from ..svg import clyde

bp = Blueprint('streams', __name__)

_HEARTBEAT_SECONDS = 15

# Browsers hold small documents back from progressive rendering; ~1KB of
# padding convinces every engine to paint pushes as they arrive.
_PADDING = '<!-- ' + ('absolution-stream ' * 56) + '-->'


def _stream_head(theme_slug):
    return (
        '<!DOCTYPE html><html><head><meta charset="UTF-8">'
        f'<link rel="stylesheet" href="/theme.css?t={esc(theme_slug)}">'
        '</head><body class="stream">'
        f'{_PADDING}\n'
    )


def _forever_frame(channels, initial, on_message):
    """Build the streaming response. `initial` returns the first push;
    `on_message(channel, message)` returns a push chunk or None to skip."""
    ctx = get_context()
    theme_slug = ctx.active_theme()['slug']
    broker = get_message_broker()

    def generate():
        channel_queue = broker.subscribe(list(channels))
        try:
            yield _stream_head(theme_slug)
            yield initial()
            while True:
                try:
                    channel, message = channel_queue.get(timeout=_HEARTBEAT_SECONDS)
                except queue.Empty:
                    yield '<!-- ping -->\n'
                    continue
                pushed = on_message(channel, message)
                if pushed:
                    yield pushed
        finally:
            broker.unsubscribe(channel_queue)

    return Response(
        generate(),
        mimetype='text/html',
        headers={
            'Cache-Control': 'no-cache, no-store',
            'X-Accel-Buffering': 'no',
        },
    )


# --- status ------------------------------------------------------------------------

def _status_push(text, running, operation=None):
    working = ' working' if running else ''
    clyde_html = f'<span class="clyde-dock">{clyde()}</span>' if running else ''
    op_html = f'<span class="detail">{esc(operation)}</span>' if running and operation else ''
    return (
        f'<div class="push{working}">{clyde_html}'
        f'<span class="tag">Status</span>'
        f'<span>{esc(text)}</span>{op_html}</div>\n'
    )


@bp.route('/stream/status')
def stream_status():
    ctx = get_context()

    def on_message(channel, message):
        if channel == 'status_updates':
            return _status_push(str(message), ctx.state.running,
                                ctx.state.current_operation)
        if channel == 'operation_state' and isinstance(message, dict):
            return _status_push(ctx.state.last_status,
                                bool(message.get('running')),
                                message.get('operation'))
        return None

    return _forever_frame(
        ['status_updates', 'operation_state'],
        lambda: _status_push(ctx.state.last_status, ctx.state.running,
                             ctx.state.current_operation),
        on_message,
    )


# --- errors ------------------------------------------------------------------------

_ERROR_IDLE = ('<div class="push"><span class="tag">S.A.R.A.</span>'
               '<span class="detail">No anomalies detected.</span></div>\n')


def _error_push(error):
    level = str(error.get('level', 'ERROR')).upper()
    source = error.get('source', '')
    message = error.get('message', '')
    suggestion = error.get('suggestion') or error.get('details') or ''
    return (
        f'<div class="push err-{esc(level)}">'
        f'<span class="tag">{esc(level)}</span>'
        f'<span>{esc(source)}: {esc(message)}</span>'
        f'<span class="detail">{esc(suggestion)}</span></div>\n'
    )


@bp.route('/stream/errors')
def stream_errors():
    def on_message(channel, message):
        if not isinstance(message, dict):
            return None
        if message.get('action') == 'clear':
            return _ERROR_IDLE
        return _error_push(message)

    return _forever_frame(['error_messages'], lambda: _ERROR_IDLE, on_message)


# --- progress ----------------------------------------------------------------------

def _progress_push(percent, label=''):
    try:
        percent = max(0.0, min(100.0, float(percent)))
    except (TypeError, ValueError):
        return None
    return (
        '<div class="push">'
        f'<span class="tag">Progress</span>'
        f'<span class="progress-track"><span class="progress-fill" '
        f'style="width: {percent:.1f}%; display: block;"></span></span>'
        f'<span class="detail">{esc(label) if label else f"{percent:.0f}%"}</span>'
        '</div>\n'
    )


@bp.route('/stream/progress')
def stream_progress():
    """Progress bar frame for long detection/cut runs (progress_updates channel).

    Messages may be a number 0-100 or a dict {'percent': n, 'label': str}.
    """
    def on_message(channel, message):
        if isinstance(message, dict):
            return _progress_push(message.get('percent', 0), message.get('label', ''))
        return _progress_push(message)

    return _forever_frame(['progress_updates'], lambda: _progress_push(0), on_message)
