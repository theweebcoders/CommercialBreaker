"""
The mid-pipeline prompt bridge, browser side.

LogicController.prepare_content() blocks its worker thread on callbacks
that must return the user's answer. PromptRegistry (context.py) parks each
callback on an Event; these routes are the other half:

  /prompt-wait        meta-refreshes until a prompt exists (S.A.R.A. is
                      still cataloguing), then renders the form for its kind
  /api/prompt/<id>    delivers the answer and wakes the worker

Kinds: 'shows' (checklist of show names) and 'chain_choice' (two rendered
lineups side by side — keep every connection vs. play every show).

All state is server-side, so reloading mid-prompt just re-renders the
same form, and a second tab's late POST is a harmless no-op.
"""

from API.utils.WebRuntime import Blueprint, redirect, request

from API.utils.ErrorManager import get_error_manager
from ..context import get_context
from ..html import card, check_grid, esc, form, link_button, shell, submit_button
from ..svg import sara_head

bp = Blueprint('prompts', __name__)


def _standby(ctx):
    body = (
        f'<div class="sara-stage validating">{sara_head()}</div>'
        + card(
            '<p style="text-align: center;">S.A.R.A. is cataloguing your library. '
            'The show manifest will appear here the moment scanning completes.</p>',
            title='Stand By',
        )
    )
    return shell(ctx, 'Prepare Your Content', body, page_id=4,
                 subtitle='Intruder Alert', meta_refresh='2')


def _render_shows(ctx, prompt_id, shows):
    select_all = request.args.get('all', '1') != '0'
    checked = shows if select_all else ()
    toggle = (
        link_button('Deselect All', '/prompt-wait?all=0', kind='utility')
        if select_all else
        link_button('Select All', '/prompt-wait?all=1', kind='utility')
    )
    selection_form = form(
        f'/api/prompt/{esc(prompt_id)}',
        check_grid('shows', shows, checked_items=checked)
        + '<div class="btn-row">'
        + submit_button('Confirm Selection')
        + submit_button('Cancel', kind='danger', name='cancel', value='1')
        + '</div>',
    )
    body = (
        f'<div class="sara-stage">{sara_head()}</div>'
        + card(
            f'<p>S.A.R.A. found <b>{len(shows)}</b> shows aboard. Choose which ones '
            'join the lineup — unchecked shows are left out of the channel.</p>'
            f'<div class="btn-row">{toggle}</div>'
            f'{selection_form}',
            title='Show Manifest',
        )
    )
    return shell(ctx, 'Prepare Your Content', body, page_id=4, subtitle='Intruder Alert')


def _choice_column(prompt_id, title, window, button_label, choice, excluded=None):
    """One column: the bump rows around the seam, then the shows as they play."""
    items = []
    for i, row in enumerate(window['rows']):
        cls = ' class="seam"' if window['seam'] == i else ''
        items.append(f'<li{cls}>{esc(row["text"])}</li>')
    played = ' &rsaquo; '.join(f'<b>{esc(show)}</b>' for show in window['played'])
    extra = ''
    if excluded:
        extra = f'<p class="excluded">{esc(", ".join(excluded))} won\'t play</p>'
    body = (
        f'<h3>{esc(title)}</h3>'
        f'<ol>{"".join(items)}</ol>'
        f'<p class="played">{played}</p>'
        f'{extra}'
        + form(f'/api/prompt/{esc(prompt_id)}',
               f'<input type="hidden" name="choice" value="{choice}">'
               f'<div class="btn-row">{submit_button(button_label)}</div>')
    )
    return f'<div class="choice-col">{body}</div>'


def _render_chain_choice(ctx, prompt_id, preview):
    columns = (
        '<div class="choice-columns">'
        + _choice_column(prompt_id, 'Keep every connection', preview['keep'],
                         'Keep every connection', 'keep', excluded=preview['excluded_shows'])
        + _choice_column(prompt_id, 'Play every show', preview['play_all'],
                         'Play every show', 'play_all')
        + '</div>'
    )
    body = f'<div class="sara-stage">{sara_head()}</div>' + card(columns, title='Bump Chain')
    return shell(ctx, 'Prepare Your Content', body, page_id=4, subtitle='Intruder Alert')


@bp.route('/prompt-wait')
def prompt_wait():
    ctx = get_context()
    pending = ctx.prompts.pending()
    if pending is None:
        if ctx.state.running:
            return _standby(ctx)
        return redirect('/page/4')
    prompt_id, kind, payload = pending
    if kind == 'chain_choice':
        return _render_chain_choice(ctx, prompt_id, payload)
    return _render_shows(ctx, prompt_id, payload)


@bp.route('/api/prompt/<prompt_id>', methods=['POST'])
def prompt_reply(prompt_id):
    ctx = get_context()
    pending = ctx.prompts.pending()
    kind = pending[1] if pending and pending[0] == prompt_id else None

    if kind == 'chain_choice':
        choice = request.form.get('choice', '')
        if choice not in ('keep', 'play_all'):
            return redirect('/prompt-wait')
        result = choice == 'play_all'
        stale_op = 'chain_choice'
    else:
        cancelled = request.form.get('cancel') == '1'
        result = [] if cancelled else request.form.getlist('shows')
        if not cancelled and not result:
            get_error_manager().send_warning(
                source="Absolution", operation="show_selection",
                message="No shows selected",
                suggestion="Check at least one show, or use Cancel to abort",
            )
            return redirect('/prompt-wait')
        stale_op = 'show_selection'

    if not ctx.prompts.resolve(prompt_id, result):
        get_error_manager().send_warning(
            source="Absolution", operation=stale_op,
            message="This prompt was already answered",
            details="The prompt is stale (another tab answered it, or it timed out)",
            suggestion="The pipeline is already continuing — nothing to do",
        )
    # A second prompt may follow the first (shows, then chain choice).
    return redirect('/prompt-wait')
