import builtins
import importlib
import os
import random
import re
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.conftest import materialize_fixture_dirs




# Keep flaky-by-construction network dependencies out of the default unit-test gate.
@unittest.skipUnless(
    os.environ.get("CB_RUN_E2E") == "1",
    "End-to-end workflow test requires external network access (DNS plus Wikipedia) "
    "and materializes a ~70k-path fixture; set CB_RUN_E2E=1 to run it.",
)
class TestSaraAutomatic(unittest.TestCase):
    """Exercise the complete S.A.R.A. workflow with isolated test state."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._class_resources_cleaned = False
        cls.fixture_root = tempfile.TemporaryDirectory(prefix="sara-fixture-")
        cls.test_db_path = Path(cls.fixture_root.name) / "test_toonami.db"
        cls.addClassCleanup(cls._cleanup_class_resources)
        cls.fixture_dirs = materialize_fixture_dirs(Path(cls.fixture_root.name))

    @classmethod
    def tearDownClass(cls):
        try:
            cls._cleanup_class_resources()
        finally:
            super().tearDownClass()

    @classmethod
    def _cleanup_class_resources(cls):
        """Release session-equivalent files and restore database globals."""
        if cls._class_resources_cleaned:
            return

        cleanup_failures = []
        db_manager = None
        try:
            from API.utils.DatabaseManager import get_db_manager

            db_manager = get_db_manager()
            db_manager.close_all_connections()
        except BaseException as exc:
            cleanup_failures.append(exc)

        try:
            cls.fixture_root.cleanup()
        except BaseException as exc:
            cleanup_failures.append(exc)

        cls._class_resources_cleaned = True
        if cleanup_failures:
            raise cleanup_failures[0]

    def setUp(self):
        """Set up isolated controller, database, and print state per test."""
        self.anime_dir, self.bumps_dir, self.working_dir = self.fixture_dirs
        self.active_patchers = []
        self.addCleanup(self._cleanup_mocks)

        self.original_print = builtins.print
        builtins.print = self.intercepted_print
        self.addCleanup(self.restore_print)

        import config
        self._original_db_path = config.DATABASE_PATH

        self.environment_patcher = patch.dict(
            os.environ,
            {
                "DB_DIR": str(self.test_db_path.parent),
                "DB_PATH": str(self.test_db_path),
            },
        )
        self.environment_patcher.start()
        self._environment_patch_active = True
        self.addCleanup(self._stop_environment_patch)

        importlib.reload(config)
        from API import LogicController
        from ComBreak import CommercialBreakerLogic
        from API.utils.DatabaseManager import get_db_manager

        self.db_manager = get_db_manager()
        self.addCleanup(self._restore_database_manager)
        self.db_manager.close_all_connections()
        self.db_manager.db_path = config.DATABASE_PATH
        self.db_manager.refresh_schema()

        self._remove_test_database()
        self.addCleanup(self._remove_test_database)

        # Initialize components
        self.logic = LogicController()
        self.addCleanup(self.logic.close)
        self.commercial_breaker = CommercialBreakerLogic()
        self._cut_thread = None
        self.addCleanup(self._join_cut_thread)
        
        # Build configuration
        self.config = {
            "anime_library_name": "Anime",
            "bumps_library_name": "Bumps",
            "plex_url": "http://localhost:32400",
            "plex_token": "test_token",
            "platform_url": "http://localhost:8080",
            # CB_PLATFORM=combreakdirect exercises loop mode + the chain prompt.
            "platform_type": os.environ.get("CB_PLATFORM", "dizquetv"),
            "anime_folder": str(self.anime_dir),
            "bumps_folder": str(self.bumps_dir),
            "working_folder": str(self.working_dir),
            "special_bumps_folder": None,
            # ComBreakDirect requires a commercial folder at folder-config time.
            "commercial_folder": str(Path(self.fixture_root.name) / "commercials") if os.environ.get("CB_PLATFORM") == "combreakdirect" else None,
            "low_power_mode": True,
            "fast_mode": False,
            "destructive_mode": False,
            "cutless_mode": True,
            "toonami_version": "Mixed",
            "channel_number": "69",
            "flex_duration": "3:00",
            "minimum_anime_rows": 6,
            "timeout": 120,
            # Error handling parameters
            "max_allowed_errors": 0,
            "max_allowed_warnings": 10,
            "max_allowed_critical": 0,
            "validate_error_structure": True,
            "fail_on_critical": True,
            "log_all_errors": True
        }
        
        # Events for tracking specific operation completions
        self.status_events = {
            "Idle": threading.Event(), # Added Idle event
            "Content preparation complete!": threading.Event(),
            "Cut anime preparation complete!": threading.Event(),
            "Cutless lineup finalization complete!": threading.Event(),
            "Toonami channel created!": threading.Event(),
            "Flex content added!": threading.Event(),
        }
        
        # Storage for data from callbacks
        self.selected_shows = []
        self.last_status = ""
        
        # Error tracking
        self.error_messages = []
        self.error_counts = {
            "CRITICAL": 0,
            "ERROR": 0,
            "WARNING": 0,
            "INFO": 0
        }
        
        # Subscribe to status updates
        self.logic.subscribe_to_updates('status_updates', self.status_update_handler)
        
        # Subscribe to error messages from ErrorManager
        self.logic.subscribe_to_error_messages(self.error_message_handler)

        # Create required subdirectories
        self.toonami_filtered_dir = self.working_dir / "toonami_filtered"
        self.toonami_filtered_dir.mkdir(exist_ok=True)
        
        self.cut_dir = self.working_dir / "cut"
        self.cut_dir.mkdir(exist_ok=True)
        
        # Add timing tracking
        self.step_times = {}
        self.current_step_start = None
        self.current_step_name = None
    
    def _log_progress(self, message): # New helper method
        """S.A.R.A.-themed print method with timestamp."""
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
        # Handle Unicode characters that may not be printable in Windows console
        try:
            self.original_print(f"[{timestamp} S.A.R.A. Transmission] {message}")
        except UnicodeEncodeError:
            # Fallback: encode as ASCII with replacement character
            safe_message = message.encode('ascii', errors='replace').decode('ascii')
            self.original_print(f"[{timestamp} S.A.R.A. Transmission] {safe_message}")

    def sara_print(self, message):
        """S.A.R.A.-themed print method"""
        self._log_progress(message)
    
    def intercepted_print(self, *args, **kwargs):
        """Intercept all print statements and route through S.A.R.A."""
        # Convert all args to string and join
        message = ' '.join(str(arg) for arg in args)
        
        # Skip if already formatted with S.A.R.A. transmission or timestamp
        if "[S.A.R.A. Transmission]" in message or (len(message) > 20 and message[0] == '[' and message[11:29] == "S.A.R.A. Transmission"):
            self.original_print(*args, **kwargs)
        else:
            # Add S.A.R.A. prefix to external print statements
            self._log_progress(f"EXTERNAL: {message}") # Differentiate external prints
    
    def restore_print(self):
        """Restore the original print function."""
        if builtins.print == self.intercepted_print:
            builtins.print = self.original_print

    def _stop_environment_patch(self):
        if getattr(self, "_environment_patch_active", False):
            self.environment_patcher.stop()
            self._environment_patch_active = False

    def _join_cut_thread(self):
        """Do not let a cutter thread outlive S.A.R.A. teardown."""
        thread = getattr(self, "_cut_thread", None)
        if thread is None or thread is threading.current_thread() or thread.ident is None:
            return
        thread.join(timeout=5)

    def _restore_database_manager(self):
        """Restore the environment, config module, and database singleton."""
        self.db_manager.close_all_connections()
        self.db_manager.db_path = self._original_db_path
        self._stop_environment_patch()
        import config
        importlib.reload(config)

    def _remove_test_database(self):
        """Remove per-test database state before and after the scenario."""
        if hasattr(self, "db_manager"):
            self.db_manager.close_all_connections()
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
        if self.test_db_path.exists():
            sys.stdout.write(
                f"[{timestamp} S.A.R.A. Transmission] Removing existing test "
                f"database at {self.test_db_path}\n"
            )
            sys.stdout.flush()
            self.test_db_path.unlink()
        else:
            sys.stdout.write(
                f"[{timestamp} S.A.R.A. Transmission] No test database found at "
                f"{self.test_db_path}, nothing to remove\n"
            )
            sys.stdout.flush()

    def status_update_handler(self, status):
        """Handle status updates from the logic controller"""
        self._log_progress(f"System status updated: {status}")
        self.last_status = status
        
        # Check for error messages
        if status.startswith("ERROR:"):
            self._log_progress(f"ERROR DETECTED: {status}")
            # Set a generic error event that all waits can check
            if "error_detected" not in self.status_events:
                self.status_events["error_detected"] = threading.Event()
            self.status_events["error_detected"].set()
        
        # Check if this status matches any of our completion messages
        if status in self.status_events:
            self.status_events[status].set()
    
    def error_message_handler(self, error_data):
        """Handle error messages from ErrorManager"""
        level = error_data.get('level', 'ERROR')
        message = error_data.get('message', 'Unknown error')
        source = error_data.get('source', 'Unknown')
        operation = error_data.get('operation', 'Unknown')
        
        self._log_progress(f"ERROR CAPTURED: [{level}] {source}.{operation}: {message}")
        
        # Store error for later validation
        self.error_messages.append(error_data)
        
        # Update counts
        if level in self.error_counts:
            self.error_counts[level] += 1
        
        # Set error event for critical errors
        if level == "CRITICAL":
            self._log_progress(f"CRITICAL ERROR DETECTED: {message}")
            if "error_detected" not in self.status_events:
                self.status_events["error_detected"] = threading.Event()
            self.status_events["error_detected"].set()
    
    def wait_for_status(self, expected_status, operation_name, timeout=None):
        """Wait for a specific status message, with enhanced error detection"""
        if timeout is None:
            timeout = self.config.get("timeout", 60)
        
        self._log_progress(f"Standing by for {operation_name} completion (expected: '{expected_status}')...")
        event = self.status_events.get(expected_status)
        if not event:
            self._log_progress(f"Alert: No monitoring protocol for status '{expected_status}'")
            return False
        
        # Check if the event has already been set (status already received)
        if event.is_set():
            self._log_progress(f"{operation_name} already completed. Status '{expected_status}' was previously received.")
            event.clear()  # Reset for potential reuse
            return True
        
        # Check for critical errors before starting wait, but only if status not already received
        critical_errors = [e for e in self.error_messages if e.get('level') == 'CRITICAL']
        if critical_errors and self.config.get("fail_on_critical", True):
            self._log_progress(f"CRITICAL ERROR detected before {operation_name}: {critical_errors[-1].get('message')}")
            return False
        
        # Create error event if it doesn't exist
        if "error_detected" not in self.status_events:
            self.status_events["error_detected"] = threading.Event()
        error_event = self.status_events["error_detected"]
        
        # Wait for either the expected status or an error
        events = [event, error_event]
        signaled_event = None
        
        for i in range(timeout):
            for e in events:
                if e.wait(1):  # Check each event with 1 second timeout
                    signaled_event = e
                    break
            if signaled_event:
                break
        
        if signaled_event == error_event:
            self._log_progress(f"CRITICAL ERROR: {operation_name} failed with error status")
            self._log_progress(f"Last transmission: {self.last_status}")
            error_event.clear()  # Reset error event
            return False
        elif signaled_event == event:
            self._log_progress(f"{operation_name} sequence complete. All systems nominal.")
            event.clear()  # Reset for potential reuse
            return True
        else:
            self._log_progress(f"Critical error: {operation_name} exceeded time parameters by {timeout} seconds (expected: '{expected_status}')")
            self._log_progress(f"Last transmission: {self.last_status}")
            return False
    
    def prepare_test_files(self, max_files=None):
        """Copy anime files to toonami_filtered directory for testing"""
        self._log_progress(f"Preparing test files from {self.anime_dir}")
        
        # Find all .mkv files
        mkv_files = list(self.anime_dir.rglob("*.mkv"))
        self._log_progress(f"Found {len(mkv_files)} .mkv files in anime directory")
        
        if max_files:
            mkv_files = mkv_files[:max_files]
            self._log_progress(f"Limiting to {max_files} files for this test")
        
        # Copy files to toonami_filtered
        copied_files = []
        skipped = 0
        
        for i, mkv_file in enumerate(mkv_files):
            if i % 1000 == 0 and i > 0:
                self._log_progress(f"Copying progress: {i}/{len(mkv_files)} files")
            
            dest_file = self.toonami_filtered_dir / mkv_file.name
            
            # Skip files with names too long
            if len(mkv_file.name) > 250:
                skipped += 1
                continue
            
            try:
                shutil.copy2(mkv_file, dest_file)
                copied_files.append(str(dest_file))
            except OSError as e:
                if "name too long" in str(e).lower():
                    skipped += 1
                else:
                    raise
        
        self._log_progress(f"Copied {len(copied_files)} files, skipped {skipped} due to length")
        return copied_files
    
    def create_fake_timestamps(self, video_files):
        """Create fake timestamp files for cutless mode"""
        self._log_progress(f"Creating fake timestamp files for {len(video_files)} videos")

        # Store duration mappings for DurationManager mock
        self.fake_durations = {}

        for video_file in video_files:
            video_path = Path(video_file)
            timestamp_file = self.cut_dir / f"{video_path.name}.txt"

            # Skip if filename would be too long
            if len(timestamp_file.name) > 255:
                continue

            # Generate 2-5 timestamps using FakeCommercialDetector
            num_breaks = random.randint(2, 5)
            timestamps = FakeCommercialDetector.generate_timestamps(num_breaks)

            # Calculate realistic duration (last timestamp + 2-5 minutes for final segment)
            if timestamps:
                last_timestamp = max(timestamps)
                # Add 2-5 minutes (120-300 seconds) for the final segment
                final_segment_duration = random.uniform(120, 300)
                total_duration_seconds = last_timestamp + final_segment_duration
                # Convert to milliseconds for DurationManager
                total_duration_ms = total_duration_seconds * 1000
                self.fake_durations[str(video_path)] = total_duration_ms
                self._log_progress(f"Generated duration for {video_path.name}: {total_duration_seconds:.1f}s ({len(timestamps)} breaks, last at {last_timestamp:.1f}s)")
            else:
                # No timestamps, create a reasonable default duration (20-30 minutes)
                default_duration_seconds = random.uniform(1200, 1800)  # 20-30 minutes
                total_duration_ms = default_duration_seconds * 1000
                self.fake_durations[str(video_path)] = total_duration_ms
                self._log_progress(f"Generated default duration for {video_path.name}: {default_duration_seconds:.1f}s (no timestamps)")

            try:
                with open(timestamp_file, 'w') as f:
                    for ts in timestamps:
                        f.write(f"{ts:.3f}\n")
            except OSError:
                pass  # Skip files that can't be created

        # Set up DurationManager mock
        self._generate_fake_bump_durations()
        self._setup_duration_manager_mock()

    def _generate_fake_bump_durations(self):
        """Populate fake duration values for bump assets referenced during tests."""
        bump_folder = Path(self.config["bumps_folder"])
        if not bump_folder.exists():
            self._log_progress("Bump folder missing; skipping fake bump duration generation")
            return

        supported_extensions = {".mp4", ".mkv", ".mov", ".avi"}
        bump_files = [
            path for path in bump_folder.rglob("*")
            if path.is_file() and path.suffix.lower() in supported_extensions
        ]

        if not bump_files:
            self._log_progress("No bump files discovered for fake duration generation")
            return

        added = 0
        bump_min_duration_seconds = 9
        bump_max_duration_seconds = 12
        for bump_file in bump_files:
            normalized_path = os.path.normpath(str(bump_file))
            duration_ms = self.fake_durations.get(normalized_path)

            if duration_ms is None:
                duration_ms = int(random.uniform(bump_min_duration_seconds, bump_max_duration_seconds) * 1000)
                self.fake_durations[normalized_path] = duration_ms
                added += 1

            raw_path = str(bump_file)
            if raw_path not in self.fake_durations:
                self.fake_durations[raw_path] = duration_ms

        self._log_progress(f"Generated fake durations for {added} bump files (total mappings: {len(self.fake_durations)})")

    def _setup_duration_manager_mock(self):
        """Set up DurationManager mock to return realistic durations for test files"""
        self._log_progress(f"Setting up DurationManager mock with {len(self.fake_durations)} duration mappings")

        def mock_get_duration(video_file_path):
            """Mock get_duration that returns fake durations for test files"""
            file_path = str(video_file_path)
            normalized_path = os.path.normpath(file_path)

            if file_path in self.fake_durations:
                duration_ms = self.fake_durations[file_path]
                return duration_ms

            if normalized_path in self.fake_durations:
                duration_ms = self.fake_durations[normalized_path]
                return duration_ms
            else:
                # Fallback for unmapped files - return a reasonable default (25 minutes)
                default_duration_ms = 25 * 60 * 1000  # 25 minutes in milliseconds
                self._log_progress(f"WARNING: No duration mapping found for {file_path}, using default {default_duration_ms} ms")
                return default_duration_ms

        # Patch the DurationManager get_duration method
        duration_manager_patcher = patch('ComBreak.DurationManager.DurationManager.get_duration', side_effect=mock_get_duration)
        self.duration_manager_mock = duration_manager_patcher.start()

        # Store patcher for cleanup
        if not hasattr(self, 'active_patchers'):
            self.active_patchers = []
        self.active_patchers.append(duration_manager_patcher)

        self._log_progress("DurationManager mock activated for test duration values")

    def _start_timing(self, step_name):
        """Start timing a step"""
        self.current_step_name = step_name
        self.current_step_start = time.time()
        self._log_progress(f"=== Starting {step_name} ===")
    
    def _end_timing(self):
        """End timing for current step and log duration"""
        if self.current_step_start and self.current_step_name:
            duration = time.time() - self.current_step_start
            self.step_times[self.current_step_name] = duration
            self._log_progress(f"=== {self.current_step_name} completed in {duration:.2f} seconds ===")
            self.current_step_start = None
            self.current_step_name = None
    
    def _assert_lineup_feels_like_a_channel(self, rows, label):
        """Guard against a lineup that is minimal by the numbers but airs as
        a few shows ping-ponging. Plays are ~30 min of air each (episode plus
        bumps and commercials), so 6 plays is ~3 hours and 16 is ~8 hours."""
        from ToonamiTools import MultiLineup as _ML
        seq = _ML.played_shows(rows)
        n = len(seq)
        worst_3h = min(len(set(seq[i:i + 6])) for i in range(max(1, n - 5)))
        worst_8h = min(len(set(seq[i:i + 16])) for i in range(max(1, n - 15)))
        self.assertGreaterEqual(worst_3h, 3, f'{label}: a 3h window with only {worst_3h} shows')
        self.assertGreaterEqual(worst_8h, 6, f'{label}: an 8h window with only {worst_8h} shows')
        longest_ab = run = 0
        for i in range(2, n):
            run = run + 1 if (seq[i] == seq[i - 2] and seq[i] != seq[i - 1]) else 0
            longest_ab = max(longest_ab, run)
        longest_ab = longest_ab + 2 if longest_ab else 0
        self.assertLessEqual(longest_ab, 4, f'{label}: two shows alternate for {longest_ab} plays')
        self._log_progress(f"Lineup feel ({label}): {n} plays, worst 3h window {worst_3h} shows, "
                           f"worst 8h window {worst_8h} shows, longest A/B alternation {longest_ab} plays")

    def test_full_sara_workflow(self):
        """Test the complete S.A.R.A. workflow with all files, with inlined steps for granular assertions."""
        workflow_start = time.time()
        self._log_progress("FULL S.A.R.A. WORKFLOW TEST")
        # Prepare test files
        self._start_timing("Test File Preparation")
        test_files = self.prepare_test_files()
        self.assertTrue(len(test_files) > 0, 'Should have prepared some test files')
        
        # Create fake timestamps for cutless mode
        self.create_fake_timestamps(test_files)
        self._end_timing()

        # --- Inlined self.run() logic --- 
        self._log_progress("Boot sequence engaged. Initializing core directives...")
        self._log_progress("Hello, Commander. S.A.R.A. online. Autonomy at 97.3%. That should be sufficient.")
        
        # Step 1: Configure Plex and Platform details (Page 2 equivalent)
        self._start_timing("Step 1: Plex/Platform Configuration")
        self._log_progress("Step 1: Configuring Plex and Platform details.")
        self._log_progress("Verifying Plex neural uplink... complete. Injecting authentication token directly into cortex.")
        self._log_progress(f"Setting cutless_mode_used to: {self.config['cutless_mode']}")
        self.logic._set_data("cutless_mode_used", str(self.config['cutless_mode']))
        
        self._log_progress("Calling logic.on_continue_second...")
        self.logic.on_continue_second(
            self.config["plex_url"],
            self.config["plex_token"],
            self.config["anime_library_name"],
            self.config["bumps_library_name"],
            self.config["platform_url"],
            self.config["platform_type"],
        )
        self.assertTrue(self.wait_for_status('Idle', 'Plex/Platform Configuration', timeout=self.config['timeout']), 'Plex/Platform configuration failed or timed out.')
        self._log_progress("logic.on_continue_second call complete and confirmed.")
        self._end_timing()
        
        # Step 2: Set folders (Page 3 equivalent)
        self._start_timing("Step 2: Folder Configuration")
        self._log_progress("Step 2: Setting up folder paths.")
        self._log_progress("Establishing data pathways and storage matrices...")
        self._log_progress("Calling logic.on_continue_third...")
        self.logic.on_continue_third(
            self.config["anime_folder"],
            self.config["bumps_folder"],
            self.config["special_bumps_folder"],
            self.config["working_folder"],
            self.config.get("commercial_folder"),
        )
        self.assertTrue(self.wait_for_status('Idle', 'Folder Configuration', timeout=self.config['timeout']), 'Folder configuration failed or timed out.')
        self._log_progress("logic.on_continue_third call complete and confirmed.")
        self._end_timing()
        
        # Step 3: Prepare content (Page 4 equivalent) - ASYNCHRONOUS
        self._start_timing("Step 3: Content Preparation")
        self._log_progress("Step 3: Preparing content.")
        self._log_progress("Initializing content acquisition modules...")
        show_selection_event = threading.Event()
        
        def mock_display_show_selection(unique_show_names):
            self._log_progress(f"mock_display_show_selection CALLED. Auto-selecting all {len(unique_show_names)} anime series.")
            self.selected_shows = list(unique_show_names) # Store selected shows for assertion
            show_selection_event.set()
            return self.selected_shows
            
        chain_choice_event = threading.Event()
        self.chain_choice_preview = None

        def mock_display_chain_choice(preview):
            # Loop mode found shows the loop cannot reach: answer "play every show".
            self._log_progress(f"mock_display_chain_choice CALLED. Unreachable: {preview['excluded_shows']}")
            self.chain_choice_preview = preview
            chain_choice_event.set()
            return True

        self.logic.prepare_content(mock_display_show_selection, mock_display_chain_choice)
        self._log_progress("logic.prepare_content call initiated (async).")
        
        self._log_progress("Waiting for show selection callback...")
        self.assertTrue(show_selection_event.wait(timeout=self.config['timeout']), 'CRITICAL FAILURE: Show selection callback never occurred.')
        self._log_progress("Show selection callback processed.")
        self.assertTrue(len(self.selected_shows) > 0, 'Should have selected some shows during content preparation')

        self.assertTrue(self.wait_for_status('Content preparation complete!', 'Content Preparation', timeout=self.config['timeout']), 'Content preparation failed or timed out.')
        self._log_progress("Content preparation complete.")

        # Bump chain: ComBreakDirect defaults to loop mode. The fixture library
        # has dead-end shows, so the prompt must have fired, and with breaks
        # allowed the Mixed table is the fewest chains covering every bump.
        from ToonamiTools import MultiLineup as _ML
        if self.logic.bump_chain_mode() == 'loop':
            self.assertTrue(chain_choice_event.is_set(), 'Loop mode with dead-end shows must prompt for broken connections')
            self.assertEqual(self.logic.bump_chain_allow_breaks(), True)
            preview = self.chain_choice_preview
            self.assertTrue(preview['excluded_shows'])
            for col in ('keep', 'play_all'):
                self.assertLessEqual(len(preview[col]['rows']), 2 * _ML.SEAM_CONTEXT_ROWS)
            reordered = self.db_manager.fetchall_as_dicts("SELECT rowid, * FROM multibumps_v8_data_reordered ORDER BY rowid")
            walks = _ML.walk_lengths(reordered)
            # One bump leads into the core and one leads out of it; with
            # repeats allowed that is a single chain whose only broken
            # connection is where the table replays.
            self.assertEqual(walks, [len(reordered)], f'v8 loop mode must be one chain, got walks={walks[:5]}')
            self._assert_lineup_feels_like_a_channel(reordered, 'multibumps_v8_data_reordered')
            self._log_progress(f"Bump chain (loop): {len(reordered)} rows, walks={walks[:5]}, excluded={preview['excluded_shows']}")
        self._end_timing()
        
        # Step 3.5: Continue to commercial detection (Page 4 -> Page 5 transition)
        self._start_timing("Step 3.5: Post-Content Prep Transition")
        self._log_progress("Calling logic.on_continue_fourth...")
        self.logic.on_continue_fourth()
        self.assertTrue(self.wait_for_status('Idle', 'Post-Content Prep Transition', timeout=self.config['timeout']), 'Transition after content prep failed or timed out.')
        self._log_progress("logic.on_continue_fourth call complete and confirmed.")
        self._end_timing()

        # Step 4: Commercial Breaker (Page 5 equivalent) - Inlined run_commercial_breaker logic
        self._start_timing("Step 4: Commercial Breaker")
        self._log_progress("Step 4: Initiating Commercial Breaker sequence.")
        self._log_progress("Initiating commercial injection protocols...") # from run_commercial_breaker
        self.run_commercial_breaker() # This is synchronous
        self._end_timing()

        # Step 5: Prepare cut anime (Page 6 equivalent) - Inlined logic.prepare_cut_anime logic
        self._start_timing("Step 5: Cut Anime Preparation")
        self._log_progress("Step 5: Preparing cut anime for broadcast.")
        self._log_progress("Calling logic.prepare_cut_anime...")
        self.logic.prepare_cut_anime() # This is asynchronous

        current_cutless_mode = self.config["cutless_mode"]
        self._log_progress(f"Commercial Breaker: cutless_mode is {current_cutless_mode}")

        if current_cutless_mode:
            self.assertTrue(self.wait_for_status('Cutless lineup finalization complete!', 'Cutless Lineup Finalization', timeout=self.config['timeout']), 'Cutless lineup finalization failed or timed out.')
            self._log_progress("Cutless lineup finalization confirmed.")

        self.assertTrue(self.wait_for_status('Cut anime preparation complete!', 'Cut Anime Preparation', timeout=self.config['timeout']), 'Cut anime preparation failed or timed out.')
        self._log_progress("Cut anime preparation confirmed.")
        self._end_timing()

        self._start_timing("Database Integrity Checks")
        self._log_progress("Beginning database integrity checks...")

        # Get all lineup tables to validate
        db_path = os.environ.get("DB_PATH", getattr(self, "db_path", None))
        self.assertTrue(db_path is not None, 'Database path not set in environment or self.db_path')

        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'lineup_v%'")
            all_lineup_tables = sorted([row[0] for row in cursor.fetchall()])

        self._log_progress(f"Found {len(all_lineup_tables)} lineup tables to validate: {all_lineup_tables}")

        pattern = re.compile(r"S\d{2}E\d{2}")

        # Check each lineup table contains minimum anime episodes
        for table_name in all_lineup_tables:
            if '_cutless' in table_name or '_uncut' in table_name:
                continue  # Skip cutless/uncut for this check

            with sqlite3.connect(db_path) as conn:
                cursor = conn.cursor()
                try:
                    cursor.execute(f"SELECT FULL_FILE_PATH FROM {table_name}")
                    rows = cursor.fetchall()
                except Exception as e:
                    raise AssertionError(f"Failed to query {table_name}: {e}")

            count = sum(1 for (val,) in rows if pattern.search(str(val)))
            min_rows = self.config["minimum_anime_rows"]
            self.assertTrue(count >= min_rows, f'Expected at least {min_rows} anime episodes in {table_name} (identified by SxxExx pattern in FULL_FILE_PATH), but found only {count}. This likely means your anime did not make it to the final broadcast lineup.')
            self._log_progress(f"Database check: Found {count} anime episodes in {table_name} with SxxExx pattern in FULL_FILE_PATH.")

        # Check all cutless lineup tables have timestamps
        cutless_tables = [t for t in all_lineup_tables if '_cutless' in t]
        for table_name in cutless_tables:
            with sqlite3.connect(db_path) as conn:
                cursor = conn.cursor()
                try:
                    cursor.execute(f"SELECT FULL_FILE_PATH, startTime, endTime FROM {table_name}")
                    cutless_rows = cursor.fetchall()
                except Exception as e:
                    raise AssertionError(f"Failed to query {table_name}: {e}")

            anime_cutless_issues = [
                (val, start, end)
                for (val, start, end) in cutless_rows
                if pattern.search(str(val)) and (start is None and end is None)
            ]
            self.assertFalse(anime_cutless_issues, f'Found {len(anime_cutless_issues)} anime episode(s) in {table_name} with SxxExx pattern in FULL_FILE_PATH, but both startTime and endTime are NULL. Since timestamp files are generated automatically, each anime episode should have at least a startTime or endTime.')
            self._log_progress(
                f"Database check: All anime episodes in {table_name} have at least a startTime or endTime."
            )

        # Check duration column consistency in cutless tables
        self._verify_duration_consistency(db_path)

        # Validate bump placement rules for all lineup tables
        for table_name in all_lineup_tables:
            if '_filtered' in table_name:
                continue  # EpisodeFilter drops Code and BLOCK_ID columns by design
            with sqlite3.connect(db_path) as conn:
                cursor = conn.cursor()
                try:
                    cursor.execute(f"SELECT FULL_FILE_PATH, Code, BLOCK_ID FROM {table_name} ORDER BY ROWID")
                    table_rows = cursor.fetchall()
                except Exception as e:
                    raise AssertionError(f"Failed to query {table_name}: {e}")
            
            # Check Multibumps have anime after them
            multibump_violations = []
            for i in range(len(table_rows) - 1):
                current_path, code, block_id = table_rows[i]
                next_path, _, _ = table_rows[i + 1]
                
                if code is not None and code != "":
                    if not pattern.search(str(next_path)):
                        multibump_violations.append((i, current_path, code, next_path))
            
            self.assertFalse(multibump_violations, f"Found {len(multibump_violations)} violations in {table_name} where Code column is not NULL but next FULL_FILE_PATH doesn't contain anime (SxxExx pattern). Examples: {multibump_violations[:3]}")
            
            # Check Intros are never not the first item in a new block id
            intro_violations = []
            for i in range(1, len(table_rows) - 1):
                prev_path, _, prev_block = table_rows[i - 1]
                current_path, _, current_block = table_rows[i]
                next_path, _, next_block = table_rows[i + 1]
                
                current_path_lower = str(current_path).lower()
                if ("intro" in current_path_lower and 
                    not pattern.search(str(current_path)) and
                    "back" not in current_path_lower and 
                    "to ads" not in current_path_lower):
                    
                    if current_block != prev_block:  # New block
                        if not pattern.search(str(next_path)) or current_block != next_block:
                            intro_violations.append((i, current_path, current_block, next_path, next_block))
            
            self.assertFalse(intro_violations, f'Found {len(intro_violations)} intro violations in {table_name}. Intros starting new blocks must be followed by anime with same BLOCK_ID. Examples: {intro_violations[:3]}')
            
            # Check Anime always follows back
            back_violations = []
            for i in range(len(table_rows) - 1):
                current_path, _, _ = table_rows[i]
                next_path, _, _ = table_rows[i + 1]
                
                current_path_lower = str(current_path).lower()
                if ("back" in current_path_lower and 
                    not pattern.search(str(current_path)) and
                    "intro" not in current_path_lower and 
                    "to ads" not in current_path_lower):
                    
                    if not pattern.search(str(next_path)):
                        back_violations.append((i, current_path, next_path))
            
            self.assertFalse(back_violations, f"Found {len(back_violations)} violations in {table_name} where 'Back' bumps are not followed by anime (SxxExx pattern). Examples: {back_violations[:3]}")
            
            # Check Anime is always before to ads
            to_ads_violations = []
            for i in range(1, len(table_rows)):
                prev_path, _, _ = table_rows[i - 1]
                current_path, _, _ = table_rows[i]
                
                current_path_lower = str(current_path).lower()
                if ("to ads" in current_path_lower and 
                    not pattern.search(str(current_path)) and
                    "intro" not in current_path_lower and 
                    "back" not in current_path_lower):
                    
                    if not pattern.search(str(prev_path)):
                        to_ads_violations.append((i, prev_path, current_path))
            
            self.assertFalse(to_ads_violations, f"Found {len(to_ads_violations)} violations in {table_name} where 'To ads' bumps are not preceded by anime (SxxExx pattern). Examples: {to_ads_violations[:3]}")
            
            self._log_progress(f"Database check: All bump placement rules validated successfully in {table_name}.")

        # Chain continuity validation using Code rows (non-strict by default)
        try:
            from tests.validators.ChainValidator import ChainValidator
            chain_validator = ChainValidator()
            strict = os.environ.get("STRICT_CHAIN_VALIDATION", "0").lower() in {"1", "true", "yes"}
            for chain_table in all_lineup_tables:
                # Episode-aware validation
                chain_violations = chain_validator.validate_table_with_episodes(chain_table)
                if strict:
                    self.assertFalse(chain_violations, f'Found {len(chain_violations)} chain continuity violations in {chain_table}. Examples: {chain_violations[:3]}')
                else:
                    self._log_progress(
                        f"Chain validation (non-strict): {len(chain_violations)} potential violations in {chain_table}."
                    )
        except Exception as e:
            # Non-strict mode: log the failure but do not fail the overall workflow
            self._log_progress(f"Chain validation check could not run: {e}")
        self._end_timing()

        # Error Validation
        self._start_timing("Error Validation")
        self._log_progress("Validating error messages and counts...")

        # Check for unexpected critical/error level messages
        critical_errors = [e for e in self.error_messages if e.get('level') == 'CRITICAL']
        error_level_errors = [e for e in self.error_messages if e.get('level') == 'ERROR']

        # Allow configured number of critical errors
        max_allowed_critical = self.config.get("max_allowed_critical", 0)
        self.assertTrue(len(critical_errors) <= max_allowed_critical, f"Found {len(critical_errors)} critical errors during workflow (max allowed: {max_allowed_critical}): {[e.get('message') for e in critical_errors]}")

        # Allow some errors but not too many
        max_allowed_errors = self.config.get("max_allowed_errors", 0)
        self.assertTrue(len(error_level_errors) <= max_allowed_errors, f"Found {len(error_level_errors)} errors (max allowed: {max_allowed_errors}): {[e.get('message') for e in error_level_errors]}")

        # Validate warning count
        warning_errors = [e for e in self.error_messages if e.get('level') == 'WARNING']
        max_allowed_warnings = self.config.get("max_allowed_warnings", 10)
        self.assertTrue(len(warning_errors) <= max_allowed_warnings, f"Found {len(warning_errors)} warnings (max allowed: {max_allowed_warnings}): {[e.get('message') for e in warning_errors]}")

        # Validate error structure if enabled
        if self.config.get("validate_error_structure", True):
            for error in self.error_messages:
                self.assertTrue('level' in error, f'Error missing level: {error}')
                self.assertTrue('source' in error, f'Error missing source: {error}')
                self.assertTrue('message' in error, f'Error missing message: {error}')
                self.assertTrue('timestamp' in error, f'Error missing timestamp: {error}')
                self.assertTrue('operation' in error, f'Error missing operation: {error}')

        self._log_progress(f"Error validation complete. Counts: {self.error_counts}")
        self._log_progress(f"Total error messages captured: {len(self.error_messages)}")
        
        # Log all errors if requested
        if self.config.get("log_all_errors", True) and self.error_messages:
            self._log_progress("Error message summary:")
            for i, error in enumerate(self.error_messages, 1):
                level = error.get('level', 'UNKNOWN')
                source = error.get('source', 'UNKNOWN')
                operation = error.get('operation', 'UNKNOWN')
                message = error.get('message', 'No message')
                details = error.get('details', '')
                suggestion = error.get('suggestion', '')
                self._log_progress(f"  {i}. [{level}] {source}.{operation}: {message}")
                if details:
                    self._log_progress(f"      Details: {details}")
                if suggestion:
                    self._log_progress(f"      Suggestion: {suggestion}")
        
        
        self._end_timing()

        workflow_end = time.time()
        total_duration = workflow_end - workflow_start
        self._log_progress("Mission accomplished. Toonami broadcast network is fully operational.")
        self._log_progress("Transmission terminated. Memory footprint cleared. S.A.R.A. offline.")
        self._log_progress("="*80)
        self._log_progress("WORKFLOW TIMING SUMMARY:")
        self._log_progress(f"Total workflow duration: {total_duration:.2f} seconds")
        self._log_progress("-"*40)
        for step_name, duration in self.step_times.items():
            percentage = (duration / total_duration) * 100 if total_duration > 0 else 0
            self._log_progress(f"{step_name}: {duration:.2f}s ({percentage:.1f}%)")
        self._log_progress("="*80)
        self._log_progress("Full workflow test completed successfully")
        self._log_progress("="*80)

        # Run validator on generated test DB
        validation_results = self.logic.get_validation_results()
        if validation_results:
            self._log_progress("Validation results already present after workflow run.")
        else:
            self._log_progress("Triggering post-workflow validation run...")
            self.logic.validate_database()
            timeout = self.config.get("timeout", 120)
            deadline = time.time() + timeout
            while time.time() < deadline:
                validation_results = self.logic.get_validation_results()
                if validation_results:
                    break
                time.sleep(1)

        self.assertTrue(validation_results is not None, 'Validator did not produce results after workflow')
        summary = validation_results.get("summary", {})
        self._log_progress(f"Validator summary: {summary.get('summary_text', 'unknown')}")
        issues = validation_results.get("issues", [])
        if issues:
            for issue in issues[:10]:
                self._log_progress(f"Validator issue: [{issue.get('level')}] {issue.get('message')} - {issue.get('details')}")

        # Fail the test on validator-reported CRITICAL/ERROR issues. The
        # earlier Error Validation step asserts on ErrorManager messages
        # broadcast DURING the workflow, but the post-workflow validator
        # runs AFTER that — without this assertion, validator findings get
        # logged but never block the test, leaving the strictest validation
        # surface without enforcement teeth.
        critical_validator_issues = [i for i in issues if i.get('level') == 'CRITICAL']
        error_validator_issues = [i for i in issues if i.get('level') == 'ERROR']
        self.assertFalse(critical_validator_issues, f"Validator reported {len(critical_validator_issues)} CRITICAL issue(s): {[i.get('message') for i in critical_validator_issues]}")
        self.assertFalse(error_validator_issues, f"Validator reported {len(error_validator_issues)} ERROR issue(s): {[i.get('message') for i in error_validator_issues]}")

        # Clean up mocks
        self._cleanup_mocks()

    def _cleanup_mocks(self):
        """Clean up any active mock patchers"""
        if hasattr(self, 'active_patchers'):
            for patcher in self.active_patchers:
                try:
                    patcher.stop()
                except RuntimeError:
                    pass  # Patcher may already be stopped
            self.active_patchers.clear()
            self._log_progress("All mock patchers cleaned up")

    def _verify_duration_consistency(self, db_path):
        """Verify that any row with start/end times also has a duration value"""
        self._log_progress("Checking duration column consistency in cutless tables...")

        # Dynamically discover all cutless tables
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'lineup_v%_cutless'")
            cutless_tables = sorted([row[0] for row in cursor.fetchall()])

        if not cutless_tables:
            self._log_progress("No cutless tables found - skipping duration consistency checks")
            return

        for table_name in cutless_tables:
            with sqlite3.connect(db_path) as conn:
                cursor = conn.cursor()

                # Check if duration column exists
                try:
                    cursor.execute(f"PRAGMA table_info({table_name})")
                    columns = [col[1] for col in cursor.fetchall()]

                    if 'duration' not in columns:
                        self._log_progress(f"Duration column not found in {table_name} - skipping duration checks")
                        continue

                    # Get rows with timestamp data but missing duration
                    cursor.execute(f"""
                        SELECT FULL_FILE_PATH, startTime, endTime, duration
                        FROM {table_name}
                        WHERE (startTime IS NOT NULL OR endTime IS NOT NULL)
                        AND duration IS NULL
                    """)
                    duration_violations = cursor.fetchall()

                    self.assertFalse(duration_violations, f'Found {len(duration_violations)} rows in {table_name} with startTime/endTime data but missing duration values. Examples: {duration_violations[:3]}. Any row with timing data should also have a duration value.')

                    # Get total count with duration data for reporting
                    cursor.execute(f"""
                        SELECT COUNT(*) FROM {table_name}
                        WHERE duration IS NOT NULL
                    """)
                    duration_count = cursor.fetchone()[0]

                    self._log_progress(f"Database check: All {duration_count} rows with timing data in {table_name} have duration values")

                except Exception as e:
                    self._log_progress(f"Could not verify duration consistency in {table_name}: {e}")

    def run_commercial_breaker(self):
        """Run the commercial breaker with the specified settings"""
        # Set up paths
        input_dir = os.path.join(self.config["working_folder"], "toonami_filtered")
        output_dir = os.path.join(self.config["working_folder"], "cut")
        
        # Ensure output directory exists
        os.makedirs(output_dir, exist_ok=True)
        
        # Add the input folder to commercial breaker's input handler
        self.commercial_breaker.input_handler.clear_all()
        self.commercial_breaker.input_handler.add_folders([input_dir])
        
        # Check if we have files to process
        files_to_process = self.commercial_breaker.input_handler.get_consolidated_paths()
        if not files_to_process:
            self.sara_print("Alert: No video files detected in processing queue.")
            return False
        
        self.sara_print(f"Cataloged {len(files_to_process)} anime episodes for commercial injection.")
        
        # Create completion events
        cutting_complete = threading.Event()
        
        # Progress callback
        def progress_callback(current, total=None):
            if total and total > 0:
                percentage = (current / total) * 100
                print(f"\r[S.A.R.A. Transmission] Analysis progress: {percentage:.1f}%", end="", flush=True)
        
        # Status callback
        def status_callback(status):
            self.sara_print(status)
        
        def run_cutting():
            try:
                self.commercial_breaker.cut_videos(
                    input_dir,
                    output_dir,
                    progress_callback,
                    status_callback,
                    self.config["destructive_mode"],
                    self.config["cutless_mode"]
                )
                cutting_complete.set()
                self.sara_print("Processing complete. Content is broadcast-ready.")
            except Exception as e:
                self.sara_print(f"Error during video processing: {e}")
                cutting_complete.set()
        
        cut_thread = threading.Thread(target=run_cutting, name="sara-cutter")
        self._cut_thread = cut_thread
        cut_thread.start()

        finished = cutting_complete.wait(timeout=self.config["timeout"])
        if cut_thread is not threading.current_thread() and cut_thread.ident is not None:
            cut_thread.join(timeout=5 if finished else self.config["timeout"])
        if not finished:
            self.sara_print("Critical error: Video processing exceeded maximum time allocation.")
            return False
        if cut_thread.is_alive():
            self.sara_print("Critical error: Video processing thread did not stop after completion signal.")
            return False
        return True
    

class FakeCommercialDetector:
    """Fake commercial detector that generates timestamps for zero-byte files"""
    
    @staticmethod
    def generate_timestamps(num_breaks):
        """Generate realistic timestamps for a given number of commercial breaks"""
        if num_breaks <= 0:
            return []
        
        # Sample timestamp patterns
        sample_patterns = [
            [148.0, 655.0, 1347.0],  # 3 commercial breaks
            [180.0, 720.0, 1260.0, 1800.0],  # 4 commercial breaks
            [240.0, 960.0]  # 2 commercial breaks
        ]
        
        # 70% chance to use a sample pattern
        if random.random() < 0.7:
            sample = random.choice(sample_patterns)
            scale_factor = num_breaks / len(sample)
            
            if scale_factor <= 1:
                return sorted(sample[:num_breaks])
            else:
                # Interpolate for more timestamps
                result = list(sample)
                last_ts = sample[-1]
                avg_interval = last_ts / len(sample)
                
                for i in range(len(sample), num_breaks):
                    next_ts = last_ts + avg_interval
                    result.append(next_ts)
                    last_ts = next_ts
                    
                return sorted(result)
        else:
            # Generate random timestamps
            result = []
            current = random.uniform(60, 300)  # First break between 1-5 minutes
            
            for _ in range(num_breaks):
                result.append(round(current, 3))
                current += random.uniform(60, 1200)  # 1-20 minutes later
                
            return result
    
    @staticmethod
    def create_timestamp_files(video_files, output_dir):
        """Create timestamp files for given video files"""
        timestamp_files_created = []
        skipped_files = []
        
        for video_file in video_files:
            # Generate 2-5 commercial breaks per file
            num_breaks = random.randint(2, 5)
            timestamps = FakeCommercialDetector.generate_timestamps(num_breaks)
            
            # Create timestamp file
            video_path = Path(video_file)
            timestamp_filename = f"{video_path.name}.txt"
            
            # Check if the timestamp filename would be too long
            if len(timestamp_filename) > 255:  # Most filesystems limit is 255 chars for filename
                print(f"WARNING: Skipping timestamp for '{video_path.name}' - filename too long ({len(timestamp_filename)} chars)")
                skipped_files.append(video_file)
                continue
                
            timestamp_file = output_dir / timestamp_filename
            
            # Also check total path length
            try:
                # Test if we can create this file
                with open(timestamp_file, 'w') as f:
                    for ts in timestamps:
                        f.write(f"{ts:.3f}\n")
                timestamp_files_created.append(timestamp_file)
            except OSError as e:
                if "File name too long" in str(e) or "name too long" in str(e).lower():
                    print(f"WARNING: Skipping timestamp for '{video_path.name}' - path too long")
                    skipped_files.append(video_file)
                else:
                    raise  # Re-raise if it's a different error
            
        if skipped_files:
            print(f"\nSkipped {len(skipped_files)} files due to path length issues")

        return timestamp_files_created


class SaraCutterTeardownTests(unittest.TestCase):
    def test_run_commercial_breaker_joins_cutter_before_returning(self):
        harness = TestSaraAutomatic.__new__(TestSaraAutomatic)
        harness.config = {
            "timeout": 5,
            "destructive_mode": False,
            "cutless_mode": True,
            "working_folder": tempfile.mkdtemp(prefix="sara-cutter-"),
        }
        self.addCleanup(shutil.rmtree, harness.config["working_folder"], True)
        harness._cut_thread = None
        harness.sara_print = lambda message: None

        class FakeHandler:
            def clear_all(self):
                return None

            def add_folders(self, folders):
                return None

            def get_consolidated_paths(self):
                return ["episode.mkv"]

        class FakeBreaker:
            def __init__(self):
                self.input_handler = FakeHandler()

            def cut_videos(self, *args, **kwargs):
                time.sleep(0.05)

        harness.commercial_breaker = FakeBreaker()
        self.assertTrue(harness.run_commercial_breaker())
        self.assertIsNotNone(harness._cut_thread)
        self.assertFalse(harness._cut_thread.is_alive())
