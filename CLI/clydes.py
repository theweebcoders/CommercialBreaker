import threading
import queue
import time
import os
import config
from API import LogicController
import sys
from CLI.CommercialBreakerCLI import main as CommercialBreakerCLI
from queue import Queue, Empty
import json
from datetime import datetime
import platform

# Enable ANSI color support on Windows
def _enable_windows_ansi():
    """Enable ANSI escape sequences on Windows 10+"""
    if platform.system() == 'Windows':
        try:
            # Try to enable ANSI processing on Windows 10+
            import ctypes
            kernel32 = ctypes.windll.kernel32
            # Enable ANSI escape sequences in console
            kernel32.SetConsoleMode(kernel32.GetStdHandle(-11), 7)
            return True
        except (AttributeError, OSError):
            # Older Windows or ANSI not supported
            return False
    return True  # Non-Windows systems support ANSI

_ansi_supported = _enable_windows_ansi()

# ANSI color codes for terminal output

def _choose_bump_chain_mode(app, logic, platform_type):
    """Loop (bumps repeat, no broken connections) or open (each bump once).
    CB_BUMP_CHAIN_MODE=open|loop skips the prompt."""
    env = os.environ.get('CB_BUMP_CHAIN_MODE', '').strip().lower()
    if env in ('open', 'loop'):
        return env
    default = logic.default_bump_chain_mode(platform_type)
    print("Bump chain:")
    print("1. Loop - bumps repeat, every announcement leads into the next")
    print("2. Open - each bump once, as few broken connections as possible")
    choice = app.safe_input(f"Enter the number of your choice (default: {'1' if default == 'loop' else '2'}): ").strip()
    if choice == '1':
        return 'loop'
    if choice == '2':
        return 'open'
    return default


def _render_chain_window(window, excluded=None):
    for i, row in enumerate(window['rows']):
        marker = '>> ' if window['seam'] == i else '   '
        print(f"   {marker}{row['text']}")
    print("   plays: " + " > ".join(window['played']))
    if excluded:
        print(f"   {', '.join(excluded)} won't play")


class Colors:
    if _ansi_supported:
        RED = '\033[31m'
        YELLOW = '\033[33m'
        BLUE = '\033[34m'
        CYAN = '\033[36m'
        WHITE = '\033[37m'
        GREEN = '\033[32m'
        BRIGHT = '\033[1m'
        RESET = '\033[0m'
    else:
        # Fallback for systems without ANSI support (older Windows)
        RED = ''
        YELLOW = ''
        BLUE = ''
        CYAN = ''
        WHITE = ''
        GREEN = ''
        BRIGHT = ''
        RESET = ''

class PlexManager:
    def __init__(self, logic, app):
        self.logic = logic
        self.app = app  # We'll use app.safe_input() instead of plain input()

    # Main method to get Plex credentials
    def get_plex_creds(self):
        print("Would you like to login to Plex via the web interface? If not, you will need to enter your Plex URL and token manually. (y/n)")
        login = self.app.safe_input().strip().lower()
        
        # Login to Plex via web interface
        if login == 'y':
            self.logic.login_to_plex()
            self._wait_for_servers()
            self._select_server()
            self._wait_for_libraries()
            anime_library_name = self._choose_library("Anime")
            toonami_library_name = self._choose_library(config.network)
            
            print("Choose the service you want to use:")
            print("1. DizqueTV")
            print("2. Tunarr")
            print("3. ComBreakDirect")
            service_choice = self.app.safe_input("Enter the number of your choice: ").strip()

            if service_choice == '1':
                platform_type = 'dizquetv'
                default_url = "http://localhost:17685"
                platform_url = self.app.safe_input(
                    f"Enter the platform URL (default: {default_url}): "
                ) or default_url
            elif service_choice == '2':
                platform_type = 'tunarr'
                default_url = "http://localhost:8000"
                platform_url = self.app.safe_input(
                    f"Enter the platform URL (default: {default_url}): "
                ) or default_url
            else:
                platform_type = 'combreakdirect'
                platform_url = getattr(config, "CBDIRECT_BASE_URL", "http://127.0.0.1:8083")

            chain_mode = _choose_bump_chain_mode(self.app, self.logic, platform_type)
            self.logic.on_continue_first(anime_library_name, toonami_library_name, platform_url, platform_type, chain_mode)

        # If user chooses not to login, manually enter Plex credentials
        elif login == 'n':
            self._manual_plex_entry()

    def _wait_for_servers(self):
        while not self.logic.plex_servers:
            print("Waiting for Plex servers to load...")
            time.sleep(1)

    def _select_server(self):
        print("Choose a server:")
        servers = {i + 1: server for i, server in enumerate(self.logic.plex_servers)}
        for idx, server in servers.items():
            print(f"{idx}. {server}")
        server_choice = int(self.app.safe_input("Enter the number of the server you'd like to use: "))
        server_name = servers.get(server_choice, self.logic.plex_servers[0])
        self.logic.on_server_selected(server_name)

    def _wait_for_libraries(self):
        while not self.logic.plex_libraries:
            print("Waiting for Plex libraries to load...")
            time.sleep(1)

    def _choose_library(self, library_type):
        print(f"Choose a {library_type} library:")
        libraries = {i + 1: library for i, library in enumerate(self.logic.plex_libraries)}
        for idx, library in libraries.items():
            print(f"{idx}. {library}")
        library_choice = int(self.app.safe_input(
            f"Enter the number next to your {library_type} library: "
        ))
        return libraries.get(library_choice, self.logic.plex_libraries[0])

    def _manual_plex_entry(self):
        plex_url = self.app.safe_input("Enter your Plex URL: ")
        plex_token = self.app.safe_input("Enter your Plex token: ")
        anime_library_name = self.app.safe_input("Enter the name of your Anime library: ")
        toonami_library_name = self.app.safe_input(f"Enter the name of your {config.network} library: ")
        
        print("Choose the service you want to use:")
        print("1. DizqueTV")
        print("2. Tunarr")
        print("3. ComBreakDirect")
        service_choice = self.app.safe_input("Enter the number of your choice: ").strip()

        if service_choice == '1':
            platform_type = 'dizquetv'
            default_url = "http://localhost:17685"
            platform_url = self.app.safe_input(
                f"Enter the platform URL (default: {default_url}): "
            ) or default_url
        elif service_choice == '2':
            platform_type = 'tunarr'
            default_url = "http://localhost:8000"
            platform_url = self.app.safe_input(
                f"Enter the platform URL (default: {default_url}): "
            ) or default_url
        else:
            platform_type = 'combreakdirect'
            platform_url = getattr(config, "CBDIRECT_BASE_URL", "http://127.0.0.1:8083")

        chain_mode = _choose_bump_chain_mode(self.app, self.logic, platform_type)
        self.logic.on_continue_second(
            plex_url,
            plex_token,
            anime_library_name,
            toonami_library_name,
            platform_url,
            platform_type,
            chain_mode,
        )

class FolderManager:
    def __init__(self, logic, app):
        self.logic = logic
        self.app = app

    def get_folders(self):
        print("Please enter the paths to the required folders. For optional folders, press Enter if you do not wish to specify.")
        
        anime_folder = self.app.safe_input("Enter the path to your Anime folder: ")
        bump_folder = self.app.safe_input("Enter the path to your Bump folder: ")
        special_bump_folder = self.app.safe_input("Enter the path to your Special Bump folder (optional): ") or None
        working_folder = self.app.safe_input("Enter the path to your Working folder: ")
        commercial_folder = None
        if self.logic._get_data("platform_type") == 'combreakdirect':
            commercial_folder = self.app.safe_input("Enter the path to your Commercials folder: ")
        self._confirm_paths(anime_folder, bump_folder, special_bump_folder, working_folder, commercial_folder)

        self.logic.on_continue_third(anime_folder, bump_folder, special_bump_folder, working_folder, commercial_folder)
        
    def _confirm_paths(self, anime_folder, bump_folder, special_bump_folder, working_folder, commercial_folder):
        print("\nYou have entered the following paths:")
        print(f"Anime Folder: {anime_folder}")
        print(f"Bump Folder: {bump_folder}")
        print(f"Special Bump Folder: {'Not specified' if not special_bump_folder else special_bump_folder}")
        print(f"Working Folder: {working_folder}")
        if commercial_folder is not None:
            print(f"Commercials Folder: {commercial_folder}")
        if self.app.safe_input("Are these paths correct? (y/n): ").strip().lower() != 'y':
            self.get_folders()

class ContentPreparer:
    def __init__(self, logic, app):
        self.logic = logic
        self.app = app

    def prepare_content(self):
        if not self.logic._check_table_exists("lineup_v8_uncut"):
            if self.app.safe_input(
               "Would you like to prepare your shows and bumps to be cut now? (y/n): "
            ).strip().lower() == 'y':
                self.logic.prepare_content(self._display_show_selection, self._display_chain_choice)
                self._wait_for_content()
                self._handle_additional_options()
        else:
            print("You have already run 'prepare your shows and bumps to be cut'. Skipping this step.")

    def _display_show_selection(self, unique_show_names):
        sorted_show_names = sorted(unique_show_names)
        print("Select shows to exclude by entering the corresponding numbers separated by commas.")
        
        for index, show_name in enumerate(sorted_show_names):
            print(f"{index + 1}. {show_name}")
        
        excluded_indexes = self.app.safe_input("Numbers of shows to exclude: ").strip()
        excluded_shows = set()
        
        try:
            excluded_indexes = map(int, excluded_indexes.split(','))
            for index in excluded_indexes:
                if 1 <= index <= len(sorted_show_names):
                    excluded_shows.add(sorted_show_names[index - 1])
        except ValueError:
            print("Invalid input. No shows have been excluded.")

        return [show for show in sorted_show_names if show not in excluded_shows]

    def _display_chain_choice(self, preview):
        print()
        print("1. Keep every connection")
        _render_chain_window(preview['keep'], excluded=preview['excluded_shows'])
        print()
        print("2. Play every show")
        _render_chain_window(preview['play_all'])
        print()
        choice = self.app.safe_input("Enter 1 or 2 (default: 1): ").strip()
        return choice == '2'

    def _wait_for_content(self):
        print("Preparing content. Please wait...")
        while not self.logic._check_table_exists("lineup_v8_uncut"):
            time.sleep(1)
        print("Content preparation complete.")
        time.sleep(2)

    def _handle_additional_options(self):
        self.logic.on_continue_fourth()
        while not self.logic.is_filtered_complete():
            time.sleep(1)
        self.logic.reset_filter_event()

class ToonamiManager:
    def __init__(self, logic, app):
        self.logic = logic
        self.app = app
        self.platform_url = self.logic._get_data("platform_url")
        self.platform_type = None  # Don't fetch yet!
        self.toonami_library = self.logic._get_data("selected_toonami_library")
        self.toonami_versions = [
            "OG", "2", "3", "Mixed",
            "Uncut OG", "Uncut 2", "Uncut 3", "Uncut Mixed"
        ]
        self.channels_with_flex = set()

    def create_toonami_channels(self):
        # Now that we're here, fetch the latest value:
        self.platform_type = self.logic._get_data("platform_type")
        if not self.logic._check_table_exists("lineup_v8"):
            if self._confirm(f"We need to prepare your cut Anime for the {config.network} channel. Would you like to continue? (y/n)"):
                self.logic.prepare_cut_anime()
                self._wait_for("lineup_v8", "Preparing cut anime...")
                self.add_special_bumps()
                self.prepare_plex()
                self.create_toonami_channel()
                if self._confirm(f"Would you like to create a second {config.network} channel? (y/n)"):
                    self.create_second_toonami_channel()
                elif self.platform_type == "dizquetv":
                    self.offer_flex_for_existing_channel()
        else:
            if self._confirm(f"Is this your first time creating a {config.network} channel? (y/n)"):
                self.add_special_bumps()
                self.prepare_plex()
                self.create_toonami_channel()
                if self._confirm(f"Would you like to create a second {config.network} channel? (y/n)"):
                    self.create_second_toonami_channel()
                elif self.platform_type == "dizquetv":
                    self.offer_flex_for_existing_channel()
            else:
                if self._confirm(f"Would you like to create a second {config.network} channel? (y/n)"):
                    self.create_second_toonami_channel()
                elif self.platform_type == "dizquetv":
                    self.offer_flex_for_existing_channel()

    def add_special_bumps(self):
        if self._confirm("Would you like to add special bumps to the lineup? (y/n)"):
            self.logic.add_special_bumps()
            self._wait_for("lineup_v8_bonus", "Adding special bumps...")

    def prepare_plex(self):
        if self._confirm(f"We need to prepare Plex for the {config.network} channel. Would you like to continue? (y/n)"):
            self.logic.create_prepare_plex()
            while not self.logic.is_filtered_complete():
                time.sleep(1)
            self.logic.reset_filter_event()

    def create_toonami_channel(self):
        print(f"It's time to create the {config.network} channel!")
        print(f"Choose a {config.network} version:")
        for i, version in enumerate(self.toonami_versions):
            print(f"{i+1}. {version}")
        
        version_choice = self._safe_input_choice("Enter the number of your choice: ", len(self.toonami_versions))
        version = self.toonami_versions[version_choice - 1]
        channel_number = self.app.safe_input("What channel number would you like to use? ")

        flex_duration = self.app.safe_input(
            "Enter your Flex duration (Minutes:Seconds) for commercial breaks: "
        ).strip()

        # Summarize
        print(f"\nThe settings for the {config.network} channel are:")
        print(f"{config.network} version: {version}")
        print(f"Channel number: {channel_number}")
        print(f"Platform URL: {self.platform_url}")
        print(f"{config.network} library: {self.toonami_library}")
        print(f"Flex duration: {flex_duration or '[Not Provided]'}")

        if self._confirm("Would you like to continue with these settings? (y/n)"):
            if self._confirm(f"We are now ready to create the {config.network} channel. This may take a few minutes. Continue? (y/n)"):
                self.logic.create_toonami_channel(version, channel_number, flex_duration)
                # **Block** the main thread until creation is done
                self._wait_for_filter_event(f"Creating the {config.network} channel...")

                self.logic._set_data("toonami_channel_created", True)

                # If using DizqueTV, confirm whether to apply FLEX to *this* newly created channel
                if self.platform_type == "dizquetv":
                    if self._confirm("Would you like to add FLEX to this new channel now? (y/n)"):
                        self.logic.add_flex(channel_number, flex_duration)
                        self._wait_for_filter_event("Adding FLEX to the new channel...")
                        time.sleep(2)
                        self.channels_with_flex.add(channel_number)

    def create_second_toonami_channel(self):
        print(f"It's time to create the second {config.network} channel!")
        print(f"Choose a {config.network} version:")
        for i, version in enumerate(self.toonami_versions):
            print(f"{i+1}. {version}")
        
        version_choice = self._safe_input_choice("Enter the number of your choice: ", len(self.toonami_versions))
        version = self.toonami_versions[version_choice - 1]
        
        channel_number = self.app.safe_input("What channel number would you like to use? ")
        continue_from_last = self._confirm(f"Would you like to continue from the last episode of the first {config.network} channel? (y/n): ")

        print(f"\nConfirm the settings for the second {config.network} channel:")
        print(f"{config.network} version: {version}")
        print(f"Channel number: {channel_number}")
        print(f"Continue from last episode: {continue_from_last}")

        if not self._confirm("Would you like to continue with these settings? (y/n): "):
            return self.create_second_toonami_channel()

        if self._confirm(f"We need to prepare your second {config.network} channel. Would you like to continue? (y/n): "):
            self.logic.prepare_toonami_channel(continue_from_last, version)
            self._wait_for_filter_event(f"Preparing the second {config.network} channel...")

        flex_duration = self.app.safe_input(
            "Enter your Flex duration (Minutes:Seconds) for commercial breaks: "
        ).strip()

        if self._confirm(f"Would you like to create the second {config.network} channel now? (y/n): "):
            self.logic.create_toonami_channel_cont(version, channel_number, flex_duration)
            self._wait_for_filter_event(f"Creating the second {config.network} channel...")
            print(f"Second {config.network} channel created successfully!")

            if self.platform_type == "dizquetv":
                if self._confirm("Would you like to add FLEX to this new channel now? (y/n)"):
                    self.logic.add_flex(channel_number, flex_duration)
                    self._wait_for_filter_event("Adding FLEX to the second channel...")
                    self.channels_with_flex.add(channel_number)
        elif self.platform_type == "dizquetv":
            self.offer_flex_for_existing_channel()

    def offer_flex_for_existing_channel(self):
        if self._confirm("Would you like to add FLEX to an existing channel? (y/n)"):
            existing_channel = self.app.safe_input("Enter the channel number you want to add FLEX to: ")
            
            if existing_channel in self.channels_with_flex:
                print(f"FLEX was already added to channel {existing_channel} in this session.")
                if not self._confirm("Do you want to add more FLEX to this channel anyway? (y/n)"):
                    return
            
            flex_duration = self.app.safe_input("Enter your FLEX duration (Minutes:Seconds): ")
            self.logic.add_flex(existing_channel, flex_duration)
            self._wait_for_filter_event("Adding FLEX to existing channel...")
            self.channels_with_flex.add(existing_channel)

    # -----------
    # Helper methods
    # -----------

    def _confirm(self, prompt):
        answer = self.app.safe_input(prompt + " ").strip().lower()
        return (answer == 'y')

    def _safe_input_choice(self, prompt, num_choices):
        while True:
            answer = self.app.safe_input(prompt)
            try:
                choice = int(answer)
                if 1 <= choice <= num_choices:
                    return choice
                print("Invalid choice. Please enter a valid number.")
            except ValueError:
                print("Please enter a number.")

    def _wait_for(self, table_name, message):
        print(message)
        while not self.logic._check_table_exists(table_name):
            time.sleep(1)

    def _wait_for_filter_event(self, message):
        print(message)
        wait_counter = 0
        while not self.logic.is_filtered_complete():
            time.sleep(1)
        # Once done, reset
        self.logic.reset_filter_event()

class ErrorDisplay:
    def __init__(self):
        self.error_colors = {
            'CRITICAL': Colors.RED + Colors.BRIGHT,
            'ERROR': Colors.RED,
            'WARNING': Colors.YELLOW,
            'INFO': Colors.BLUE
        }

    def add_error(self, error_data: dict):
        """Display an error message with appropriate formatting"""
        # Get color for error level
        color = self.error_colors.get(error_data['level'], Colors.WHITE)

        # Format timestamp
        timestamp = datetime.fromisoformat(error_data['timestamp']).strftime('%H:%M:%S')

        # Print error message
        print(f"{Colors.CYAN}[{timestamp}]{Colors.RESET} "
              f"{color}[{error_data['level']}] {error_data['source']}: {error_data['message']}{Colors.RESET}")

        # Print details if present
        if error_data.get('details'):
            print(f"{Colors.WHITE}Details: {error_data['details']}{Colors.RESET}")

        # Print suggestion if present
        if error_data.get('suggestion'):
            print(f"{Colors.GREEN}Suggestion: {error_data['suggestion']}{Colors.RESET}")

        # Add separator
        print()

class ClydesApp:
    def __init__(self, network_override: str | None = None):
        self.input_lock = threading.Lock()
        self.logic = LogicController()
        self.status_queue = Queue()
        self.plex_manager = PlexManager(self.logic, self)
        self.folder_manager = FolderManager(self.logic, self)
        self.content_preparer = ContentPreparer(self.logic, self)
        self.toonami_manager = ToonamiManager(self.logic, self)
        self.config = {}
        self.error_display = ErrorDisplay()
        self.logic.subscribe_to_error_messages(self.error_display.add_error)

        # Optional upfront network change via CLI argument
        self.network_override = network_override

        # Subscribe to updates via LogicController
        self.logic.subscribe_to_updates('status_updates', self.handle_status_updates)
        self.logic.subscribe_to_updates('cutless_state', self.handle_cutless_state_update)

        # Defer starting the status printer thread until after early-exit cases
        self.status_thread = None

    def _ensure_status_thread(self):
        if self.status_thread is None:
            self.status_thread = threading.Thread(target=self.status_printer, daemon=True)
            self.status_thread.start()

    def safe_input(self, prompt=""):
        """
        Enforces that only one place in the entire app can read user input at a time.
        Blocks any concurrency on input.
        """
        with self.input_lock:
            return input(prompt)

    def status_printer(self):
        while True:
            status = self.status_queue.get()
            if status is None:  # Stop signal
                break
            if "Idle" not in status:  # Ignore "Idle" status messages
                print(status)

    def load_existing_configurations(self):
        existing_data = {
            "plex_url": self.logic._get_data("plex_url"),
            "plex_token": self.logic._get_data("plex_token"),
            "anime_library": self.logic._get_data("selected_anime_library"),
            "toonami_library": self.logic._get_data("selected_toonami_library"),
            "dizquetv_url": self.logic._get_data("dizquetv_url"),
            "anime_folder": self.logic._get_data("anime_folder"),
            "bump_folder": self.logic._get_data("bump_folder"),
            "working_folder": self.logic._get_data("working_folder"),
        }

        if all(existing_data.values()):
            answer = self.safe_input("Would you like to use your existing folders and Plex Credentials? (y/n): ")
            if answer.strip().lower() == 'y':
                print("Using existing configurations.")
                return True
        return False

    # Define handler methods
    def handle_status_updates(self, data):
        self.status_queue.put(f"Status: {data}")

    def handle_cutless_state_update(self, data):
        is_enabled = data.lower() == 'true' if isinstance(data, str) else bool(data)
        print(f"ClydesApp: Received cutless_state update from LogicController: {is_enabled}")

    def run(self):
        # Handle CLI-provided network override (via main.py extra args)
        if self.network_override:
            name = self.network_override.strip()
            if not name:
                print("Invalid network argument (empty)")
                return
            if self.logic.apply_network(name):
                print(f"Network set to '{name}'. Restarting Clydes...")
                try:
                    os.execv(sys.executable, [sys.executable, sys.argv[0], '--clydes'])
                except Exception as e:
                    print(f"Restart failed ({e}). Please run again: python main.py --clydes")
                return  # Safety
            else:
                print(f"Invalid network '{name}'. Aborting.")
                return

        # Optional advanced path (hidden): enable with environment variables
        # - CB_NETWORK: directly set a network and exit (user re-runs Clydes)
        # - CB_ADVANCED=1: open interactive advanced prompt at startup
        try:
            env_net = os.environ.get('CB_NETWORK')
            if env_net:
                if self.logic.apply_network(env_net):
                    print("Network updated via CB_NETWORK. Restarting Clydes...")
                    try:
                        os.execv(sys.executable, [sys.executable, sys.argv[0], '--clydes'])
                    except Exception as e:
                        print(f"Restart failed ({e}). Please run again: python main.py --clydes")
                    return  # Safety
                else:
                    print("Failed to update network from CB_NETWORK. Proceeding with current settings.")

            adv_flag = os.environ.get('CB_ADVANCED', '').lower() in ('1', 'true', 'yes')
            if adv_flag:
                new_name = self.safe_input("Advanced (optional): Enter network (leave blank to cancel): ").strip()
                if new_name:
                    if self.logic.apply_network(new_name):
                        print("Network updated. Please re-run Clydes to apply changes.")
                        return
                    else:
                        print("Failed to update network. Proceeding with current settings.")
        except Exception as e:
            print(f"Advanced settings skipped due to error: {e}")

        # Start status printer once we're definitively proceeding
        self._ensure_status_thread()

        if not self.load_existing_configurations():
            self.plex_manager.get_plex_creds()
            self.folder_manager.get_folders()
        self.content_preparer.prepare_content()
        CommercialBreakerCLI(cutless_enabled=self.logic.cutless)
        self.toonami_manager.create_toonami_channels()
        print("Clydes has finished running.")

def main(extra_args=None):
    # Support passing a network string after '--' in main.py
    network_override = None
    if isinstance(extra_args, list) and len(extra_args) > 0:
        # Remove stray separator tokens and join the rest
        tokens = [t for t in extra_args if t and t != "--"]
        network_override = " ".join(tokens).strip()
    app = ClydesApp(network_override=network_override)
    app.run()

if __name__ == "__main__":
    main()
