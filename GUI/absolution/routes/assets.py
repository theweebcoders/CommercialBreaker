"""
Generated-asset routes: the compiled stylesheet, bundled fonts, favicon,
and the theme picker.

/theme.css is compiled from the active theme's token dict on first request
and cached per slug — themes are static for the life of the process.
"""

import hashlib
import os

from API.utils.FontAssets import FONT_DIRECTORY
from API.utils.WebRuntime import (Blueprint, Response, abort, etag_matches,
                                  redirect, request, send_file,
                                  send_from_directory)

import config
from .. import css as css_compiler
from .. import wasm as wasm_builder
from ..context import get_context
from ..html import card, esc, shell, submit_button

bp = Blueprint('assets', __name__)

_css_cache = {}  # slug -> (etag, css_text)


@bp.route('/theme.css')
def theme_css():
    ctx = get_context()
    theme = ctx.active_theme()
    if theme is None:
        abort(404)
    slug = theme['slug']
    if slug not in _css_cache:
        text = css_compiler.compile_theme(theme)
        etag = hashlib.sha1(text.encode('utf-8')).hexdigest()[:16]
        _css_cache[slug] = (etag, text)
    etag, text = _css_cache[slug]
    response_headers = {'ETag': etag, 'Cache-Control': 'no-cache'}
    if etag_matches(request.headers.get('If-None-Match', ''), etag, weak=True):
        return Response(status=304, headers=response_headers)
    return Response(text, mimetype='text/css', headers=response_headers)


@bp.route('/fonts/<path:filename>')
def fonts(filename):
    return send_from_directory(FONT_DIRECTORY, filename)


_boop_wasm = None


@bp.route('/boops.wasm')
def boops_wasm():
    """The boop engine — WebAssembly assembled from Python at first request.
    No .wasm file exists in the repo; the binary is generated source."""
    global _boop_wasm
    if _boop_wasm is None:
        _boop_wasm = wasm_builder.build_boop_module()
    return Response(_boop_wasm, mimetype='application/wasm',
                    headers={'Cache-Control': 'max-age=3600'})


@bp.route('/favicon.ico')
def favicon():
    icon = getattr(config, 'icon_path', None)
    if icon and os.path.isfile(icon):
        return send_file(icon, mimetype='image/x-icon')
    abort(404)


@bp.route('/theme')
def theme_picker():
    ctx = get_context()
    active = ctx.active_theme()
    cards = []
    for slug, theme in sorted(ctx.themes.items(), key=lambda item: item[1].get('era', '')):
        tokens = theme.get('tokens', {})
        swatches = ''.join(
            f'<span style="display: inline-block; width: 34px; height: 34px; '
            f'border: 1px solid var(--border); background: {esc(tokens.get(key, "transparent"))};" '
            f'title="{esc(key)}"></span>'
            for key in ('bg', 'surface', 'accent', 'accent-2', 'fg')
        )
        is_active = active is not None and slug == active['slug']
        state = '<span class="status-chip">ACTIVE</span>' if is_active else ''
        activate = '' if is_active else (
            f'<form action="/theme/set" method="post" style="display: inline;">'
            f'<input type="hidden" name="slug" value="{esc(slug)}">'
            f'{submit_button("Engage", kind="utility")}</form>'
        )
        cards.append(card(
            f'<p>{esc(theme.get("era", ""))}</p>'
            f'<div class="btn-row">{swatches}{state}{activate}</div>',
            title=theme.get('name', slug),
        ))

    skin_note = ''
    if ctx.guide_skins:
        skin_note = card(
            '<p>Guide provider skins are picked on the <a href="/watch">Watch</a> page.</p>'
        )

    body = ''.join(cards) + skin_note
    return shell(ctx, 'Visual Systems', body, subtitle='Era Selection')


@bp.route('/theme/set', methods=['POST'])
def theme_set():
    ctx = get_context()
    slug = request.form.get('slug', '')
    ctx.set_theme(slug)
    return redirect('/theme')
