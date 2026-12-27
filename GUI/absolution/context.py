"""
Shared runtime context for the Absolution web interface.

One LogicController, one StateCache (latest value of every broker channel a
page needs at render time), one PromptRegistry (bridges LogicController's
blocking show-selection callback to the form-based web flow), and the
theme / guide-skin registries (drop a .py module in, it appears — no core
edits).

Everything here must be thread-safe: WebRuntime serves from many threads, and
LogicController dispatches broker messages from its own handler threads.
"""

import json
import pkgutil
import threading
import time
import uuid
from importlib import import_module

from API import LogicController
from API.utils.ErrorManager import get_error_manager


class StateCache:
    """Latest-value cache of broker channels needed to render pages.

    Pages are rendered server-side from current truth; this cache is that
    truth. It subscribes through LogicController's public subscribe API so
    message handling rides the existing dispatch threads.
    """

    def __init__(self, logic):
        self._lock = threading.RLock()
        self._operation = {"running": False, "operation": None, "active_count": 0}
        self._last_status = "Idle"
        self._plex_servers = []
        self._plex_libraries = []
        self._filtered_files = []
        self._cutless = False
        self._auth_url = None

        logic.subscribe_to_updates('operation_state', self._on_operation_state)
        logic.subscribe_to_updates('status_updates', self._on_status)
        logic.subscribe_to_updates('plex_servers', self._list_handler('_plex_servers'))
        logic.subscribe_to_updates('plex_libraries', self._list_handler('_plex_libraries'))
        logic.subscribe_to_updates('filtered_files', self._list_handler('_filtered_files'))
        logic.subscribe_to_updates('cutless_state', self._on_cutless)
        logic.subscribe_to_updates('plex_auth_url', self._on_auth_url)

    def _on_operation_state(self, message):
        if isinstance(message, dict):
            with self._lock:
                self._operation = message

    def _on_status(self, message):
        with self._lock:
            self._last_status = str(message)

    def _list_handler(self, attribute):
        """One decoder for every JSON-list channel (servers/libraries/files)."""
        def handle(message):
            if isinstance(message, str):
                try:
                    message = json.loads(message)
                except (ValueError, TypeError):
                    return
            if isinstance(message, list):
                with self._lock:
                    setattr(self, attribute, message)
        return handle

    def _on_cutless(self, message):
        with self._lock:
            self._cutless = bool(message) if not isinstance(message, str) else message.lower() == 'true'

    def _on_auth_url(self, message):
        with self._lock:
            self._auth_url = str(message) if message else None

    @property
    def running(self):
        with self._lock:
            return bool(self._operation.get("running"))

    @property
    def current_operation(self):
        with self._lock:
            return self._operation.get("operation")

    @property
    def last_status(self):
        with self._lock:
            return self._last_status

    @property
    def plex_servers(self):
        with self._lock:
            return list(self._plex_servers)

    @property
    def plex_libraries(self):
        with self._lock:
            return list(self._plex_libraries)

    @property
    def filtered_files(self):
        with self._lock:
            return list(self._filtered_files)

    @property
    def cutless(self):
        with self._lock:
            return self._cutless

    @property
    def auth_url(self):
        with self._lock:
            return self._auth_url


class PromptRegistry:
    """Bridges LogicController's blocking mid-pipeline callbacks.

    prepare_content() calls a callback synchronously from its worker thread
    and blocks until it returns. The web flow can't block a request that
    long, so: the callback registers a pending prompt and waits on an Event;
    /prompt-wait meta-refreshes until the prompt is visible and renders the
    form for its kind; the form POST resolves the prompt and wakes the
    worker. Server-side state — page reloads are harmless.

    Kinds:
      'shows'         payload = list of show names   -> result list of names
      'chain_choice'  payload = Multilineup preview   -> result bool
    """

    TIMEOUT_SECONDS = 600

    def __init__(self):
        self._lock = threading.RLock()
        self._pending = {}  # prompt_id -> {"kind", "payload", "event", "result", "created"}

    def _ask(self, kind, payload, on_timeout):
        prompt_id = uuid.uuid4().hex
        event = threading.Event()
        with self._lock:
            self._pending[prompt_id] = {
                "kind": kind,
                "payload": payload,
                "event": event,
                "result": None,
                "created": time.time(),
            }
        completed = event.wait(timeout=self.TIMEOUT_SECONDS)
        with self._lock:
            entry = self._pending.pop(prompt_id, None)
        if not completed or entry is None or entry["result"] is None:
            return on_timeout()
        return entry["result"]

    def make_show_selection_callback(self):
        """Return a callable suitable as prepare_content's display_show_selection."""
        def on_timeout():
            get_error_manager().send_warning(
                source="Absolution",
                operation="show_selection",
                message="Show selection timed out or was cancelled",
                suggestion="Run Prepare Content again and submit the show list within 10 minutes",
            )
            return []

        def display_show_selection(show_names):
            return self._ask('shows', list(show_names), on_timeout)
        return display_show_selection

    def make_chain_choice_callback(self):
        """Return a callable suitable as prepare_content's display_chain_choice."""
        def on_timeout():
            get_error_manager().send_warning(
                source="Absolution",
                operation="chain_choice",
                message="Broken-connections choice timed out; unreachable shows left out",
                suggestion="Change the bump chain mode on page 1 and prepare again to be asked once more",
            )
            return False

        def display_chain_choice(preview):
            return self._ask('chain_choice', preview, on_timeout)
        return display_chain_choice

    def pending(self):
        """(prompt_id, kind, payload) for the oldest pending prompt, or None."""
        with self._lock:
            if not self._pending:
                return None
            prompt_id = min(self._pending, key=lambda k: self._pending[k]["created"])
            entry = self._pending[prompt_id]
            return prompt_id, entry["kind"], entry["payload"]

    def resolve(self, prompt_id, result):
        """Deliver a result for a pending prompt. Returns False if unknown/stale."""
        with self._lock:
            entry = self._pending.get(prompt_id)
            if entry is None or entry["result"] is not None:
                return False
            entry["result"] = result
            entry["event"].set()
            return True

def _discover(package_name, export_name):
    """Import every module in a sub-package and collect its exported dict.

    Drop-in extensibility: a new theme or guide skin is one new .py file
    exporting THEME / SKIN. Modules that fail to import, export, or (for
    themes) satisfy the css.py token contract are reported through
    ErrorManager and skipped — one broken theme must not take the interface
    down, and a half-styled theme must not slip in silently.
    """
    registry = {}
    package = import_module(package_name)
    for module_info in pkgutil.iter_modules(package.__path__):
        if module_info.name.startswith('_'):
            continue
        try:
            module = import_module(f"{package_name}.{module_info.name}")
            exported = getattr(module, export_name, None)
            if not isinstance(exported, dict) or 'slug' not in exported:
                raise ValueError(f"module does not export a valid {export_name} dict")
            if export_name == 'THEME':
                from . import css as css_compiler
                missing = css_compiler.missing_tokens(exported)
                if missing:
                    raise ValueError(f"theme is missing required tokens: {', '.join(missing)}")
            registry[exported['slug']] = exported
        except Exception as exc:
            get_error_manager().send_warning(
                source="Absolution",
                operation="discover",
                message=f"Skipped {package_name}.{module_info.name}",
                details=str(exc),
                suggestion=f"Fix the module so it exports a valid {export_name} dict "
                           "(see the token contract at the top of GUI/absolution/css.py)",
            )
    return registry


class AppContext:
    """Singleton bundle handed to every route module."""

    _instance = None
    _instance_lock = threading.Lock()

    def __init__(self):
        self.logic = LogicController()
        self.state = StateCache(self.logic)
        self.prompts = PromptRegistry()
        self.themes = _discover('GUI.absolution.themes', 'THEME')
        self.guide_skins = _discover('GUI.absolution.guide_skins', 'SKIN')

    @classmethod
    def get(cls):
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    # --- theme / skin resolution -------------------------------------------------

    def _default_slug(self, registry):
        for slug, item in registry.items():
            if item.get('default'):
                return slug
        return next(iter(registry), None)

    def _active(self, data_key, registry):
        stored = self.logic._get_data(data_key)
        if stored in registry:
            return registry[stored]
        return registry.get(self._default_slug(registry))

    def _activate(self, data_key, registry, slug):
        if slug not in registry:
            return False
        self.logic._set_data(data_key, slug)
        return True

    def active_theme(self):
        return self._active('ui_theme', self.themes)

    def active_guide_skin(self):
        return self._active('guide_skin', self.guide_skins)

    def set_theme(self, slug):
        return self._activate('ui_theme', self.themes, slug)

    def set_guide_skin(self, slug):
        return self._activate('guide_skin', self.guide_skins, slug)

    # --- misc render-time helpers --------------------------------------------------

    def platform_type(self):
        return self.logic._get_data('platform_type')


def get_context():
    return AppContext.get()
