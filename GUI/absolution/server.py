"""
Absolution server bootstrap.

The project-owned WebRuntime listens on 0.0.0.0:8081 (the port the old REMI
interface owned), threaded so the forever-frame streams each hold their own
worker. Opens the browser on launch like the old interface did — unless we're
in Docker.
"""

import os
import threading
import time
import webbrowser

from API.utils.WebRuntime import HTTPException, WebApplication, redirect, request, session

import config
from API.utils.ErrorManager import get_error_manager
from .context import get_context
from .html import PANIC_PARAM
from .routes import register_routes

_PANIC_WINDOW_SECONDS = 2.0
_PANIC_CLICKS = 5


def _track_panic():
    """The hidden panic gesture, server-side: every page title links to
    ?sara=1; five clicks inside a rolling two-second window jumps to the
    S.A.R.A. diagnostics deck. Slower clicking just strips the parameter."""
    if request.method != 'GET' or PANIC_PARAM not in request.args:
        return None
    now = time.time()
    clicks = [t for t in session.get('_panic', []) if now - t < _PANIC_WINDOW_SECONDS]
    clicks.append(now)
    if len(clicks) >= _PANIC_CLICKS:
        session['_panic'] = []
        return redirect('/page/8')
    session['_panic'] = clicks
    return redirect(request.path)


def create_app():
    app = WebApplication('absolution')
    app.secret_key = os.urandom(24)
    app.before_request(_track_panic)

    @app.after_request
    def no_store(response):
        if response.mimetype == 'text/html' and 'Cache-Control' not in response.headers:
            response.headers['Cache-Control'] = 'no-store'
        return response

    @app.errorhandler(Exception)
    def unhandled(exc):
        # Every failure teaches: route it through ErrorManager so it reaches
        # the stream bar and history, then render a minimal themed apology
        # (deliberately shell-free — the shell itself may be what broke).
        if isinstance(exc, HTTPException):
            return exc
        get_error_manager().send_critical(
            source="Absolution",
            operation=f"{request.method} {request.path}",
            message="Unhandled error while rendering the interface",
            details=str(exc),
            suggestion="Check S.A.R.A. diagnostics (/page/8) and the error history",
        )
        return (
            '<!DOCTYPE html><html><head><meta charset="UTF-8">'
            '<title>Absolution — Fault</title>'
            '<link rel="stylesheet" href="/theme.css"></head>'
            '<body><div class="shell"><h1 class="page-title">Systems Fault</h1>'
            '<div class="card"><p>S.A.R.A. caught an unhandled fault while '
            'rendering this deck. Technical details were recorded in the error history.</p>'
            '<p><a href="/page/8">Open diagnostics</a> &middot; '
            '<a href="/page/1">Return to the bridge</a></p></div></div>'
            '</body></html>',
            500,
        )

    register_routes(app)
    return app


def _in_docker():
    try:
        from API.utils.FlagManager import FlagManager
        return bool(getattr(FlagManager, 'docker', False))
    except Exception:
        return False


def run():
    host = getattr(config, 'ABSOLUTION_HOST', os.environ.get('ABSOLUTION_HOST', '0.0.0.0'))
    port = int(getattr(config, 'ABSOLUTION_PORT', os.environ.get('ABSOLUTION_PORT', 8081)))

    get_context()  # warm the LogicController + broker threads before serving
    app = create_app()

    import atexit
    from . import hls
    atexit.register(hls.shutdown)  # no orphaned ffmpeg lanes on exit

    if not _in_docker():
        threading.Timer(1.5, lambda: webbrowser.open(f'http://127.0.0.1:{port}')).start()

    app.run(host=host, port=port, threaded=True, debug=False, use_reloader=False)
