"""
HTML builders for Absolution — WebUI.py-style generated markup, centralized.

Every page is assembled from these helpers so structure and behavior stay
consistent and the purity rule stays enforced in one place: nothing here
may ever emit a <script> tag. Live behavior belongs to the stream iframes
(routes/streams.py), forms, meta-refresh, and CSS.
"""

from html import escape

from .wasm import GHOST_BUSTER as _GHOST_BUSTER

# Query parameter the hidden panic gesture rides on. The page title links to
# `?{PANIC_PARAM}=1`; server.py's before_request hook counts the clicks.
PANIC_PARAM = 'sara'


def esc(value):
    return escape(str(value), quote=True)


# --- page flow ------------------------------------------------------------------
# Mirrors the old Absolution page_flow: combreakdirect skips Plex (2/3) and has
# no Page7 (infinite channels auto-extend; no manual continuation step).

PAGES = {
    1: "Choose Your Platform",
    2: "Login to Plex",
    3: "Enter Your Details",
    4: "Prepare Your Content",
    5: "Commercial Breaker",
    6: "Create Your Toonami Channel",
    7: "Let's Make Another Channel",
    8: "S.A.R.A. Diagnostics",
}

# The old interface's flavor lines — brand copy, ported verbatim.
SUBTITLES = {
    1: "Welcome to the Absolution",
    2: "Secure Docking",
    3: "A Little Detour",
    4: "Intruder Alert",
    5: "Toonami Will Be Right Back",
    6: "All Aboard the Absolution",
    7: "Toonami's Back Bitches",
    8: "System Status",
}


def flow_for(platform_type):
    """Ordered wizard step list for the active platform."""
    if platform_type == 'combreakdirect':
        return [1, 4, 5, 6]
    return [1, 2, 3, 4, 5, 6, 7]


def next_page(platform_type, current):
    flow = flow_for(platform_type)
    if current in flow:
        index = flow.index(current)
        if index + 1 < len(flow):
            return flow[index + 1]
    return None


def prev_page(platform_type, current):
    flow = flow_for(platform_type)
    if current in flow:
        index = flow.index(current)
        if index > 0:
            return flow[index - 1]
    return None


# --- components -------------------------------------------------------------------

def card(body, title=None):
    heading = f'<h2 class="section-title">{esc(title)}</h2>' if title else ''
    return f'<div class="card">{heading}{body}</div>'


def link_button(label, href, kind=''):
    return f'<a class="btn {kind}" href="{esc(href)}">{esc(label)}</a>'


def submit_button(label, kind='primary', name=None, value=None):
    name_attr = f' name="{esc(name)}" value="{esc(value)}"' if name else ''
    return f'<button class="btn {kind}" type="submit"{name_attr}>{esc(label)}</button>'


def form(action, body, method='post'):
    return f'<form action="{esc(action)}" method="{esc(method)}">{body}</form>'


def text_field(name, label, value='', placeholder='', password=False):
    kind = 'password' if password else 'text'
    return (
        f'<label class="field-label" for="{esc(name)}">{esc(label)}</label>'
        f'<input type="{kind}" id="{esc(name)}" name="{esc(name)}" '
        f'value="{esc(value)}" placeholder="{esc(placeholder)}">'
    )


def select_field(name, label, options, selected=None):
    rendered = ''.join(
        f'<option value="{esc(option)}"{" selected" if option == selected else ""}>{esc(option)}</option>'
        for option in options
    )
    return (
        f'<label class="field-label" for="{esc(name)}">{esc(label)}</label>'
        f'<select id="{esc(name)}" name="{esc(name)}">{rendered}</select>'
    )


def checkbox(name, label, checked=False, value='on'):
    checked_attr = ' checked' if checked else ''
    return (
        f'<div class="check-row"><input type="checkbox" id="{esc(name)}" '
        f'name="{esc(name)}" value="{esc(value)}"{checked_attr}>'
        f'<label for="{esc(name)}">{esc(label)}</label></div>'
    )


def radio_row(name, options, selected=None):
    parts = []
    for value, label in options:
        checked = ' checked' if value == selected else ''
        parts.append(
            f'<span><input type="radio" id="{esc(name)}_{esc(value)}" name="{esc(name)}" '
            f'value="{esc(value)}"{checked} required> '
            f'<label for="{esc(name)}_{esc(value)}">{esc(label)}</label></span>'
        )
    return f'<div class="radio-row">{"".join(parts)}</div>'


def check_grid(name, items, checked_items=()):
    checked_set = set(checked_items)
    rows = []
    for index, item in enumerate(items):
        checked_attr = ' checked' if item in checked_set else ''
        row_id = f'{name}_{index}'
        rows.append(
            f'<div class="check-row"><input type="checkbox" id="{row_id}" '
            f'name="{esc(name)}" value="{esc(item)}"{checked_attr}>'
            f'<label for="{row_id}">{esc(item)}</label></div>'
        )
    return f'<div class="check-grid">{"".join(rows)}</div>'


# --- shell -----------------------------------------------------------------------

def _nav(ctx, page_id, locked):
    platform_type = ctx.platform_type()
    flow = flow_for(platform_type)
    steps = []
    for step in flow:
        classes = ['nav-step']
        if page_id is not None and page_id in flow:
            if step == page_id:
                classes.append('active')
            elif flow.index(step) < flow.index(page_id):
                classes.append('done')
        title = esc(PAGES.get(step, ''))
        steps.append(f'<span class="{" ".join(classes)}" title="{title}"></span>')

    lock_class = ' locked' if locked else ''
    back = prev_page(platform_type, page_id) if page_id else None
    back_link = (
        f'<a class="nav-link{lock_class}" href="/page/{back}">&laquo; Back</a>'
        if back else '<span class="nav-link locked">&laquo; Back</span>'
    )
    return (
        '<div class="navbar">'
        f'{back_link}'
        f'<span class="nav-steps">{"".join(steps)}</span>'
        f'<a class="nav-link{lock_class}" href="/watch">Watch</a>'
        f'<a class="nav-link{lock_class}" href="/theme">Theme</a>'
        '</div>'
    )


def _hit_counter(ctx):
    """Era pageview odometer — rendered only when the active theme asks
    (wants_hit_counter). The count is real and lives in app_data."""
    try:
        count = int(ctx.logic._get_data('hit_counter') or 0) + 1
    except (TypeError, ValueError):
        count = 1  # corrupt value: reset — and persist the reset below
    ctx.logic._set_data('hit_counter', str(count))
    digits = ''.join(f'<span class="odo">{d}</span>' for d in f'{count:06d}')
    return (f'<div class="hit-counter"><span>YOU ARE VISITOR</span>'
            f'{digits}<span>SINCE 2001</span></div>')


def shell(ctx, title, body, page_id=None, subtitle=None, meta_refresh=None,
          show_dock=True, show_nav=True, extra_head=''):
    """Full HTML document. The title is the hidden panic surface: it links to
    the current page with ?sara=1; server-side click tracking in the app's
    before_request hook turns 5 clicks in 2 seconds into a jump to Page 8."""
    theme = ctx.active_theme()
    locked = ctx.state.running
    refresh = f'<meta http-equiv="refresh" content="{esc(meta_refresh)}">' if meta_refresh else ''
    nav = _nav(ctx, page_id, locked) if show_nav else ''
    subtitle_html = f'<div class="page-subtitle">{esc(subtitle)}</div>' if subtitle else ''
    counter_html = _hit_counter(ctx) if theme and theme.get('wants_hit_counter') else ''
    dock = ''
    if show_dock:
        dock = (
            '<div class="stream-dock">'
            '<iframe class="error-frame" src="/stream/errors" title="errors"></iframe>'
            '<iframe class="status-frame" src="/stream/status" title="status"></iframe>'
            '</div>'
        )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{refresh}
<title>{esc(title)} — Absolution</title>
<link rel="icon" href="/favicon.ico">
<link rel="stylesheet" href="/theme.css?t={esc(theme['slug'])}">
{_GHOST_BUSTER}
{extra_head}
</head>
<body>
<div class="shell">
{nav}
<h1 class="page-title"><a href="?{PANIC_PARAM}=1">{esc(title)}</a></h1>
{subtitle_html}
{body}
{counter_html}
</div>
{dock}
</body>
</html>"""
