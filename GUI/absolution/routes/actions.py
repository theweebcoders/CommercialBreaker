"""
Form-POST action endpoints. Each validates inputs defensively, invokes the
matching LogicController method (long operations are already threaded inside
LogicController), and redirects. Failures are routed through ErrorManager so
they land in every interface's error surface, including our stream bar.
"""

import os
import re
import threading

from API.utils.WebRuntime import Blueprint, redirect, request

import config
from API.utils.ErrorManager import get_error_manager
from API.utils.MessageBroker import get_message_broker
from ComBreak import CommercialBreakerLogic
from ..guide import cbd_base_url
from ..html import next_page
from ..context import get_context

bp = Blueprint('actions', __name__)

# The exact prefixes our select_field placeholders render with ('Choose a
# server', 'Select a Toonami Version', ...). Only dropdown values are checked
# against these — a free-text field legitimately named 'Choose' must pass.
_PLACEHOLDER_PREFIXES = ('Choose a ', 'Select a ')


def _error(operation, message, suggestion, details=None):
    get_error_manager().send_error_level(
        source="Absolution", operation=operation, message=message,
        details=details, suggestion=suggestion)


def _guard(operation):
    """Defensive gate: nav locking is server-side. The UI disables controls
    while an operation runs, but a stale tab can still POST — bounce it."""
    ctx = get_context()
    if ctx.state.running:
        get_error_manager().send_warning(
            source="Absolution",
            operation=operation,
            message="Another operation is still running",
            details=f"Active operation: {ctx.state.current_operation}",
            suggestion="Wait for the status bar to go idle, then try again",
        )
        return redirect(request.referrer or '/')
    return None


def _required(operation, values, return_page, dropdown_labels=()):
    """Bounce when required fields are empty — or, for fields named in
    dropdown_labels, still sitting on their select placeholder."""
    missing = [
        label for label, value in values
        if not value or (label in dropdown_labels
                         and value.startswith(_PLACEHOLDER_PREFIXES))
    ]
    if missing:
        _error(operation, "Required fields are missing or invalid",
               "Complete all required fields before continuing",
               f"Please fill in: {', '.join(missing)}")
        return redirect(return_page)
    return None


@bp.route('/api/continue/1', methods=['POST'])
def continue_page1():
    bounced = _guard('continue_page1')
    if bounced:
        return bounced
    ctx = get_context()
    platform = request.form.get('platform', '')
    if platform not in ('dizquetv', 'tunarr', 'combreakdirect'):
        get_error_manager().send_error_level(
            source="Absolution", operation="continue_page1",
            message="No platform selected",
            suggestion="Pick DizqueTV, Tunarr, or ComBreakDirect before continuing",
        )
        return redirect('/page/1')

    if platform == 'combreakdirect':
        platform_url = cbd_base_url()
    else:
        platform_url = request.form.get('platform_url', '').strip()
        if not platform_url or platform_url.startswith('e.g.'):
            get_error_manager().send_error_level(
                source="Absolution", operation="continue_page1",
                message="Platform URL is required",
                suggestion="Enter the URL of your DizqueTV/Tunarr server",
            )
            return redirect('/page/1')

    chain_mode = request.form.get('bump_chain_mode', '')
    if chain_mode not in ('open', 'loop'):
        chain_mode = ctx.logic.default_bump_chain_mode(platform)
    platform_changed = ctx.logic._get_data("platform_type") != platform
    ctx.logic._set_data("platform_type", platform)
    ctx.logic._set_data("platform_url", platform_url)
    ctx.logic.set_bump_chain_mode(chain_mode, platform, platform_changed)

    if platform == 'combreakdirect':
        ctx.logic._broadcast_status_update("Idle")
        return redirect('/page/4')
    return redirect('/page/2')


@bp.route('/api/cbd/start', methods=['POST'])
def cbd_start():
    ctx = get_context()
    try:
        ctx.logic.start_combreakdirect_server()
    except Exception as exc:
        get_error_manager().send_error_level(
            source="Absolution", operation="cbd_start",
            message="Failed to start the ComBreakDirect server",
            details=str(exc),
            suggestion="Check that port 8083 is free and try again",
        )
    return redirect(request.referrer or '/page/1')


@bp.route('/api/network/<mode>', methods=['POST'])
def network(mode):
    ctx = get_context()
    name = request.form.get('network', '').strip()
    if mode == 'validate':
        ctx.logic.validate_network(name)
    elif mode == 'apply':
        ctx.logic.apply_network(name)
    elif mode == 'reset':
        ctx.logic.reset_network()
    else:
        get_error_manager().send_warning(
            source="Absolution", operation="network",
            message=f"Unknown network action '{mode}'",
        )
    return redirect(request.referrer or '/page/1')


@bp.route('/api/plex/login', methods=['POST'])
def plex_login():
    bounced = _guard('plex_login')
    if bounced: return bounced
    try:
        get_context().logic.login_to_plex()
    except Exception as exc:
        _error('plex_login', 'Failed to start Plex login', 'Check the Plex connection and try again', str(exc))
    return redirect('/page/2')


@bp.route('/api/plex/server', methods=['POST'])
def plex_server():
    bounced = _guard('plex_server')
    if bounced: return bounced
    server = request.form.get('server', '').strip()
    invalid = _required('plex_server', [('Plex Server', server)], '/page/2',
                        dropdown_labels=('Plex Server',))
    if invalid: return invalid
    try:
        get_context().logic.on_server_selected(server)
    except Exception as exc:
        _error('plex_server', 'Failed to select Plex server', 'Choose an available server and try again', str(exc))
    return redirect('/page/2')


@bp.route('/api/plex/open-auth', methods=['POST'])
def plex_open_auth():
    bounced = _guard('plex_open_auth')
    if bounced: return bounced
    ctx = get_context()
    auth_url = ctx.state.auth_url
    if not auth_url:
        _error('plex_open_auth', 'No Plex authorization URL is available',
               'Start Plex login and wait for the authorization link')
        return redirect('/page/2')
    try:
        ctx.logic.open_auth_url(auth_url)
    except Exception as exc:
        _error('plex_open_auth', 'Failed to open Plex authorization page',
               'Use the authorization link shown on the page', str(exc))
    return redirect('/page/2')


@bp.route('/api/continue/2', methods=['POST'])
def continue_page2():
    bounced = _guard('continue_page2')
    if bounced: return bounced
    ctx = get_context()
    anime = request.form.get('anime_library', '').strip()
    toonami = request.form.get('toonami_library', '').strip()
    invalid = _required('continue_page2',
                        [('Anime Library', anime), (f'{config.network} Library', toonami)],
                        '/page/2',
                        dropdown_labels=('Anime Library', f'{config.network} Library'))
    if invalid: return invalid
    try:
        ctx.logic.on_continue_first(anime, toonami, ctx.logic._get_data('platform_url'), ctx.platform_type())
    except Exception as exc:
        _error('continue_page2', 'Failed to save Plex libraries', 'Verify both library selections and try again', str(exc))
        return redirect('/page/2')
    return redirect(f'/page/{next_page(ctx.platform_type(), 2)}')


@bp.route('/api/continue/3', methods=['POST'])
def continue_page3():
    bounced = _guard('continue_page3')
    if bounced: return bounced
    ctx = get_context()
    values = [request.form.get(k, '').strip() for k in ('plex_url', 'plex_token', 'anime_library', 'toonami_library')]
    invalid = _required('continue_page3', list(zip(('Plex URL', 'Plex Token', 'Plex Anime Library', f'Plex {config.network} Library'), values)), '/page/3')
    if invalid: return invalid
    try:
        ctx.logic.on_continue_second(*values, ctx.logic._get_data('platform_url'), ctx.platform_type())
    except Exception as exc:
        _error('continue_page3', 'Failed to save manual Plex details', 'Verify the Plex details and try again', str(exc))
        return redirect('/page/3')
    return redirect(f'/page/{next_page(ctx.platform_type(), 3) or 4}')


@bp.route('/api/prepare/content', methods=['POST'])
def prepare_content():
    bounced = _guard('prepare_content')
    if bounced: return bounced
    ctx = get_context()
    try:
        ctx.logic.prepare_content(
            ctx.prompts.make_show_selection_callback(),
            ctx.prompts.make_chain_choice_callback(),
        )
    except Exception as exc:
        _error('prepare_content', 'Failed to prepare content', 'Check configured content folders and try again', str(exc))
        return redirect('/page/4')
    return redirect('/prompt-wait')


@bp.route('/api/plex/timestamps', methods=['POST'])
def plex_timestamps():
    bounced = _guard('plex_timestamps')
    if bounced: return bounced
    try: get_context().logic.get_plex_timestamps()
    except Exception as exc: _error('plex_timestamps', 'Failed to get Plex timestamps', 'Check Plex settings and try again', str(exc))
    return redirect('/page/4')


@bp.route('/api/filtered/process', methods=['POST'])
def filtered_process():
    bounced = _guard('filtered_process')
    if bounced: return bounced
    mode = request.form.get('filter_mode', '')
    if mode not in ('move_files', 'prepopulate'):
        _error('filtered_process', 'No processing mode selected', 'Select Move Files or Prepopulate Selection')
        return redirect('/page/4')
    try: get_context().logic.move_filtered(mode == 'prepopulate')
    except Exception as exc: _error('filtered_process', 'Failed to process filtered shows', 'Check the filtered file list and try again', str(exc))
    return redirect('/page/4')


def _continue(page):
    ctx = get_context()
    target = next_page(ctx.platform_type(), page)
    if target is None:
        return redirect(f'/page/{page}')
    return redirect(f'/page/{target}')


@bp.route('/api/continue/4', methods=['POST'])
def continue_page4():
    bounced = _guard('continue_page4')
    if bounced: return bounced
    get_context().logic.on_continue_fourth()
    return _continue(4)


@bp.route('/api/continue/5', methods=['POST'])
def continue_page5():
    bounced = _guard('continue_page5')
    if bounced: return bounced
    get_context().logic.on_continue_fifth()
    return _continue(5)


@bp.route('/api/continue/6', methods=['POST'])
def continue_page6():
    bounced = _guard('continue_page6')
    if bounced: return bounced
    get_context().logic._broadcast_status_update('Idle')
    return _continue(6)


def _combreak_worker(action, input_path, output_path, files, destructive, cutless, low_power, fast):
    ctx = get_context()
    logic = CommercialBreakerLogic()
    if files:
        logic.input_handler.add_files(files)
        input_path = '/'
    def progress(current, total):
        percent = (float(current) / float(total) * 100.0) if total else 0.0
        get_message_broker().publish('progress_updates', {'percent': percent, 'label': f'Processing: {current}/{total} files'})
    def status(message): ctx.logic._broadcast_status_update(str(message))
    ctx.logic._set_operation_state(True, f'combreak_{action}')
    try:
        get_message_broker().publish('progress_updates', {'percent': 0.0, 'label': '0%'})
        if action in ('detect', 'cutless'):
            logic.detect_commercials(input_path, output_path, progress, status, low_power, fast,
                                     lambda: get_message_broker().publish('progress_updates', {'percent': 0.0, 'label': '0%'}))
        if action in ('cut', 'cutless'):
            logic.cut_videos(input_path, output_path, progress, status, destructive if action == 'cut' else False,
                             cutless if action == 'cut' else True)
        status('Cutless data ready!' if action == 'cutless' else f'Finished task: {action.title()}')
    except Exception as exc:
        _error(f'combreak_{action}', f'Error in {action.title()}', 'Check the selected paths and source files', str(exc))
    finally:
        ctx.logic._set_operation_state(False, f'combreak_{action}')


@bp.route('/api/combreak', methods=['POST'])
def combreak():
    bounced = _guard('combreak')
    if bounced: return bounced
    ctx = get_context()
    action = request.form.get('action', '')
    output_path = request.form.get('output_path', '').strip()
    input_path = request.form.get('input_path', '').strip()
    files = request.form.getlist('selected_files')
    if ctx.platform_type() == 'combreakdirect':
        files = ctx.state.filtered_files
    if action not in ('detect', 'cut', 'cutless', 'delete'):
        _error('combreak', 'Unknown Commercial Breaker action', 'Choose Detect, Cut, Create Cutless Data, or Delete')
        return redirect('/page/5')
    if not output_path:
        _error('combreak', 'Please specify an output directory.', 'Enter a writable output directory')
        return redirect('/page/5')
    if action == 'delete':
        try: CommercialBreakerLogic().delete_files(output_path)
        except Exception as exc: _error('combreak_delete', 'Failed to delete timestamp files', 'Check the output directory and permissions', str(exc))
        return redirect('/page/5')
    if not files and (not input_path or not os.path.isdir(input_path)):
        _error('combreak', 'Input directory does not exist.', 'Enter an existing input directory or prepopulate files')
        return redirect('/page/5')
    try: os.makedirs(output_path, exist_ok=True)
    except OSError as exc:
        _error('combreak', 'Could not create output directory.', 'Choose a writable output directory', str(exc))
        return redirect('/page/5')
    if not os.access(output_path, os.W_OK):
        _error('combreak', 'Output directory is not writable.', 'Choose a writable output directory')
        return redirect('/page/5')
    cutless = 'cutless_mode' in request.form or ctx.platform_type() == 'combreakdirect'
    # Interlock, mirrored server-side: cutless work goes through the
    # 'cutless' action (detect + virtual cut). A cutless 'cut' would no-op
    # without timestamps while still reporting success — reject it honestly.
    if cutless and action in ('detect', 'cut'):
        _error('combreak', f"'{action.title()}' is not available in Cutless Mode",
               "Use 'Create Cutless Data' instead — it detects break points and "
               "builds the virtual cuts in one pass")
        return redirect('/page/5')
    destructive = 'destructive_mode' in request.form
    if destructive and cutless:
        # The checkbox is hidden while cutless is on; a submitted value means
        # a stale form. Never silently ignore a user's destructive intent.
        get_error_manager().send_warning(
            source="Absolution", operation="combreak",
            message="Destructive Mode is ignored in Cutless Mode",
            suggestion="Cutless never modifies your original files",
        )
        destructive = False
    low_power = 'low_power_mode' in request.form
    fast = 'fast_mode' in request.form and not low_power
    threading.Thread(target=_combreak_worker,
        args=(action, input_path, output_path, files, destructive, cutless, low_power, fast), daemon=True).start()
    return redirect('/page/5')


def _channel_values(operation, page):
    version = request.form.get('toonami_version', '').strip()
    number = request.form.get('channel_number', '').strip()
    duration = request.form.get('flex_duration', '').strip()
    invalid = _required(operation,
                        [('Toonami Version', version), ('Channel Number', number), ('Flex Duration', duration)],
                        f'/page/{page}', dropdown_labels=('Toonami Version',))
    if invalid: return None, invalid
    errors = []
    try: int(number)
    except ValueError: errors.append('Channel Number (must be numeric)')
    if not re.match(r'^\d+:\d{2}$', duration): errors.append('Flex Duration (must be in MM:SS format, e.g., 04:20)')
    if errors:
        _error(operation, 'Required fields are missing or invalid', 'Complete all required fields with valid values', f"Please fill in: {', '.join(errors)}")
        return None, redirect(f'/page/{page}')
    return (version, number, duration), None


def _simple_logic(operation, method, page):
    bounced = _guard(operation)
    if bounced: return bounced
    try: method(get_context().logic)
    except Exception as exc: _error(operation, f'Failed to {operation.replace("_", " ")}', 'Check the current pipeline state and try again', str(exc))
    return redirect(f'/page/{page}')


@bp.route('/api/channel/prepare-cut', methods=['POST'])
def channel_prepare_cut(): return _simple_logic('prepare_cut_anime', lambda logic: logic.prepare_cut_anime(), 6)

@bp.route('/api/channel/special-bumps', methods=['POST'])
def channel_special_bumps(): return _simple_logic('add_special_bumps', lambda logic: logic.add_special_bumps(), 6)

@bp.route('/api/channel/prepare-plex', methods=['POST'])
def channel_prepare_plex(): return _simple_logic('create_prepare_plex', lambda logic: logic.create_prepare_plex(), 6)

@bp.route('/api/channel/create', methods=['POST'])
def channel_create():
    values, invalid = _channel_values('create_toonami_channel', 6)
    if invalid: return invalid
    return _simple_logic('create_toonami_channel', lambda logic: logic.create_toonami_channel(*values), 6)

@bp.route('/api/channel/flex', methods=['POST'])
def channel_flex():
    values, invalid = _channel_values('add_flex', 6)
    if invalid: return invalid
    return _simple_logic('add_flex', lambda logic: logic.add_flex(values[1], values[2]), 6)

@bp.route('/api/channel/prepare-cont', methods=['POST'])
def channel_prepare_cont():
    values, invalid = _channel_values('prepare_toonami_channel', 7)
    if invalid: return invalid
    start = 'start_from_last_episode' in request.form
    return _simple_logic('prepare_toonami_channel', lambda logic: logic.prepare_toonami_channel(start, values[0]), 7)

@bp.route('/api/channel/create-cont', methods=['POST'])
def channel_create_cont():
    values, invalid = _channel_values('create_toonami_channel_cont', 7)
    if invalid: return invalid
    return _simple_logic('create_toonami_channel_cont', lambda logic: logic.create_toonami_channel_cont(*values), 7)
