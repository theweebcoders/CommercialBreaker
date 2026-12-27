import ToonamiTools
from .utils.FlagManager import FlagManager
from .utils.DatabaseManager import get_db_manager
import config
import threading
import time
import json
import re
from queue import Empty, Queue
import sys
import webbrowser
import traceback
from typing import Optional
from .utils.MessageBroker import get_message_broker
from .utils.ErrorManager import get_error_manager, ErrorLevel
from .utils.NetworkManager import validate_network_name, update_config_network
from .utils.NetworkUtils import CurlHttpClient, RequestException
import os

class LogicController():
    docker = FlagManager.docker
    cutless_in_args = FlagManager.cutless_in_args
    cutless = FlagManager.cutless
    _operation_lock = threading.Lock()
    _active_operations = 0

    def __init__(self):
        self.db_manager = get_db_manager()
        self._setup_database()
        self.docker = FlagManager.docker
        self.cutless = FlagManager.cutless
        self._cbd_server_thread: threading.Thread | None = None
        self._cbd_server_lock = threading.Lock()

        # If running in Docker, ensure folder paths are populated from environment variables
        # This handles both initial startup AND restarts after network changes
        if self.docker or FlagManager.docker:
            self._ensure_docker_folders_populated()

        # Check platform compatibility if needed - let FlagManager handle this
        if self.cutless:
            platform_type = self._get_data("platform_type")
            platform_url = self._get_data("platform_url")
            # Let FlagManager handle the compatibility check
            FlagManager.evaluate_platform_compatibility(platform_type, platform_url)

        # Get the message broker singleton
        self.message_broker = get_message_broker()
        self._closed = threading.Event()
        self._message_queue = None
        self._error_queue = None
        self._message_handler_thread = None
        self._error_handler_thread = None
        self._external_error_subscriptions = []
        self._subscription_lock = threading.Lock()
        self._cutless_callback_registered = False
        self._current_operation_thread = None
        self._operation_queue = Queue()
        self._error_rate_limiter = {}
        self.error_manager = get_error_manager()

        # UI callback management
        self._ui_callbacks = {
            'status_updates': [],
            'progress_updates': [],
            'plex_servers': [],
            'plex_libraries': [],
            'filtered_files': [],
            'plex_auth_url': [],
            'cutless_state': [],
            'new_server_choices': [],
            'new_library_choices': [],
            'operation_state': []
        }

        self.plex_servers = []
        self.plex_libraries = []
        self.filter_complete_event = threading.Event()
        self.filtered_files_for_selection = []

        try:
            self._start_message_handler_thread()
            FlagManager.register_cutless_callback(self._on_cutless_change)
            self._cutless_callback_registered = True
            self._setup_error_handling()
        except BaseException:
            try:
                self.close()
            except Exception as cleanup_error:
                print(
                    "Error during LogicController cleanup after constructor "
                    f"failure: {cleanup_error}"
                )
            raise

    def subscribe_to_status_updates(self, callback: callable):
        """Subscribe to status updates. Callback receives (status_message)"""
        self.subscribe_to_updates('status_updates', callback)

    def subscribe_to_progress_updates(self, callback: callable):
        """Subscribe to progress updates. Callback receives (progress_data)"""
        self.subscribe_to_updates('progress_updates', callback)

    def subscribe_to_plex_servers(self, callback: callable):
        """Subscribe to Plex server updates. Callback receives (server_list_json)"""
        self.subscribe_to_updates('plex_servers', callback)

    def subscribe_to_plex_libraries(self, callback: callable):
        """Subscribe to Plex library updates. Callback receives (library_list_json)"""
        self.subscribe_to_updates('plex_libraries', callback)

    def subscribe_to_filtered_files(self, callback: callable):
        """Subscribe to filtered files updates. Callback receives (filtered_files_json)"""
        self.subscribe_to_updates('filtered_files', callback)

    def subscribe_to_plex_auth_url(self, callback: callable):
        """Subscribe to Plex auth URL. Callback receives (auth_url)"""
        self.subscribe_to_updates('plex_auth_url', callback)

    def subscribe_to_cutless_state(self, callback: callable):
        """Subscribe to cutless state changes. Callback receives ('true' or 'false')"""
        self.subscribe_to_updates('cutless_state', callback)

    def subscribe_to_server_choices(self, callback: callable):
        """Subscribe to new server choices. Callback receives (signal)"""
        self.subscribe_to_updates('new_server_choices', callback)

    def subscribe_to_library_choices(self, callback: callable):
        """Subscribe to new library choices. Callback receives (signal)"""
        self.subscribe_to_updates('new_library_choices', callback)

    def subscribe_to_operation_state(self, callback: callable):
        """Subscribe to operation state changes. Callback receives dict payload."""
        self.subscribe_to_updates('operation_state', callback)

    def subscribe_to_updates(self, channel: str, callback: callable):
        """Simple subscription method for UIs"""
        if channel not in self._ui_callbacks:
            self._ui_callbacks[channel] = [] # Initialize if new channel (should be pre-defined though)
            print(f"Warning: Subscribing to a new, previously unknown channel: {channel}")
        if callback not in self._ui_callbacks[channel]: # Avoid duplicate subscriptions
            self._ui_callbacks[channel].append(callback)

    def _set_operation_state(self, running: bool, operation: Optional[str] = None) -> None:
        with LogicController._operation_lock:
            if running:
                LogicController._active_operations += 1
            else:
                LogicController._active_operations = max(0, LogicController._active_operations - 1)
            payload = {
                'running': LogicController._active_operations > 0,
                'operation': operation,
                'active_count': LogicController._active_operations,
            }
        self.message_broker.publish('operation_state', payload)
    
    def unsubscribe_from_updates(self, channel: str, callback: callable):
        """Simple unsubscription method"""
        if channel in self._ui_callbacks and callback in self._ui_callbacks[channel]:
            self._ui_callbacks[channel].remove(callback)
            # Optionally, clean up empty channel list if desired, though not strictly necessary
            # if not self._ui_callbacks[channel]:
            #     del self._ui_callbacks[channel]
    
    def _start_message_handler_thread(self):
        """Start the broker-to-UI router with an explicit shutdown boundary."""
        known_channels = list(self._ui_callbacks.keys())
        self._message_queue = self.message_broker.subscribe(known_channels)
        self._message_handler_thread = threading.Thread(
            target=self._message_handler_loop,
            name="logic-message-handler",
            daemon=True,
        )
        self._message_handler_thread.start()

    def _message_handler_loop(self):
        """Fetch broker messages until the controller is closed."""
        while not self._closed.is_set():
            try:
                channel, data = self._message_queue.get(timeout=0.25)
            except Empty:
                continue
            except Exception as e:
                if self._closed.is_set():
                    break
                print(f"Error in message handler loop: {e}")
                time.sleep(1)
                continue

            try:
                callbacks_to_run = list(self._ui_callbacks.get(channel, []))
                for callback in callbacks_to_run:
                    try:
                        callback(data)
                    except Exception as e:
                        print(f"Error in UI callback for channel {channel} with data '{data}': {e}")
            finally:
                self._message_queue.task_done()

    def _setup_error_handling(self):
        """Initialize error handling with an explicit shutdown boundary."""
        self._error_queue = self.message_broker.subscribe(['error_messages'])
        self._error_handler_thread = threading.Thread(
            target=self._error_handler_loop,
            name="logic-error-handler",
            daemon=True,
        )
        self._error_handler_thread.start()

    def _error_handler_loop(self):
        """Monitor error messages until the controller is closed."""
        while not self._closed.is_set():
            try:
                channel, error_data = self._error_queue.get(timeout=0.25)
            except Empty:
                continue
            except Exception as e:
                if self._closed.is_set():
                    break
                print(f"Error in error handler loop: {e}")
                time.sleep(1)
                continue

            try:
                self._handle_error_message(error_data)
            finally:
                self._error_queue.task_done()
    
    def _handle_error_message(self, error_data: dict):
        """
        Handle incoming error messages and broadcast them to UIs.
        This ensures all UIs receive error messages in a consistent format.
        
        For critical errors, waits briefly for the current operation to finish.
        """
        # Check if this is a clear action
        if error_data.get('action') == 'clear':
            return
            
        # Ensure required fields exist
        if not all(key in error_data for key in ['source', 'operation', 'message', 'level']):
            print(f"Error: Missing required fields in error data: {error_data}")
            return
            
        # Rate limiting for repeated errors
        error_key = f"{error_data['source']}:{error_data['operation']}:{error_data['message']}"
        current_time = time.time()
        if error_key in self._error_rate_limiter:
            last_time = self._error_rate_limiter[error_key]
            if current_time - last_time < 5:  # 5 second rate limit
                return
        self._error_rate_limiter[error_key] = current_time
        
        # Handle critical errors
        if error_data['level'] == 'CRITICAL':
            self._handle_critical_error(error_data)
        
    
    def _format_error_message(self, error_data: dict) -> str:
        """Format error message with all available context"""
        message_parts = [
            f"[{error_data['level']}] {error_data['source']}: {error_data['message']}"
        ]
        
        if error_data.get('details'):
            message_parts.append(f"Details: {error_data['details']}")
        if error_data.get('suggestion'):
            message_parts.append(f"Suggestion: {error_data['suggestion']}")
        
        return "\n".join(message_parts)
    
    def _handle_critical_error(self, error_data: dict):
        """
        Handle critical errors and wait briefly for the current operation to finish.
        """
        self._broadcast_status_update("Critical error detected!")
        
        # Wait for the current operation thread if it exists
        if self._current_operation_thread and self._current_operation_thread.is_alive():
            try:
                self._broadcast_status_update("Stopping current operation...")

                # Wait for natural completion without cancelling the thread.
                self._current_operation_thread.join(timeout=5)
                
                if self._current_operation_thread.is_alive():
                    self._broadcast_status_update("Warning: Operation did not stop gracefully")
            except Exception as e:
                self._broadcast_status_update(f"Error stopping operation: {str(e)}")
        
        # Clear operation queue
        while not self._operation_queue.empty():
            try:
                self._operation_queue.get_nowait()
            except Empty:
                break
        
        # Reset UI state
        self._reset_ui_state()
    
    def _reset_ui_state(self):
        """Reset UI state after a critical error"""
        self._current_operation_thread = None

    # -------- Advanced Settings: Network Management --------
    def validate_network(self, network_name: str) -> bool:
        """Validate target network against Wikipedia list page.

        Broadcasts status updates and returns True/False.
        """
        try:
            self._broadcast_status_update("Validating network...")
            ok, msg = validate_network_name(network_name)
            if ok:
                self._broadcast_status_update(f"Network valid: {msg}")
                return True
            else:
                # Use ErrorManager so UIs show feedback consistently
                self.error_manager.send_error_level(
                    source="FrontEndLogic",
                    operation="validate_network",
                    message="Invalid network name",
                    details=msg,
                    suggestion="Use the exact channel name used by Wikipedia (e.g., 'Cartoon Network', 'Disney Channel')."
                )
                self._broadcast_status_update("Validation failed")
                return False
        except Exception as e:
            self.error_manager.send_error_level(
                source="FrontEndLogic",
                operation="validate_network",
                message="Validation failed",
                details=str(e)
            )
            return False

    def apply_network(self, network_name: str) -> bool:
        """Validate then persist network to config.py. Requires restart to fully apply."""
        try:
            if not self.validate_network(network_name):
                return False

            config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.py")
            config_path = os.path.abspath(config_path)
            update_config_network(config_path, network_name)

            self._broadcast_status_update(
                f"Network updated to '{network_name}'. Restart required to apply."
            )
            return True
        except Exception as e:
            self.error_manager.send_error_level(
                source="FrontEndLogic",
                operation="apply_network",
                message="Failed to update network in config.py",
                details=str(e)
            )
            return False

    def reset_network(self) -> bool:
        """Reset network to default 'Toonami'."""
        return self.apply_network("Toonami")
    
    def _run_operation(self, operation_func, *args, **kwargs):
        """
        Run an operation in a thread with proper error handling and state management.
        
        Args:
            operation_func: The function to run
            *args: Arguments to pass to the function
            **kwargs: Keyword arguments to pass to the function
        """
        def operation_wrapper():
            try:
                operation_func(*args, **kwargs)
            except Exception as e:
                # Log the error and send it through the error system
                self.error_manager.send_critical(
                    source="FrontEndLogic",
                    operation=operation_func.__name__,
                    message=f"Operation failed: {str(e)}",
                    details=traceback.format_exc()
                )
            finally:
                self._current_operation_thread = None
        
        # Store reference to current operation thread
        self._current_operation_thread = threading.Thread(target=operation_wrapper)
        self._current_operation_thread.start()

    def subscribe_to_error_messages(self, callback: callable):
        """Subscribe to errors and return an idempotent unsubscribe function."""
        queue = self.message_broker.subscribe(['error_messages'])
        stop_event = threading.Event()

        def error_handler():
            while not self._closed.is_set() and not stop_event.is_set():
                try:
                    channel, error_data = queue.get(timeout=0.25)
                except Empty:
                    continue
                except Exception as e:
                    if self._closed.is_set() or stop_event.is_set():
                        break
                    print(f"Error in error handler: {e}")
                    time.sleep(1)
                    continue

                try:
                    callback(error_data)
                finally:
                    queue.task_done()

        error_thread = threading.Thread(
            target=error_handler,
            name="logic-external-error-handler",
            daemon=True,
        )
        subscription = (queue, stop_event, error_thread)
        with self._subscription_lock:
            self._external_error_subscriptions.append(subscription)
        error_thread.start()

        def unsubscribe():
            stop_event.set()
            self.message_broker.unsubscribe(queue)
            with self._subscription_lock:
                if subscription in self._external_error_subscriptions:
                    self._external_error_subscriptions.remove(subscription)
            self._join_controller_thread(error_thread, timeout=1)

        return unsubscribe

    @staticmethod
    def _join_controller_thread(thread, timeout: float) -> None:
        """Join a controller thread only after it has actually been started."""
        if thread is None or thread is threading.current_thread():
            return
        if thread.ident is None:
            return
        thread.join(timeout=timeout)

    def close(self) -> None:
        """Release broker subscriptions, callbacks, and controller threads."""
        if self._closed.is_set():
            return
        self._closed.set()
        if self._cutless_callback_registered:
            FlagManager.unregister_cutless_callback(self._on_cutless_change)
            self._cutless_callback_registered = False

        for queue in (self._message_queue, self._error_queue):
            if queue is not None:
                self.message_broker.unsubscribe(queue)

        with self._subscription_lock:
            external_subscriptions = list(self._external_error_subscriptions)
            self._external_error_subscriptions.clear()
        for queue, stop_event, _thread in external_subscriptions:
            stop_event.set()
            self.message_broker.unsubscribe(queue)

        for callbacks in self._ui_callbacks.values():
            callbacks.clear()

        threads = [self._message_handler_thread, self._error_handler_thread]
        threads.extend(thread for _queue, _event, thread in external_subscriptions)
        for thread in threads:
            self._join_controller_thread(thread, timeout=1)

        operation_thread = self._current_operation_thread
        if operation_thread and operation_thread.is_alive():
            # Wait for natural completion without cancelling the operation thread.
            self._join_controller_thread(operation_thread, timeout=5)

    def clear_error_messages(self) -> None:
        """
        Clear all error messages from all UIs.
        Broadcasts a clear action to the error messaging system.
        """
        try:
            clear_message = {
                'action': 'clear',
                'timestamp': time.time()
            }
            
            # Send clear message through message broker
            self.message_broker.publish('error_messages', clear_message)
            
            # Also clear local rate limiter if it exists
            if hasattr(self, '_error_rate_limiter'):
                self._error_rate_limiter.clear()
                
        except Exception as e:
            print(f"Error clearing error messages: {e}")

    def get_error_history(self, 
                         level_filter: Optional[str] = None,
                         source_filter: Optional[str] = None,
                         limit: Optional[int] = None) -> list:
        """
        Get error history with optional filtering.
        
        Args:
            level_filter: Filter by error level (CRITICAL, ERROR, WARNING, INFO)
            source_filter: Filter by source component
            limit: Maximum number of errors to return (most recent first)
            
        Returns:
            List of error messages matching the filters
        """
        try:
            return self.error_manager.get_error_history(
                level_filter=level_filter,
                source_filter=source_filter,
                limit=limit
            )
        except Exception as e:
            print(f"Error retrieving error history: {e}")
            return []
    
    def get_recent_errors(self, count: int = 10) -> list:
        """Get the most recent N errors"""
        try:
            return self.error_manager.get_recent_errors(count)
        except Exception as e:
            print(f"Error retrieving recent errors: {e}")
            return []
    
    def get_errors_by_level(self, level: str) -> list:
        """Get all errors of a specific level"""
        try:
            return self.error_manager.get_errors_by_level(level)
        except Exception as e:
            print(f"Error retrieving errors by level: {e}")
            return []
    
    def get_critical_errors(self) -> list:
        """Get all critical errors"""
        try:
            return self.error_manager.get_critical_errors()
        except Exception as e:
            print(f"Error retrieving critical errors: {e}")
            return []
    
    def clear_error_history(self) -> None:
        """Clear the entire error history"""
        try:
            self.error_manager.clear_error_history()
            self._broadcast_status_update("Error history cleared")
        except Exception as e:
            print(f"Error clearing error history: {e}")
            self._broadcast_status_update(f"Failed to clear error history: {str(e)}")
    
    def get_error_summary(self) -> dict:
        """Get a summary of errors by level"""
        try:
            return self.error_manager.get_error_summary()
        except Exception as e:
            print(f"Error retrieving error summary: {e}")
            return {
                'CRITICAL': 0,
                'ERROR': 0,
                'WARNING': 0,
                'INFO': 0
            }

    def _setup_database(self):
        self.db_manager.create_table(
            "app_data",
            "key TEXT PRIMARY KEY, value TEXT"
        )

    def _ensure_docker_folders_populated(self):
        """
        Ensure folder paths are populated from environment variables in Docker mode.
        This is called on every LogicController initialization to handle:
        1. Initial container startup
        2. Web UI restarts after network changes (which create new databases)

        Only populates if folders are missing from the database.
        """
        try:
            # Check if folders are already populated
            anime_folder_db = self._get_data("anime_folder")

            # If anime_folder is missing or None, populate all folders from environment
            if not anime_folder_db:
                anime_folder = os.getenv("ANIME_FOLDER", "/app/anime")
                bump_folder = os.getenv("BUMP_FOLDER", "/app/bump")
                special_bump_folder = os.getenv("SPECIAL_BUMP_FOLDER", "/app/special_bump")
                working_folder = os.getenv("WORKING_FOLDER", "/app/working")
                commercial_folder = os.getenv("COMMERCIAL_FOLDER", "/app/commercials")

                self._set_data("anime_folder", anime_folder)
                self._set_data("bump_folder", bump_folder)
                self._set_data("special_bump_folder", special_bump_folder)
                self._set_data("working_folder", working_folder)
                self._set_data("commercial_folder", commercial_folder)

                # Set platform type to combreakdirect for Docker environments
                self._set_data("platform_type", "combreakdirect")
                self._set_data("bump_chain_mode", self.default_bump_chain_mode("combreakdirect"))

                print(f"[DOCKER] Populated folder paths from environment variables")
        except Exception as e:
            print(f"[DOCKER] ERROR: Failed to populate folder paths: {e}", file=sys.stderr)
            traceback.print_exc()

    def _set_data(self, key, value):
        self.db_manager.insert_or_replace("app_data", {"key": key, "value": value})

    def _get_data(self, key):
        result = self.db_manager.fetchone(
            "SELECT value FROM app_data WHERE key = ?", 
            (key,)
        )
        return result["value"] if result else None

    def _check_table_exists(self, table_name):
        return self.db_manager.table_exists(table_name)

    def _publish_status_update(self, channel, message):
        """
        Publish a message to the specified channel using the message broker.
        
        Args:
            channel: Channel name
            message: Message to publish
        """
        self.message_broker.publish(channel, message)

    def _broadcast_status_update(self, message):
        """
        Publish a status update to the 'status_updates' channel.

        Args:
            message: Status message
        """
        # Publish to the broker
        self.message_broker.publish('status_updates', message)

    def _combreakdirect_base_url(self) -> str:
        return getattr(config, 'CBDIRECT_BASE_URL', 'http://127.0.0.1:8083').rstrip('/')

    def _is_combreakdirect_running(self, base_url: str) -> bool:
        try:
            response = CurlHttpClient.get(f"{base_url}/status", timeout=1.5)
            return response.status_code == 200
        except RequestException:
            return False

    def _wait_for_combreakdirect_server(self, base_url: str, retries: int = 30, delay: float = 1.0) -> bool:
        for _ in range(retries):
            if self._is_combreakdirect_running(base_url):
                return True
            time.sleep(delay)
        return False

    def _ensure_combreakdirect_server(self):
        # Lazy import to avoid circular dependency
        import run_server as cbd_run_server

        base_url = self._combreakdirect_base_url()
        if self._is_combreakdirect_running(base_url):
            return

        with self._cbd_server_lock:
            if self._is_combreakdirect_running(base_url):
                return
            self._broadcast_status_update("Starting ComBreakDirect server...")
            thread = threading.Thread(
                target=cbd_run_server.start_server,
                kwargs={'status_callback': self._broadcast_status_update},
                daemon=True,
                name="ComBreakDirectServer",
            )
            thread.start()
            self._cbd_server_thread = thread

        if not self._wait_for_combreakdirect_server(base_url):
            raise RuntimeError("ComBreakDirect server failed to start")

        self._broadcast_status_update("ComBreakDirect server ready to receive lineup")

    def start_combreakdirect_server(self):
        """Public method to start ComBreakDirect server (for GUI use)"""
        return self._ensure_combreakdirect_server()

    def publish_plex_servers(self):
        """Publish server list via message broker"""
        plex_servers_json = json.dumps(self.plex_servers)
        self._publish_status_update('plex_servers', plex_servers_json)

    def publish_plex_libraries(self):
        """Publish libraries list via message broker"""
        plex_libraries_json = json.dumps(self.plex_libraries)
        self._publish_status_update('plex_libraries', plex_libraries_json)

    def publish_filtered_files(self, filtered_files):
        """Publish filtered files to channel"""
        filtered_files_json = json.dumps(filtered_files)
        self._publish_status_update('filtered_files', filtered_files_json)

    def get_token(self):
        """Get Plex token from database"""
        plex_token = self._get_data("plex_token")
        return plex_token

    def publish_plex_auth_url(self, auth_url):
        """Publish Plex authentication URL to channel"""
        self.message_broker.publish('plex_auth_url', auth_url)
        print("Please open the following URL in your browser to authenticate with Plex: \n" + auth_url)

    def publish_cutless_state(self, enabled):
        """Publish cutless state to 'cutless_state' channel as a boolean"""
        self._publish_status_update('cutless_state', enabled)

    def _on_cutless_change(self, enabled):
        """
        Callback for FlagManager cutless state changes. Broadcasts the new state.
        """
        LogicController.cutless = enabled  # Keep class variable in sync
        self.cutless = enabled             # Keep instance variable in sync
        
        # Publish to the message broker
        self.publish_cutless_state(enabled)
        
        # Broadcast status update
        self._broadcast_status_update(f"Cutless mode {'enabled' if enabled else 'disabled'}")

    def is_filtered_complete(self):
        return self.filter_complete_event.is_set()

    def reset_filter_event(self):
        self.filter_complete_event.clear()

    def set_filter_event(self):
        self.filter_complete_event.set()

    def check_dizquetv_compatibility(self):
        platform_url = self._get_data("platform_url")
        platform_type = self._get_data("platform_type")
        
        # Delegate to FlagManager's evaluation
        return FlagManager.evaluate_platform_compatibility(platform_type, platform_url)

    def login_to_plex(self):
        def login_thread():
            try:
                print("Logging in to Plex...")
                # Create PlexServerList instance, fetch token and populate dropdown
                self._broadcast_status_update("Logging in to Plex...")
                self.server_list = ToonamiTools.PlexServerList()
                
                # Set up the callback to handle auth URL
                self.server_list.set_auth_url_callback(self.publish_plex_auth_url)
                
                self.server_list.run()
                self._broadcast_status_update("Plex login successful. Fetching servers...")
                # Update the list of servers
                self.plex_servers, plex_token = self.server_list.plex_servers, self.server_list.plex_token
                self._set_data("plex_token", plex_token)
                self._broadcast_status_update("Plex servers fetched!")

                # Announce that new server choices are available
                self.message_broker.publish("new_server_choices", "new_server_choices")
                self.publish_plex_servers()

            except Exception as e:
                error_msg = f"ERROR: Plex login failed: {str(e)}"
                self._broadcast_status_update(error_msg)
                print(f"Thread error in login_to_plex: {e}")
                
                traceback.print_exc()

        thread = threading.Thread(target=login_thread)
        thread.start()

    def open_auth_url(self, auth_url):
        """Open the Plex authentication URL in the browser."""
        print(f"Opening auth URL in browser: {auth_url}")
        webbrowser.open(auth_url)

    def on_server_selected(self, selected_server):
        self.fetch_libraries(selected_server)

    def fetch_libraries(self, selected_server):
        """Unified fetch libraries method that uses the message broker"""
        def fetch_libraries_thread():
            try:
                # Create PlexLibraryManager and PlexLibraryFetcher instances
                self._broadcast_status_update(f"Fetching libraries for {selected_server}...")
                
                # Get token either from get_token or from server_list
                plex_token = self.get_token()
                client_identifier = None
                if plex_token is None and hasattr(self, 'server_list'):
                    plex_token = self.server_list.plex_token
                    client_identifier = self.server_list.client_identifier

                if plex_token is None:
                    raise Exception("Could not fetch Plex Token")

                # Create library manager (pass client_identifier for consistent API calls and status_callback for retry updates)
                self.library_manager = ToonamiTools.PlexLibraryManager(
                    selected_server,
                    plex_token,
                    client_identifier,
                    status_callback=self._broadcast_status_update
                )
                plex_url = self.library_manager.run()
                self._set_data("plex_url", plex_url)
                self._set_data("plex_server_name", selected_server)  # Store server name for reconnection
                if client_identifier:
                    self._set_data("plex_client_identifier", client_identifier)  # Store for reconnection

                if plex_url is None:
                    raise Exception("Could not fetch Plex URL")

                # Use either direct URL or one from library manager
                url_to_use = plex_url
                if hasattr(self.library_manager, 'plex_url'):
                    url_to_use = self.library_manager.plex_url

                # Create library fetcher (pass status_callback for retry updates)
                self.library_fetcher = ToonamiTools.PlexLibraryFetcher(
                    url_to_use,
                    plex_token,
                    status_callback=self._broadcast_status_update
                )
                self.library_fetcher.run()

                # Update the list of libraries
                self.plex_libraries = self.library_fetcher.libraries
                self._broadcast_status_update("Libraries fetched successfully!")

                # Announce that new library choices are available
                self.message_broker.publish("new_library_choices", "new_library_choices")
                self.publish_plex_libraries()

            except Exception as e:
                error_msg = f"ERROR: Library fetching failed: {str(e)}"
                self._broadcast_status_update(error_msg)
                print(f"Thread error in fetch_libraries: {e}")
                
                traceback.print_exc()

        thread = threading.Thread(target=fetch_libraries_thread)
        thread.start()

    # ---- bump chain mode -------------------------------------------------
    # 'open': every bump once, fewest broken connections.
    # 'loop': bumps may repeat; one closed loop, zero broken connections.
    # Default follows the platform: ComBreakDirect channels are infinite and
    # replay bumps anyway, so they loop; DizqueTV/Tunarr get a finite lineup.

    BUMP_CHAIN_MODES = ('open', 'loop')

    def default_bump_chain_mode(self, platform_type=None):
        from ToonamiTools.MultiLineup import default_mode_for_platform
        return default_mode_for_platform(platform_type or self._get_data("platform_type"))

    def bump_chain_mode(self):
        """Resolved mode: stored value if valid, else the platform default."""
        stored = self._get_data("bump_chain_mode")
        if stored in self.BUMP_CHAIN_MODES:
            return stored
        return self.default_bump_chain_mode()

    def set_bump_chain_mode(self, mode, platform_type=None, platform_changed=False):
        """Persist the mode. Unknown values fall back to the platform default.
        Clears any earlier answer to the broken-connections prompt when the
        mode or the platform changes: a new setup means a new question."""
        if mode not in self.BUMP_CHAIN_MODES:
            mode = self.default_bump_chain_mode(platform_type)
        previous = self._get_data("bump_chain_mode")
        self._set_data("bump_chain_mode", mode)
        if previous != mode or platform_changed:
            self._set_data("bump_chain_allow_breaks", "")
        if mode == 'loop' and (platform_type or self._get_data("platform_type")) != 'combreakdirect':
            self.error_manager.send_warning(
                source="FrontEndLogic",
                operation="set_bump_chain_mode",
                message="Bumps will repeat",
                details="Loop mode reuses multi-show bumps so every announcement leads into the next one.",
                suggestion="Choose 'open' if you would rather never hear the same bump twice.",
            )
        return mode

    def bump_chain_allow_breaks(self):
        """None until the user has answered the prompt; then True/False."""
        stored = self._get_data("bump_chain_allow_breaks")
        if stored in ('True', 'False'):
            return stored == 'True'
        return None

    def on_continue_first(self, selected_anime_library, selected_toonami_library, platform_url, platform_type='dizquetv', bump_chain_mode=None):
        """
        Updated to handle a single platform URL and its type
        """
        # Validate required fields before processing
        missing_fields = []
        
        if selected_anime_library.startswith("eg. ") or not selected_anime_library or selected_anime_library == "Select your Anime Library":
            existing_anime_library = self._get_data("selected_anime_library")
            if not existing_anime_library or existing_anime_library == "Select your Anime Library":
                missing_fields.append("Anime Library")
            selected_anime_library = existing_anime_library

        if selected_toonami_library.startswith("eg. ") or not selected_toonami_library or selected_toonami_library == "Select your Toonami Library":
            existing_toonami_library = self._get_data("selected_toonami_library")
            if not existing_toonami_library or existing_toonami_library == "Select your Toonami Library":
                missing_fields.append("Toonami Library")
            selected_toonami_library = existing_toonami_library

        if platform_type == 'combreakdirect':
            platform_url = getattr(config, 'CBDIRECT_BASE_URL', 'http://127.0.0.1:8083')
        elif platform_url.startswith("eg. ") or not platform_url:
            existing_platform_url = self._get_data("platform_url")
            if not existing_platform_url or existing_platform_url.startswith("eg. "):
                missing_fields.append("Platform URL")
            platform_url = existing_platform_url
        
        # Send error if required fields are missing
        if missing_fields:
            self.error_manager.send_error_level(
                source="FrontEndLogic",
                operation="on_continue_first",
                message="Required fields are missing",
                details=f"Please fill in: {', '.join(missing_fields)}",
                suggestion="Complete all required fields before continuing to the next step"
            )
            return False
        
        # Save the fetched data to the database
        self._set_data("selected_anime_library", selected_anime_library)
        self._set_data("selected_toonami_library", selected_toonami_library)
        self._set_data("platform_url", platform_url)
        # Resolve the chain mode *before* platform_type is overwritten: an
        # explicit choice wins; otherwise keep the stored mode only if the
        # platform did not change, else fall back to the new platform's default.
        platform_changed = self._get_data("platform_type") != platform_type
        if not bump_chain_mode and not platform_changed:
            bump_chain_mode = self.bump_chain_mode()
        self._set_data("platform_type", platform_type)
        self.set_bump_chain_mode(bump_chain_mode, platform_type, platform_changed)
        
        # Re-evaluate cutless mode using FlagManager
        FlagManager.evaluate_platform_compatibility(platform_type, platform_url)
        
        # Sync our instance and class variable with FlagManager
        self.cutless = FlagManager.cutless
        LogicController.cutless = FlagManager.cutless

        print("Saved values:")
        print(f"Anime Library: {selected_anime_library}")
        print(f"Toonami Library: {selected_toonami_library}")
        print(f"Plex URL: {self._get_data('plex_url')}")
        print(f"Platform URL: {platform_url} ({platform_type})")
        
        self._broadcast_status_update("Idle")
        return True

    def on_continue_second(self, plex_url, plex_token, selected_anime_library, selected_toonami_library, platform_url, platform_type='dizquetv', bump_chain_mode=None):
        # Validate required fields before processing
        missing_fields = []
        
        # Check each widget value, if it starts with "eg. ", fetch the value from the database
        if selected_anime_library.startswith("eg. ") or not selected_anime_library:
            existing_anime_library = self._get_data("selected_anime_library")
            if not existing_anime_library or existing_anime_library.startswith("eg. "):
                missing_fields.append("Anime Library")
            selected_anime_library = existing_anime_library
            
        if selected_toonami_library.startswith("eg. ") or not selected_toonami_library:
            existing_toonami_library = self._get_data("selected_toonami_library")
            if not existing_toonami_library or existing_toonami_library.startswith("eg. "):
                missing_fields.append("Toonami Library")
            selected_toonami_library = existing_toonami_library
            
        if plex_url.startswith("eg. ") or not plex_url:
            existing_plex_url = self._get_data("plex_url")
            if not existing_plex_url or existing_plex_url.startswith("eg. "):
                missing_fields.append("Plex URL")
            plex_url = existing_plex_url
            
        if plex_token.startswith("eg. ") or not plex_token:
            existing_plex_token = self._get_data("plex_token")
            if not existing_plex_token or existing_plex_token.startswith("eg. "):
                missing_fields.append("Plex Token")
            plex_token = existing_plex_token
            
        if platform_type == 'combreakdirect':
            platform_url = getattr(config, 'CBDIRECT_BASE_URL', 'http://127.0.0.1:8083')
        elif platform_url.startswith("eg. ") or not platform_url:
            existing_platform_url = self._get_data("platform_url")
            if not existing_platform_url or existing_platform_url.startswith("eg. "):
                missing_fields.append("Platform URL")
            platform_url = existing_platform_url

        # Send error if required fields are missing
        if missing_fields:
            self.error_manager.send_error_level(
                source="FrontEndLogic",
                operation="on_continue_second",
                message="Required fields are missing",
                details=f"Please fill in: {', '.join(missing_fields)}",
                suggestion="Complete all required fields before continuing to the next step"
            )
            return False

        # Save the fetched data to the database
        self._set_data("selected_anime_library", selected_anime_library)
        self._set_data("selected_toonami_library", selected_toonami_library)
        self._set_data("plex_url", plex_url)
        self._set_data("plex_token", plex_token)
        self._set_data("platform_url", platform_url)
        # Resolve the chain mode *before* platform_type is overwritten: an
        # explicit choice wins; otherwise keep the stored mode only if the
        # platform did not change, else fall back to the new platform's default.
        platform_changed = self._get_data("platform_type") != platform_type
        if not bump_chain_mode and not platform_changed:
            bump_chain_mode = self.bump_chain_mode()
        self._set_data("platform_type", platform_type)
        self.set_bump_chain_mode(bump_chain_mode, platform_type, platform_changed)
        
        # Re-evaluate cutless mode using FlagManager
        FlagManager.evaluate_platform_compatibility(platform_type, platform_url)
        
        # Sync our instance and class variable with FlagManager
        self.cutless = FlagManager.cutless
        LogicController.cutless = FlagManager.cutless
        self._set_data("cutless_mode_used", 'True' if FlagManager.cutless else 'False')

        # Optional: Print values for verification
        print(selected_anime_library, selected_toonami_library, plex_url, plex_token, platform_url, platform_type)
        self._broadcast_status_update("Idle")

    def on_continue_third(self, anime_folder, bump_folder, special_bump_folder, working_folder, commercial_folder=None):
        # Validate required fields before processing (special_bump_folder is optional)
        missing_fields = []

        # Check each widget value, if it's blank, fetch the value from the database
        if not anime_folder:
            existing_anime_folder = self._get_data("anime_folder")
            if not existing_anime_folder:
                missing_fields.append("Anime Folder")
            anime_folder = existing_anime_folder

        if not bump_folder:
            existing_bump_folder = self._get_data("bump_folder")
            if not existing_bump_folder:
                missing_fields.append("Bump Folder")
            bump_folder = existing_bump_folder

        if not special_bump_folder:
            special_bump_folder = self._get_data("special_bump_folder")
            # Special bump folder is optional, so no validation needed

        if not working_folder:
            existing_working_folder = self._get_data("working_folder")
            if not existing_working_folder:
                missing_fields.append("Working Folder")
            working_folder = existing_working_folder

        platform_type = self._get_data("platform_type")
        if platform_type == 'combreakdirect':
            if not commercial_folder:
                existing_commercial_folder = self._get_data("commercial_folder")
                if not existing_commercial_folder:
                    missing_fields.append("Commercial Folder")
                commercial_folder = existing_commercial_folder

        # Send error if required fields are missing
        if missing_fields:
            self.error_manager.send_error_level(
                source="FrontEndLogic",
                operation="on_continue_third",
                message="Required fields are missing",
                details=f"Please fill in: {', '.join(missing_fields)}",
                suggestion="Complete all required folder selections before continuing (Special Bump Folder is optional)"
            )
            return False

        # Save the fetched data to the database
        self._set_data("anime_folder", anime_folder)
        self._set_data("bump_folder", bump_folder)
        self._set_data("special_bump_folder", special_bump_folder)
        self._set_data("working_folder", working_folder)
        if commercial_folder:
            self._set_data("commercial_folder", commercial_folder)

        # Optional: Print values for verification
        print(anime_folder, bump_folder, special_bump_folder, working_folder, commercial_folder)
        self._broadcast_status_update("Idle")
        return True

    def on_continue_fourth(self):
        def thread_body():
            try:
                self.reset_filter_event()
                self.move_filtered(prepopulate=True)
                self.filter_complete_event.wait()
            finally:
                self.filter_complete_event.set()
                self._broadcast_status_update("Idle")
        threading.Thread(target=thread_body).start()

    def on_continue_fifth(self):
        self._broadcast_status_update("Idle")

    def on_continue_sixth(self):
        self._broadcast_status_update("Idle")

    def on_continue_seventh(self):
        self._broadcast_status_update("Idle")

    def _build_multilineup(self, display_chain_choice=None):
        """Multilineup for the resolved mode. In loop mode, if the loop would
        leave shows out and the user has not answered yet, ask — once — via
        display_chain_choice, then remember the answer for the postcut pass."""
        mode = self.bump_chain_mode()
        allow = self.bump_chain_allow_breaks()
        if mode == 'loop' and allow is None:
            probe = ToonamiTools.Multilineup(mode='loop')
            preview = probe.preview_choice_any()
            if preview is None:
                # Nothing to ask yet. Leave the answer unset: post-cut
                # filtering can create dead ends, and then the safe default
                # is to play every show rather than silently drop them.
                return ToonamiTools.Multilineup(mode=mode, allow_breaks=True)
            if display_chain_choice is None:
                allow = False
                self.error_manager.send_warning(
                    source="FrontEndLogic",
                    operation="prepare_content",
                    message="Some shows are left out of the bump loop",
                    details=f"Not reachable from the loop: {', '.join(preview['excluded_shows'])}",
                    suggestion="Choose 'open' mode, or re-run preparation from an interface that can ask about broken connections.",
                )
            else:
                self._broadcast_status_update("Waiting for choice...")
                allow = bool(display_chain_choice(preview))
            self._set_data("bump_chain_allow_breaks", 'True' if allow else 'False')
        return ToonamiTools.Multilineup(mode=mode, allow_breaks=bool(allow))

    def prepare_content(self, display_show_selection, display_chain_choice=None):
        """display_chain_choice(payload) -> bool is called (at most once per
        database) when loop mode cannot reach every show. It receives the
        rendered seam preview from Multilineup.preview_choice_any and returns
        True to append the unreachable shows after the loop with broken
        connections, False to leave them out. None keeps the shows out."""
        def prepare_content_thread():
            self._set_operation_state(True, "prepare_content")
            try:
                # Update the values based on the current state of the checkboxes
                self._broadcast_status_update("Preparing bumps...")
                working_folder = self._get_data("working_folder")
                anime_folder = self._get_data("anime_folder")
                bump_folder = self._get_data("bump_folder")
                
                # Define all possible merger configurations
                merger_configs = [
                    {'input': 'multibumps_v2_data_reordered', 'output': 'lineup_v2_uncut'},
                    {'input': 'multibumps_v3_data_reordered', 'output': 'lineup_v3_uncut'},
                    {'input': 'multibumps_v8_data_reordered', 'output': 'lineup_v8_uncut'},
                    {'input': 'multibumps_v9_data_reordered', 'output': 'lineup_v9_uncut'},
                ]
                
                uncut_encoder_out = 'uncut_encoded_data'
                fmaker = ToonamiTools.FolderMaker(working_folder)
                easy_checker = ToonamiTools.ToonamiChecker(
                    anime_folder,
                    status_callback=self._broadcast_status_update
                )
                lineup_prep = ToonamiTools.MediaProcessor(bump_folder)
                easy_encoder = ToonamiTools.ToonamiEncoder()
                uncutencoder = ToonamiTools.UncutEncoder()
                merger = ToonamiTools.ShowScheduler(uncut=True)
                
                fmaker.run()
                unique_show_names, toonami_episodes = easy_checker.prepare_episode_data()
                self._broadcast_status_update("Waiting for selection...")
                selected_shows = display_show_selection(unique_show_names)
                easy_checker.process_selected_shows(selected_shows, toonami_episodes)
                self._broadcast_status_update("Preparing uncut lineup...")
                lineup_prep.run()
                easy_encoder.encode_and_save()
                ml = self._build_multilineup(display_chain_choice)
                ml.reorder_all_tables()
                uncutencoder.run()
                
                # Check which reordered tables actually exist and run merger only for those
                self._broadcast_status_update("Creating lineups for available versions...")
                versions_processed = 0
                
                for config in merger_configs:
                    if self._check_table_exists(config['input']):
                        self._broadcast_status_update(f"Processing {config['input']}...")
                        merger.run(config['input'], uncut_encoder_out, config['output'])
                        versions_processed += 1
                    else:
                        print(f"Skipping {config['input']} - table does not exist")
                
                if versions_processed == 0:
                    self.error_manager.send_critical(
                        source="FrontEndLogic",
                        operation="prepare_content",
                        message="No multibump reordered tables found",
                        details="Could not find any reordered multibump tables to create lineups",
                        suggestion="This indicates no multi-show bumps were found in your bump collection. Please add multi-show bumps and try again."
                    )
                    raise RuntimeError("No multibump tables available for lineup creation")

                # Ensure all database writes are committed and visible to other threads
                # This triggers a commit and schema refresh for clean handoff to UI threads
                self.db_manager.execute("PRAGMA schema_version")

                self._broadcast_status_update(f"Content preparation complete!")

            except RuntimeError as e:
                # Handle expected errors (like no multibumps)
                self._broadcast_status_update(f"ERROR: {str(e)}")
                print(f"Expected error in prepare_content: {e}")
            except Exception as e:
                error_msg = f"ERROR: Content preparation failed: {str(e)}"
                self._broadcast_status_update(error_msg)
                print(f"Thread error in prepare_content: {e}")
                traceback.print_exc()
            finally:
                self._set_operation_state(False, "prepare_content")
                
        thread = threading.Thread(target=prepare_content_thread)
        thread.start()

    def move_filtered(self, prepopulate=False):
        """
        Moves filtered episodes to the toonami_filtered folder or prepares them for selection.
        
        Args:
            prepopulate (bool, optional): If True, don't move files but collect paths for selection
                                          If False (default), move files as before
        """
        def move_filtered_thread():
            self._set_operation_state(True, "move_filtered")
            try:
                import ToonamiTools
                fmove = ToonamiTools.FilterAndMove()
                
                if prepopulate:
                    self._broadcast_status_update("Preparing filtered shows for selection...")
                    # Call run with prepopulate=True to get filtered paths without moving
                    filtered_files = fmove.run(prepopulate=True)
                    
                    # Publish filtered files via broker
                    self.publish_filtered_files(filtered_files)
                    print(f"Published {len(filtered_files)} filtered files")
                    
                    self._broadcast_status_update(f"Found {len(filtered_files)} files for selection")
                else:
                    self._broadcast_status_update("Moving filtered shows...")
                    working_folder = self._get_data("working_folder")
                    filter_output_folder = working_folder + "/toonami_filtered/"
                    # Call run with prepopulate=False to move files (original behavior)
                    fmove.run(filter_output_folder, prepopulate=False)
                    self._broadcast_status_update("Filtered shows moved!")
                
                self.filter_complete_event.set()
                
            except Exception as e:
                error_msg = f"ERROR: Filter and move operation failed: {str(e)}"
                self._broadcast_status_update(error_msg)
                print(f"Thread error in move_filtered: {e}")
                traceback.print_exc()
                self.filter_complete_event.set()  # Still set event so callers don't hang
            finally:
                self._set_operation_state(False, "move_filtered")
            
        thread = threading.Thread(target=move_filtered_thread)
        thread.start()

    def get_plex_timestamps(self):
        def get_plex_timestamps_thread():
            self._set_operation_state(True, "get_plex_timestamps")
            try:
                self._broadcast_status_update("Getting Timestamps from Plex...")
                working_folder = self._get_data("working_folder")
                toonami_filtered_folder = working_folder + "/toonami"
                plex_ts_url = self._get_data("plex_url")
                plex_ts_token = self._get_data("plex_token")
                plex_ts_anime_library_name = self._get_data("selected_anime_library")
                GetTimestamps = ToonamiTools.GetPlexTimestamps(plex_ts_url, plex_ts_token, plex_ts_anime_library_name, toonami_filtered_folder)
                GetTimestamps.run()  # Calling the run method on the instance
                self._broadcast_status_update("Plex timestamps fetched!")
                
            except Exception as e:
                error_msg = f"ERROR: Getting Plex timestamps failed: {str(e)}"
                self._broadcast_status_update(error_msg)
                print(f"Thread error in get_plex_timestamps: {e}")
                
                traceback.print_exc()
            finally:
                self._set_operation_state(False, "get_plex_timestamps")

        thread = threading.Thread(target=get_plex_timestamps_thread)
        thread.start()

    def prepare_cut_anime(self):
        def prepare_cut_anime_thread():
            self._set_operation_state(True, "prepare_cut_anime")
            try:
                working_folder = self._get_data("working_folder")
                cutless_mode_used = self._get_data("cutless_mode_used")
                cutless_enabled = cutless_mode_used == 'True'
                self._broadcast_status_update("Preparing cut anime...")
                
                # Define all possible merger configurations
                merger_configs = [
                    {'input': 'multibumps_v2_data_reordered_postcut', 'output': 'lineup_v2'},
                    {'input': 'multibumps_v3_data_reordered_postcut', 'output': 'lineup_v3'},
                    {'input': 'multibumps_v8_data_reordered_postcut', 'output': 'lineup_v8'},
                    {'input': 'multibumps_v9_data_reordered_postcut', 'output': 'lineup_v9'},
                ]
                
                commercial_injector_out = 'commercial_injector_final'
                cut_folder = working_folder + "/cut"
                commercial_injector_prep = ToonamiTools.AnimeFileOrganizer(cut_folder)
                commercial_injector = ToonamiTools.LineupLogic()
                BIC = ToonamiTools.BlockIDCreator()
                merger = ToonamiTools.ShowScheduler(apply_ns3_logic=True)
                
                if not cutless_enabled:
                    commercial_injector_prep.organize_files()
                else:
                    self._broadcast_status_update("Cutless Mode: Skipping cut file preparation")
                    
                commercial_injector.generate_lineup()
                BIC.run()
                self._broadcast_status_update("Filtering multi-show bumps after episode cuts...")
                post_cut_filter = ToonamiTools.PostCutBumpFilter()
                post_cut_filter.run()

                self._broadcast_status_update("Reordering post-cut multi-show bumps...")
                # Reuse the answer given at prepare time. If nobody was asked
                # (the pre-cut loop covered every show) default to playing
                # every show: a broken connection beats a vanished show.
                stored_allow = self.bump_chain_allow_breaks()
                ml_postcut = ToonamiTools.Multilineup(
                    post_cut=True,
                    mode=self.bump_chain_mode(),
                    allow_breaks=True if stored_allow is None else stored_allow,
                )
                ml_postcut.reorder_all_tables()

                self._broadcast_status_update("Creating your lineup...")
                
                # Check which reordered tables actually exist and run merger only for those
                versions_processed = 0
                
                for config in merger_configs:
                    if self._check_table_exists(config['input']):
                        self._broadcast_status_update(f"Processing {config['input']}...")
                        merger.run(config['input'], commercial_injector_out, config['output'])
                        versions_processed += 1
                    else:
                        print(f"Skipping {config['input']} - table does not exist")

                if versions_processed == 0:
                    self.error_manager.send_critical(
                        source="FrontEndLogic",
                        operation="prepare_cut_anime",
                        message="No multibump reordered tables found",
                        details="Could not find any reordered multibump tables to create lineups",
                        suggestion="This indicates no multi-show bumps were found in your bump collection. Please add multi-show bumps and try again."
                    )
                    raise RuntimeError("No multibump tables available for lineup creation")

                if cutless_enabled:
                    self._broadcast_status_update("Calculating bump durations...")
                    bump_calculator = ToonamiTools.BumpCalculator(status_callback=self._broadcast_status_update)
                    bump_calculator.run()

                    self._broadcast_status_update("Cutless Mode: Finalizing lineup tables...")
                    finalizer = ToonamiTools.CutlessFinalizer()
                    finalizer.run()
                    self._broadcast_status_update("Cutless lineup finalization complete!")

                self._broadcast_status_update(f"Cut anime preparation complete!")
                
            except RuntimeError as e:
                # Handle expected errors (like no multibumps)
                self._broadcast_status_update(f"ERROR: {str(e)}")
                print(f"Expected error in prepare_cut_anime: {e}")
            except Exception as e:
                error_msg = f"ERROR: Cut anime preparation failed: {str(e)}"
                self._broadcast_status_update(error_msg)
                print(f"Thread error in prepare_cut_anime: {e}")
                traceback.print_exc()
            finally:
                self._set_operation_state(False, "prepare_cut_anime")

        thread = threading.Thread(target=prepare_cut_anime_thread)
        thread.start()

    def add_special_bumps(self):
        special_bump_folder = self._get_data("special_bump_folder")
        special_bump_processor = ToonamiTools.FileProcessor(special_bump_folder)
        special_bump_processor.process_files()

    def create_prepare_plex(self):
        def prepare_plex_thread():
            self._set_operation_state(True, "create_prepare_plex")
            try:
                self._broadcast_status_update("Preparing Plex...")
                plex_url_plex_splitter = self._get_data("plex_url")
                plex_token_plex_splitter = self._get_data("plex_token")
                plex_library_name_plex_splitter = self._get_data("selected_toonami_library")
                self._broadcast_status_update("Splitting merged Plex shows...")
                plex_splitter = ToonamiTools.PlexAutoSplitter(plex_url_plex_splitter, plex_token_plex_splitter, plex_library_name_plex_splitter)
                plex_splitter.split_merged_items()
                self._broadcast_status_update("Renaming Plex shows...")
                plex_rename_split = ToonamiTools.PlexLibraryUpdater(plex_url_plex_splitter, plex_token_plex_splitter, plex_library_name_plex_splitter)
                plex_rename_split.update_titles()
                self._broadcast_status_update("Plex preparation complete!")
                self.filter_complete_event.set()
                
            except Exception as e:
                error_msg = f"ERROR: Plex preparation failed: {str(e)}"
                self._broadcast_status_update(error_msg)
                print(f"Thread error in prepare_plex: {e}")
                
                traceback.print_exc()
                self.filter_complete_event.set()  # Still set event so callers don't hang
            finally:
                self._set_operation_state(False, "create_prepare_plex")
                
        thread = threading.Thread(target=prepare_plex_thread)
        thread.start()
                
    def create_toonami_channel(self, toonami_version, channel_number, flex_duration):
        """
        Create a Toonami channel using the stored platform settings
        """
        # Validate required fields before processing
        missing_fields = []
        
        # Validate toonami_version
        if not toonami_version or toonami_version in ["Please select version", "Select a Toonami Version"]:
            missing_fields.append("Toonami Version")
        
        # Validate channel_number
        if not channel_number or channel_number.startswith("eg. ") or channel_number.strip() == "":
            missing_fields.append("Channel Number")
        else:
            try:
                int(channel_number)
            except ValueError:
                missing_fields.append("Channel Number (must be numeric)")
        
        # Validate flex_duration
        if not flex_duration or flex_duration.startswith("eg. ") or flex_duration.strip() == "":
            missing_fields.append("Flex Duration")
        else:
            # Check format MM:SS
            if not re.match(r'^\d+:\d{2}$', flex_duration):
                missing_fields.append("Flex Duration (must be in MM:SS format, e.g., 04:20)")
        
        # Send error if required fields are missing
        if missing_fields:
            self.error_manager.send_error_level(
                source="FrontEndLogic",
                operation="create_toonami_channel",
                message="Required fields are missing or invalid",
                details=f"Please fill in: {', '.join(missing_fields)}",
                suggestion="Complete all required fields with valid values before creating the channel"
            )
            return False
        
        # Check if the required lineup table exists
        toon_config = config.TOONAMI_CONFIG.get(toonami_version, {})
        table = toon_config.get("table")
        
        if not table:
            self.error_manager.send_error_level(
                source="FrontEndLogic",
                operation="create_toonami_channel",
                message="Invalid Toonami version selected",
                details=f"Version '{toonami_version}' is not configured",
                suggestion="Select a valid Toonami version from the dropdown"
            )
            return False
        
        # Check if cutless mode is enabled and adjust table name
        cutless_mode_used = self._get_data("cutless_mode_used")
        cutless_enabled = cutless_mode_used == 'True'
        if cutless_enabled:
            table = f"{table}_cutless"
        
        # Check if the table exists
        if not self._check_table_exists(table):
            # Get available versions by checking which tables exist
            available_versions = []
            for version, config_data in config.TOONAMI_CONFIG.items():
                check_table = config_data["table"]
                if cutless_enabled:
                    check_table = f"{check_table}_cutless"
                if self._check_table_exists(check_table):
                    available_versions.append(version)
            
            self.error_manager.send_error_level(
                source="FrontEndLogic",
                operation="create_toonami_channel",
                message=f"Lineup table for version '{toonami_version}' not found",
                details=f"The required table '{table}' does not exist. This version was not created during lineup preparation.",
                suggestion=f"Available versions: {', '.join(available_versions) if available_versions else 'None'}. Either select an available version or re-run lineup preparation with bumps and Anime for version '{toonami_version}'."
            )
            return False
        
        def create_toonami_channel_thread():
            self._set_operation_state(True, "create_toonami_channel")
            try:
                self._broadcast_status_update("Creating Toonami channel...")
                plex_url = self._get_data("plex_url")
                plex_token = self._get_data("plex_token")
                anime_library = self._get_data("selected_anime_library")
                toonami_library = self._get_data("selected_toonami_library")
                platform_url = self._get_data("platform_url")
                platform_type = self._get_data("platform_type")
                cutless_mode_used = self._get_data("cutless_mode_used")
                cutless_enabled = cutless_mode_used == 'True'
                commercial_folder = self._get_data("commercial_folder")
                toon_config = config.TOONAMI_CONFIG.get(toonami_version, {})
                table = toon_config["table"]
                
                # If cutless mode is enabled, use the cutless table instead
                if (cutless_enabled):
                    table = f"{table}_cutless"
                    self._broadcast_status_update(f"Cutless Mode: Using {table} table")

                if platform_type == 'dizquetv':
                    ptod = ToonamiTools.PlexToDizqueTVSimplified(
                        plex_url=plex_url,
                        plex_token=plex_token,
                        anime_library=anime_library,
                        toonami_library=toonami_library,
                        table=table,
                        dizquetv_url=platform_url,
                        channel_number=int(channel_number),
                        cutless_mode=cutless_enabled,
                        status_callback=self._broadcast_status_update
                    )
                    ptod.run()
                elif platform_type == 'tunarr':
                    ptot = ToonamiTools.PlexToTunarr(
                        plex_url, plex_token, toonami_library, table,
                        platform_url, int(channel_number), flex_duration
                    )
                    ptot.run()
                elif platform_type == 'combreakdirect':
                    self._ensure_combreakdirect_server()
                    self._broadcast_status_update("Sending lineup to ComBreakDirect...")
                    p2c = ToonamiTools.ComBreakToComBreakDirect(
                        table=table,
                        channel_number=int(channel_number),
                        flex_duration=flex_duration,
                        network=config.network,
                        commercial_folder=commercial_folder,
                        infinite=True,
                        infinite_meta={
                            'toonami_version': toonami_version,
                            'cutless_enabled': cutless_enabled,
                            'commercial_folder': commercial_folder,
                        },
                    )
                    self._broadcast_status_update("Pre-rendering commercials...")
                    p2c.run()
                    self._broadcast_status_update("ComBreakDirect channel ready")
                else:
                    raise ValueError(f"Unsupported platform type: {platform_type}")

                self._broadcast_status_update("Toonami channel created!")
                self.filter_complete_event.set()
                
            except Exception as e:
                error_msg = f"ERROR: Toonami channel creation failed: {str(e)}"
                self._broadcast_status_update(error_msg)
                print(f"Thread error in create_toonami_channel: {e}")
                traceback.print_exc()
                self.filter_complete_event.set()  # Still set event so callers don't hang
            finally:
                self._set_operation_state(False, "create_toonami_channel")

        thread = threading.Thread(target=create_toonami_channel_thread)
        thread.start()

    def _build_lineup_chunk(
        self,
        *,
        bump_list_table,
        encoder_table,
        output_table,
        uncut,
        cutless_enabled,
        continue_from_last,
        finalize_all_lineup_tables=False,
    ):
        """Run ShowScheduler against the given input/output tables and optionally
        finalize for cutless playback. Returns the final consumable table name
        (the cutless variant if cutless_enabled, else output_table).

        finalize_all_lineup_tables=True preserves the legacy prepare_toonami_channel
        behavior of finalizing every lineup_v* table found in the database; the
        infinite-channel extender passes False so each extension chunk's cutless
        output is written without touching other tables.
        """
        merger = ToonamiTools.ShowScheduler(
            reuse_episode_blocks=True,
            continue_from_last_used_episode_block=continue_from_last,
            uncut=uncut,
        )
        merger.run(bump_list_table, encoder_table, output_table)

        if not cutless_enabled:
            return output_table

        finalizer = ToonamiTools.CutlessFinalizer()
        if finalize_all_lineup_tables:
            finalizer.run()
        else:
            finalizer.run_for_table(output_table, f"{output_table}_cutless")
        return f"{output_table}_cutless"

    def prepare_toonami_channel(self, start_from_last_episode, toonami_version):

        def prepare_toonami_channel_thread():
            self._set_operation_state(True, "prepare_toonami_channel")
            try:

                self._broadcast_status_update("Preparing Toonami channel...")
                cont_config = config.TOONAMI_CONFIG_CONT.get(toonami_version, {})
                cutless_mode_used = self._get_data("cutless_mode_used")
                cutless_enabled = cutless_mode_used == 'True'

                self._build_lineup_chunk(
                    bump_list_table=cont_config["merger_bump_list"],
                    encoder_table=cont_config["encoder_in"],
                    output_table=cont_config["merger_out"],
                    uncut=cont_config["uncut"],
                    cutless_enabled=cutless_enabled,
                    continue_from_last=start_from_last_episode,
                    finalize_all_lineup_tables=True,
                )

                self._broadcast_status_update("Toonami channel prepared!")
                self.filter_complete_event.set()

            except Exception as e:
                error_msg = f"ERROR: Toonami channel preparation failed: {str(e)}"
                self._broadcast_status_update(error_msg)
                print(f"Thread error in prepare_toonami_channel: {e}")
                traceback.print_exc()
                self.filter_complete_event.set()  # Still set event so callers don't hang
            finally:
                self._set_operation_state(False, "prepare_toonami_channel")

        thread = threading.Thread(target=prepare_toonami_channel_thread)
        thread.start()

    def create_toonami_channel_cont(self, toonami_version, channel_number, flex_duration):
        """
        Create a Toonami continuation channel using the stored platform settings
        """
        # Validate required fields before processing
        missing_fields = []
        
        # Validate toonami_version
        if not toonami_version or toonami_version in ["Please select version", "Select a Toonami Version"]:
            missing_fields.append("Toonami Version")
        
        # Validate channel_number
        if not channel_number or channel_number.startswith("eg. ") or channel_number.strip() == "":
            missing_fields.append("Channel Number")
        else:
            try:
                int(channel_number)
            except ValueError:
                missing_fields.append("Channel Number (must be numeric)")
        
        # Validate flex_duration
        if not flex_duration or flex_duration.startswith("eg. ") or flex_duration.strip() == "":
            missing_fields.append("Flex Duration")
        else:
            # Check format MM:SS
            if not re.match(r'^\d+:\d{2}$', flex_duration):
                missing_fields.append("Flex Duration (must be in MM:SS format, e.g., 04:20)")
        
        # Send error if required fields are missing
        if missing_fields:
            self.error_manager.send_error_level(
                source="FrontEndLogic",
                operation="create_toonami_channel_cont",
                message="Required fields are missing or invalid",
                details=f"Please fill in: {', '.join(missing_fields)}",
                suggestion="Complete all required fields with valid values before creating the channel"
            )
            return False
            
        # Check if the required lineup table exists
        cont_config = config.TOONAMI_CONFIG_CONT.get(toonami_version, {})
        table = cont_config.get("merger_out")
        
        if not table:
            self.error_manager.send_error_level(
                source="FrontEndLogic",
                operation="create_toonami_channel_cont",
                message="Invalid Toonami version selected",
                details=f"Version '{toonami_version}' is not configured for continuation",
                suggestion="Select a valid Toonami version from the dropdown"
            )
            return False
        
        # Check if cutless mode is enabled and adjust table name
        cutless_mode_used = self._get_data("cutless_mode_used")
        cutless_enabled = cutless_mode_used == 'True'
        if cutless_enabled:
            table = f"{table}_cutless"
        
        # Check if the table exists
        if not self._check_table_exists(table):
            # Get available versions by checking which continuation tables exist
            available_versions = []
            for version, config_data in config.TOONAMI_CONFIG_CONT.items():
                check_table = config_data["merger_out"]
                if cutless_enabled:
                    check_table = f"{check_table}_cutless"
                if self._check_table_exists(check_table):
                    available_versions.append(version)

            self.error_manager.send_error_level(
                source="FrontEndLogic",
                operation="create_toonami_channel_cont",
                message=f"Continuation lineup table for version '{toonami_version}' not found",
                details=f"The required table '{table}' does not exist. This continuation version was not created.",
                suggestion=f"Available continuation versions: {', '.join(available_versions) if available_versions else 'None'}. Either select an available version or run 'Prepare Toonami Channel' for version '{toonami_version}' first."
            )
            return False
            
        def create_toonami_channel_cont_thread():
            self._set_operation_state(True, "create_toonami_channel_cont")
            try:
                self._broadcast_status_update("Creating new Toonami channel...")
                table_name = table
                plex_url = self._get_data("plex_url")
                plex_token = self._get_data("plex_token")
                anime_library = self._get_data("selected_anime_library")
                toonami_library = self._get_data("selected_toonami_library")
                platform_url = self._get_data("platform_url")
                platform_type = self._get_data("platform_type")
                cutless_mode_used = self._get_data("cutless_mode_used")
                cutless_enabled = cutless_mode_used == 'True'

                # If cutless mode is enabled, use the cutless table instead
                if cutless_enabled:
                    table_name = f"{table_name}_cutless"
                    self._broadcast_status_update(f"Cutless Mode: Using {table_name} table")

                if platform_type == 'dizquetv':
                    ptod = ToonamiTools.PlexToDizqueTVSimplified(
                        plex_url=plex_url,
                        plex_token=plex_token,
                        anime_library=anime_library,
                        toonami_library=toonami_library,
                        table=table_name,
                        dizquetv_url=platform_url,
                        channel_number=int(channel_number),
                        cutless_mode=cutless_enabled,
                        status_callback=self._broadcast_status_update
                    )
                    ptod.run()
                elif platform_type == 'tunarr':
                    ptot = ToonamiTools.PlexToTunarr(
                        plex_url, plex_token, toonami_library, table_name,
                        platform_url, int(channel_number), flex_duration
                    )
                    ptot.run()
                elif platform_type == 'combreakdirect':
                    self._ensure_combreakdirect_server()
                    self._broadcast_status_update("Sending lineup to ComBreakDirect...")
                    commercial_folder = self._get_data("commercial_folder")
                    p2c = ToonamiTools.ComBreakToComBreakDirect(
                        table=table_name,
                        channel_number=int(channel_number),
                        flex_duration=flex_duration,
                        network=config.network,
                        commercial_folder=commercial_folder,
                        infinite=True,
                        infinite_meta={
                            'toonami_version': toonami_version,
                            'cutless_enabled': cutless_enabled,
                            'commercial_folder': commercial_folder,
                        },
                    )
                    self._broadcast_status_update("Pre-rendering commercials...")
                    p2c.run()
                    self._broadcast_status_update("ComBreakDirect channel ready")
                else:
                    raise ValueError(f"Unsupported platform type: {platform_type}")

                self._broadcast_status_update("New Toonami channel created!")
                self.filter_complete_event.set()
            except Exception as e:
                error_msg = f"ERROR: Toonami channel creation failed: {str(e)}"
                self._broadcast_status_update(error_msg)
                print(f"Thread error in create_toonami_channel_cont: {e}")
                traceback.print_exc()
                self.filter_complete_event.set()
            finally:
                self._set_operation_state(False, "create_toonami_channel_cont")

        thread = threading.Thread(target=create_toonami_channel_cont_thread)
        thread.start()

    def add_flex(self, channel_number, duration):
        # Validate required fields before processing
        missing_fields = []
        
        # Validate channel_number
        if not channel_number or channel_number.startswith("eg. ") or channel_number.strip() == "":
            missing_fields.append("Channel Number")
        else:
            try:
                int(channel_number)
            except ValueError:
                missing_fields.append("Channel Number (must be numeric)")
        
        # Validate duration (flex duration)
        if not duration or duration.startswith("eg. ") or duration.strip() == "":
            missing_fields.append("Flex Duration")
        else:
            # Check format MM:SS
            if not re.match(r'^\d+:\d{2}$', duration):
                missing_fields.append("Flex Duration (must be in MM:SS format, e.g., 04:20)")
        
        # Send error if required fields are missing
        if missing_fields:
            self.error_manager.send_error_level(
                source="FrontEndLogic",
                operation="add_flex",
                message="Required fields are missing or invalid",
                details=f"Please fill in: {', '.join(missing_fields)}",
                suggestion="Complete all required fields with valid values before adding flex content"
            )
            return False
            
        self.platform_url = self._get_data("platform_url")
        self.network = config.network
        self.channel_number = int(channel_number)
        self.duration = duration
        def add_flex_thread():
            self._set_operation_state(True, "add_flex")
            try:
                flex_injector = ToonamiTools.DizqueTVManager(
                        platform_url=self.platform_url,
                        channel_number=self.channel_number,
                        duration=self.duration,
                        network=self.network,
                    )
                flex_injector.main()
                self._broadcast_status_update("Flex content added!")
                self.filter_complete_event.set()
            except Exception as e:
                error_msg = f"ERROR: Adding flex failed: {str(e)}"
                self._broadcast_status_update(error_msg)
                print(f"Thread error in add_flex: {e}")
                traceback.print_exc()
                self.filter_complete_event.set()
            finally:
                self._set_operation_state(False, "add_flex")

        thread = threading.Thread(target=add_flex_thread)
        thread.start()

    # ==================== Database Validation Methods ====================

    def validate_database(self):
        """
        Run comprehensive database validation in a background thread.

        Validates all pipeline steps and checks for data integrity issues.
        Results are broadcast through the error manager and status updates.
        """
        # Clear previous results so UIs don't show stale data while validation runs
        self._last_validation_results = None

        def validation_thread():
            try:
                from API.validators import DatabaseValidator

                self._broadcast_status_update("Starting database validation...")

                # Create validator with status callback
                validator = DatabaseValidator(
                    status_callback=self._broadcast_status_update
                )

                # Run full validation
                results = validator.run_full_validation()

                # Broadcast summary
                summary = results.get('summary', {})
                summary_text = summary.get('summary_text', 'Validation complete')
                self._broadcast_status_update(f"Validation complete: {summary_text}")

                # Store validation results for retrieval
                self._last_validation_results = results

            except Exception as e:
                self.error_manager.send_critical(
                    source="FrontEndLogic",
                    operation="validate_database",
                    message="Database validation failed",
                    details=str(e),
                    suggestion="Check validator implementation or database structure"
                )
                self._broadcast_status_update(f"Validation error: {str(e)}")

        # Start validation in background thread
        thread = threading.Thread(target=validation_thread)
        thread.daemon = True
        thread.start()

    def get_pipeline_status(self):
        """
        Get quick pipeline status without full validation.

        This is a lightweight check to determine which steps have been completed.
        Does not run in a background thread - returns immediately.

        Returns:
            dict: Pipeline status including completed steps, current step, and mode
        """
        try:
            from API.validators import DatabaseValidator

            validator = DatabaseValidator()
            pipeline_status = validator.get_pipeline_status()

            return pipeline_status.to_dict()

        except Exception as e:
            self.error_manager.send_error_level(
                source="FrontEndLogic",
                operation="get_pipeline_status",
                message="Failed to get pipeline status",
                details=str(e),
                suggestion="Check validator implementation"
            )
            return {
                'completed_steps': [],
                'current_step': None,
                'is_cutless_mode': False,
                'total_steps': 0,
                'completion_percentage': 0,
                'metadata': {}
            }

    def get_validation_results(self):
        """
        Get results from the last validation run.

        Returns:
            dict: Validation results, or None if no validation has been run yet
        """
        return getattr(self, '_last_validation_results', None)

    def validate_specific_step(self, step_name: str):
        """
        Validate a specific pipeline step.

        Args:
            step_name: Name of the step to validate (e.g., "ToonamiChecker")
        """
        def validation_thread():
            try:
                from API.validators import DatabaseValidator

                self._broadcast_status_update(f"Validating {step_name}...")

                validator = DatabaseValidator(
                    status_callback=self._broadcast_status_update
                )

                result = validator.validate_specific_step(step_name)

                if result:
                    status_desc = result.get_status_description()
                    self._broadcast_status_update(f"{step_name}: {status_desc}")
                else:
                    self._broadcast_status_update(f"Step '{step_name}' not found")

            except Exception as e:
                self.error_manager.send_error_level(
                    source="FrontEndLogic",
                    operation="validate_specific_step",
                    message=f"Failed to validate {step_name}",
                    details=str(e),
                    suggestion="Check step name and validator implementation"
                )

        thread = threading.Thread(target=validation_thread)
        thread.daemon = True
        thread.start()
