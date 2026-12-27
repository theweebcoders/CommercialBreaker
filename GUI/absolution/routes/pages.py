"""
Wizard pages 1-8. One builder per page, rendered server-side from current
LogicController state so reloads and back-navigation are always safe.

Interaction pattern (Page 1 is the exemplar):
  - transient UI state (like "which platform is highlighted") travels as GET
    query params and re-renders the page — nothing persists until Continue
  - Continue and every action are plain form POSTs to routes/actions.py
  - live feedback arrives via the stream bars, never inline

Placeholder builders mark pages not yet ported from the old REMI UI.
"""

from API.utils.WebRuntime import Blueprint, abort, redirect, request

import config
from ..context import get_context
from ..guide import cbd_base_url, fetch_status
from ..html import (PAGES, SUBTITLES, card, check_grid, checkbox, esc, form,
                    link_button, next_page, radio_row, select_field, shell,
                    submit_button, text_field)

bp = Blueprint('pages', __name__)


@bp.route('/')
def home():
    return redirect('/page/1')


def _advanced_panel():
    """Floating 'Advanced' network override — a pure-HTML <details> disclosure."""
    network = getattr(config, 'network', 'Toonami')
    return f"""
<details class="advanced">
  <summary>Advanced</summary>
  <div class="advanced-body">
    <h2 class="section-title">Advanced Settings</h2>
    {text_field('network', "Network (e.g., 'Toonami', 'Cartoon Network')", value=network)}
    <div class="btn-row">
      {form('/api/network/validate', submit_button('Validate', kind='utility'))}
      {form('/api/network/apply', submit_button('Apply &amp; Restart', kind='warning'))}
      {form('/api/network/reset', submit_button('Reset', kind='utility'))}
    </div>
    <p class="mono">A full restart is required for UI text and database to reflect the new network.</p>
  </div>
</details>"""


# --- Page 1: Choose Your Platform ---------------------------------------------------

def page1(ctx, page_id):
    stored_platform = ctx.platform_type() or 'dizquetv'
    platform = request.args.get('platform', stored_platform)
    if platform not in ('dizquetv', 'tunarr', 'combreakdirect'):
        platform = stored_platform

    stored_url = ctx.logic._get_data('platform_url') or ''
    cbdirect_url = cbd_base_url()

    def picker(value, label):
        kind = 'primary' if platform == value else ''
        return link_button(label, f'/page/1?platform={value}', kind=kind)

    picker_row = (
        '<div class="btn-row" style="justify-content: center;">'
        f'{picker("dizquetv", "DizqueTV")}'
        f'{picker("tunarr", "Tunarr")}'
        f'{picker("combreakdirect", "ComBreakDirect")}'
        '</div>'
    )

    if platform == 'combreakdirect':
        url_block = (
            f'<label class="field-label">Platform URL</label>'
            f'<input type="text" value="{esc(cbdirect_url)}" readonly>'
            f'<input type="hidden" name="platform_url" value="{esc(cbdirect_url)}">'
        )
    else:
        placeholder = 'http://localhost:17685' if platform == 'dizquetv' else 'http://localhost:8000'
        value = stored_url if stored_url and not stored_url.startswith(cbdirect_url) else ''
        url_block = text_field('platform_url', 'Platform URL', value=value,
                               placeholder=f'e.g., {placeholder}')

    stored_mode = ctx.logic._get_data('bump_chain_mode')
    if stored_mode not in ('open', 'loop') or ctx.platform_type() != platform:
        stored_mode = ctx.logic.default_bump_chain_mode(platform)
    chain_block = (
        '<label class="field-label">Bump chain</label>'
        + radio_row('bump_chain_mode', [
            ('loop', 'Loop — bumps repeat, every announcement leads into the next'),
            ('open', 'Open — each bump once, as few broken connections as possible'),
        ], selected=stored_mode)
    )

    continue_form = form(
        '/api/continue/1',
        f'<input type="hidden" name="platform" value="{platform}">'
        f'{url_block}'
        f'{chain_block}'
        f'<div class="btn-row" style="justify-content: center;">{submit_button("Continue")}</div>',
    )

    body = card(
        '<p style="text-align: center;">Pick where Commercial Breaker should manage your '
        'channel before moving on to Plex setup.</p>'
        f'{picker_row}',
        title='Broadcast Platform',
    )
    body += card(continue_form)

    from API.utils.FlagManager import FlagManager
    if platform == 'combreakdirect' and not getattr(FlagManager, 'docker', False):
        # Live truth from the server itself (TTL-cached), not a local flag
        # that would keep reading "running" after a crash.
        if fetch_status() is not None:
            cbd_inner = (
                '<p><span class="status-chip">&#10003; SERVER RUNNING</span></p>'
                f'<p>Server running at <span class="mono">{esc(cbdirect_url)}</span>. You can close this '
                'browser tab, but keep the Python process running to keep streaming.</p>'
            )
        else:
            cbd_inner = form('/api/cbd/start', submit_button('Start ComBreakDirect Server', kind='warning'))
            cbd_inner += ('<p>ComBreakDirect needs to stay running to stream your channel. '
                          'Keep Absolution open in your browser.</p>')
        body += card(cbd_inner, title='ComBreakDirect Server')

    body += _advanced_panel()
    return body


# --- Pages 2-7 ----------------------------------------------------------------------

def _stored(ctx, key, default=''):
    value = ctx.logic._get_data(key)
    return default if value is None else value


def page2(ctx, page_id):
    platform = ctx.platform_type() or 'dizquetv'
    pretty = {'dizquetv': 'DizqueTV', 'tunarr': 'Tunarr',
              'combreakdirect': 'ComBreakDirect'}.get(platform, platform.title())
    platform_url = _stored(ctx, 'platform_url')
    body = card(f'<p>Platform: {esc(pretty)}</p><p>Platform URL: {esc(platform_url)}</p>')
    body += card(
        '<p>Login with Plex</p>'
        + form('/api/plex/login', submit_button('Login with Plex')),
        title='Login with Plex')
    refresh = None
    if ctx.state.auth_url and not ctx.state.plex_servers:
        body += card(
            f'<p><a href="{esc(ctx.state.auth_url)}">open this link to authorize</a></p>'
            + form('/api/plex/open-auth', submit_button('Open auth page', kind='utility')))
        refresh = '2'
    if ctx.state.plex_servers:
        body += card(form('/api/plex/server',
                          select_field('server', 'Select a Plex Server',
                                       ['Choose a server'] + ctx.state.plex_servers)
                          + '<div class="btn-row">' + submit_button('Select Server') + '</div>'))
        if not ctx.state.plex_libraries:
            refresh = '2'
    if ctx.state.plex_libraries:
        libraries = ctx.state.plex_libraries
        body += card(form('/api/continue/2',
            select_field('anime_library', 'Select your Anime Library', ['Choose a library'] + libraries)
            + select_field('toonami_library', f'Select your {config.network} Library',
                           [f'Choose a {config.network} library'] + libraries)
            + '<div class="btn-row">' + submit_button('Continue') + '</div>'))
    if platform != 'combreakdirect':
        body += '<div class="btn-row">' + link_button('Skip', '/page/3') + '</div>'
    return body, refresh


def page3(ctx, page_id):
    platform = ctx.platform_type() or 'dizquetv'
    body = form('/api/continue/3',
        text_field('plex_url', 'Plex URL:', _stored(ctx, 'plex_url'), 'e.g., http://localhost:32400')
        + text_field('plex_token', 'Plex Token:', _stored(ctx, 'plex_token'),
                     'e.g., xxxxxxxxxxxxxx', password=True)
        + text_field('anime_library', 'Plex Anime Library:', _stored(ctx, 'selected_anime_library'), 'e.g., Anime')
        + text_field('toonami_library', f'Plex {config.network} Library:',
                     _stored(ctx, 'selected_toonami_library'), f'e.g., {config.network}')
        + f'<p>Platform URL: {esc(_stored(ctx, "platform_url"))}</p>'
        + '<div class="btn-row">' + submit_button('Continue') + '</div>')
    return card(body)


def page4(ctx, page_id):
    body = card('<p>Prepare my shows and bumps to be cut</p>'
                + form('/api/prepare/content', submit_button('Prepare Content')))
    if ctx.platform_type() != 'combreakdirect':
        body += card('<p>Get Plex Timestamps</p>'
                     + form('/api/plex/timestamps', submit_button('Get Plex Timestamps')))
    if ctx.platform_type() != 'combreakdirect' and not ctx.state.cutless:
        body += card(form('/api/filtered/process',
            '<p>Process Filtered Shows</p>'
            + radio_row('filter_mode', [('move_files', 'Move Files (Legacy)'),
                                        ('prepopulate', 'Prepopulate Selection')], 'move_files')
            + '<div class="btn-row">' + submit_button('Process Filtered Shows') + '</div>'))
    body += '<div class="btn-row">' + form('/api/continue/4', submit_button('Continue')) + '</div>'
    return body


def page5(ctx, page_id):
    platform = ctx.platform_type()
    forced_cutless = platform == 'combreakdirect'
    cutless_available = ctx.state.cutless and not forced_cutless
    # Cutless is a render-time mode, not just a submit-time flag: the old UI
    # hid Detect/Cut and Destructive while cutless was on, making the
    # detection-less "Cut" state unreachable. The toggle is a GET link so the
    # interlock re-renders with zero JS.
    cutless_on = forced_cutless or (cutless_available and request.args.get('cutless') == '1')

    working = _stored(ctx, 'working_folder')
    input_path = f'{working}/toonami_filtered'
    output_path = f'{working}/cut'
    file_mode = bool(ctx.state.filtered_files) or forced_cutless
    fields = ''
    if file_mode:
        fields += '<p>Selected Files:</p>' + check_grid('selected_files', ctx.state.filtered_files,
                                                       ctx.state.filtered_files)
    else:
        fields += text_field('input_path', 'Input directory:', input_path, input_path)
    fields += text_field('output_path', 'Output directory:', output_path, output_path)

    controls = ''
    if not cutless_on:
        controls += checkbox('destructive_mode', 'Destructive Mode')
    controls += checkbox('fast_mode', 'Fast Mode') + checkbox('low_power_mode', 'Low Power Mode')
    if forced_cutless:
        controls += ('<p>Cutless Mode <b>(Required for ComBreakDirect)</b></p>'
                     '<input type="hidden" name="cutless_mode" value="on">')
    elif cutless_available:
        toggle_label = 'Cutless Mode: ON' if cutless_on else 'Cutless Mode: OFF'
        toggle_target = '/page/5' if cutless_on else '/page/5?cutless=1'
        controls += ('<div class="btn-row">'
                     + link_button(toggle_label, toggle_target,
                                   kind='primary' if cutless_on else 'utility')
                     + '</div>')
        if cutless_on:
            controls += '<input type="hidden" name="cutless_mode" value="on">'

    if cutless_on:
        actions = submit_button('Create Cutless Data', name='action', value='cutless')
    else:
        actions = submit_button('Detect', name='action', value='detect')
        actions += submit_button('Cut', name='action', value='cut')
    actions += submit_button('Delete', name='action', value='delete')

    body = card(form('/api/combreak', fields + controls + '<p>Commercial Breaker</p>'
                     + '<p>Progress:</p><iframe class="progress-frame" src="/stream/progress" title="progress"></iframe>'
                     + f'<div class="btn-row">{actions}</div>'))
    body += '<div class="btn-row">' + form('/api/continue/5', submit_button('Continue')) + '</div>'

    # The prepopulated file list is filled by move_filtered's background
    # thread; if we arrived before it finished, poll until the grid can
    # render (the old REMI page recovered via a live broker subscription).
    refresh = None
    if not ctx.state.filtered_files and ctx.state.running and (
            forced_cutless or (ctx.state.current_operation or '') == 'move_filtered'):
        refresh = '3'
    return body, refresh


_VERSIONS = ['Select a Toonami Version', 'OG', '2', '3', 'Mixed',
             'Uncut OG', 'Uncut 2', 'Uncut 3', 'Uncut Mixed']


def _channel_fields(ctx, continuation=False):
    fields = select_field('toonami_version', 'What Toonami Version are you making today?', _VERSIONS)
    fields += text_field('channel_number', 'What channel number do you want to use?',
                         _stored(ctx, 'channel_number'), 'e.g., 60')
    fields += text_field('flex_duration',
        'Enter your Flex duration Minutes:Seconds (How long should a commercial break be)',
        _stored(ctx, 'flex_duration'), 'e.g., 04:20')
    if continuation:
        fields += checkbox('start_from_last_episode', 'Start from last episode?')
    return fields


def page6(ctx, page_id):
    platform = ctx.platform_type()
    create_label = ('Create Toonami Channel with Flex' if platform == 'tunarr' else
                    'Create ComBreakDirect Channel' if platform == 'combreakdirect' else
                    'Create Toonami Channel')
    fields = _channel_fields(ctx)
    body = card(fields + '<p>Prepare Cut Anime for Lineup</p>'
                + form('/api/channel/prepare-cut', submit_button('Prepare Cut Anime for Lineup'))
                + '<p>Add Special Bumps to Sheet</p>'
                + form('/api/channel/special-bumps', submit_button('Add Special Bumps to Sheet')))
    if platform != 'combreakdirect':
        body += card('<p>Prepare Plex</p>' + form('/api/channel/prepare-plex', submit_button('Prepare Plex')))
    body += card(form('/api/channel/create', fields + '<p>Create Toonami Channel</p>'
                      + submit_button(create_label)))
    if platform == 'dizquetv':
        body += card(form('/api/channel/flex', fields + '<p>Add Flex</p>' + submit_button('Add Flex')))
    if platform == 'combreakdirect':
        body += card(
            '<p>This channel will extend automatically and never end.</p>'
            '<div class="btn-row">'
            + link_button('Watch It Live', '/watch', kind='primary')
            + '</div>',
            title='Broadcast',
        )
    else:
        body += '<div class="btn-row">' + form('/api/continue/6', submit_button('Continue')) + '</div>'
    return body


def page7(ctx, page_id):
    fields = _channel_fields(ctx, continuation=True)
    platform = ctx.platform_type()
    create_label = 'Create Toonami Channel with Flex' if platform == 'tunarr' else 'Create Toonami Channel'
    body = card(form('/api/channel/prepare-cont', fields + '<p>Prepare Toonami Channel</p>'
                     + submit_button('Prepare Toonami Channel')))
    body += card(form('/api/channel/create-cont', fields + '<p>Create Toonami Channel</p>'
                      + submit_button(create_label)))
    if platform == 'dizquetv':
        body += card(form('/api/channel/flex', fields + '<p>Add Flex</p>' + submit_button('Add Flex')))
    return body


# --- placeholders until each page is ported -----------------------------------------

def _placeholder(ctx, page_id):
    upcoming = next_page(ctx.platform_type(), page_id)
    onward = link_button('Continue', f'/page/{upcoming}') if upcoming else ''
    return card(
        f'<p>Deck {page_id} is being refit. The old bridge consoles are being '
        'replaced with the new holographic systems.</p>'
        f'<div class="btn-row">{onward}</div>',
        title='Refit In Progress',
    )


_BUILDERS = {page_id: _placeholder for page_id in PAGES}
_BUILDERS[1] = page1
_BUILDERS.update({2: page2, 3: page3, 4: page4, 5: page5, 6: page6, 7: page7})


def register_builder(page_id, builder):
    """Let other route modules own a page (diagnostics owns 8, etc.)."""
    _BUILDERS[page_id] = builder


@bp.route('/page/<int:page_id>')
def page(page_id):
    ctx = get_context()
    if page_id not in PAGES:
        abort(404)
    builder = _BUILDERS[page_id]
    built = builder(ctx, page_id)
    if isinstance(built, tuple):
        body, meta_refresh = built
    else:
        body, meta_refresh = built, None
    return shell(ctx, PAGES[page_id], body,
                 page_id=page_id if page_id != 8 else None,
                 subtitle=SUBTITLES.get(page_id), meta_refresh=meta_refresh)
