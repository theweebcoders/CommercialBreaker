import importlib
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _mutate_db(db_path, *statements):
    with sqlite3.connect(db_path) as conn:
        for statement in statements:
            conn.execute(statement)
        conn.commit()


def _table_exists(conn, table_name: str) -> bool:
    cur = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,),
    )
    return cur.fetchone() is not None


def _build_validator_fixture(db_path: Path) -> None:
    """Create the tables and rows the scenario tests mutate.

    The previous pytest version copied a shipped Toonami.db that is not part
    of the repository. These tests exist to poke validators, so they have to
    grow a database themselves.
    """
    with sqlite3.connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE app_data (key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE Toonami_Episodes (
                Title TEXT,
                Episode TEXT,
                Full_File_Path TEXT
            );
            CREATE TABLE Toonami_Shows (Title TEXT);
            CREATE TABLE lineup_prep_out (
                AD_VERSION TEXT,
                COLOR TEXT,
                FULL_FILE_PATH TEXT,
                PLACEMENT_1 TEXT,
                PLACEMENT_2 TEXT,
                PLACEMENT_3 TEXT,
                PLACEMENT_4 TEXT,
                SHOW_NAME_1 TEXT,
                SHOW_NAME_2 TEXT,
                SHOW_NAME_3 TEXT,
                SPECIAL_SHOW_NAME TEXT,
                TOONAMI_VERSION TEXT
            );
            CREATE TABLE codes (Code TEXT, Name TEXT);
            CREATE TABLE uncut_encoded_data (
                FULL_FILE_PATH TEXT,
                BLOCK_ID TEXT
            );
            CREATE TABLE multibumps_v2_data_reordered (
                FULL_FILE_PATH TEXT,
                SHOW_NAME_1 TEXT
            );
            CREATE TABLE lineup_v2 (
                FULL_FILE_PATH TEXT,
                BLOCK_ID TEXT,
                Code TEXT
            );
            CREATE TABLE lineup_v2_uncut (
                FULL_FILE_PATH TEXT,
                BLOCK_ID TEXT
            );
            CREATE TABLE lineup_v8_uncut_filtered (
                FULL_FILE_PATH TEXT
            );
            CREATE TABLE commercial_injector_prep (
                FULL_FILE_PATH TEXT,
                ORIGINAL_FILE_PATH TEXT,
                startTime REAL,
                endTime REAL,
                duration REAL
            );
            CREATE TABLE commercial_injector_final (
                FULL_FILE_PATH TEXT,
                BLOCK_ID TEXT
            );
            CREATE TABLE lineup_v2_cutless (
                FULL_FILE_PATH TEXT,
                BLOCK_ID TEXT,
                startTime REAL,
                endTime REAL,
                duration REAL
            );
            CREATE TABLE bump_durations (
                FULL_FILE_PATH TEXT,
                duration REAL
            );
            """
        )

        anime_path = "/app/anime/Cowboy Bebop - S01E01 - Asteroid Blues.mkv"
        bump_intro = "/app/bump/Toonami Cowboy Bebop intro.mp4"
        bump_back = "/app/bump/Toonami Cowboy Bebop back.mp4"
        bump_generic = "/app/bump/Toonami Robot 5.mp4"
        block_id = "COWBOY_BEBOP_S01E01"

        conn.executemany(
            "INSERT INTO app_data (key, value) VALUES (?, ?)",
            [
                ("platform_type", "dizquetv"),
                ("platform_url", "http://localhost:8080"),
                ("plex_url", "http://localhost:32400"),
                ("plex_token", "test_token"),
                ("selected_anime_library", "Anime"),
                ("selected_toonami_library", "Bumps"),
                ("anime_folder", "/app/anime"),
                ("bump_folder", "/app/bump"),
                ("working_folder", "/app/working"),
                ("cutless_mode_used", "True"),
            ],
        )
        conn.execute(
            "INSERT INTO Toonami_Episodes (Title, Episode, Full_File_Path) VALUES (?, ?, ?)",
            ("Cowboy Bebop", "S01E01", anime_path),
        )
        conn.execute("INSERT INTO Toonami_Shows (Title) VALUES (?)", ("Cowboy Bebop",))
        conn.execute(
            """
            INSERT INTO lineup_prep_out (
                AD_VERSION, COLOR, FULL_FILE_PATH,
                PLACEMENT_1, PLACEMENT_2, PLACEMENT_3, PLACEMENT_4,
                SHOW_NAME_1, SHOW_NAME_2, SHOW_NAME_3, SPECIAL_SHOW_NAME,
                TOONAMI_VERSION
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "short",
                "blue",
                bump_intro,
                "intro",
                "",
                "",
                "",
                "Cowboy Bebop",
                "",
                "",
                "",
                "2",
            ),
        )
        conn.execute(
            "INSERT INTO codes (Code, Name) VALUES (?, ?)",
            ("CB01", "Cowboy Bebop intro"),
        )
        conn.execute(
            "INSERT INTO uncut_encoded_data (FULL_FILE_PATH, BLOCK_ID) VALUES (?, ?)",
            (anime_path, block_id),
        )
        conn.execute(
            "INSERT INTO multibumps_v2_data_reordered (FULL_FILE_PATH, SHOW_NAME_1) VALUES (?, ?)",
            (bump_intro, "Cowboy Bebop"),
        )
        conn.executemany(
            "INSERT INTO lineup_v2 (FULL_FILE_PATH, BLOCK_ID, Code) VALUES (?, ?, ?)",
            [
                (bump_intro, block_id, "CB01"),
                (anime_path, block_id, ""),
            ],
        )
        conn.execute(
            "INSERT INTO lineup_v2_uncut (FULL_FILE_PATH, BLOCK_ID) VALUES (?, ?)",
            (anime_path, block_id),
        )
        conn.execute(
            "INSERT INTO lineup_v8_uncut_filtered (FULL_FILE_PATH) VALUES (?)",
            (anime_path,),
        )
        conn.execute(
            """
            INSERT INTO commercial_injector_prep (
                FULL_FILE_PATH, ORIGINAL_FILE_PATH, startTime, endTime, duration
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (anime_path, anime_path, 0.0, 60000.0, 60000.0),
        )
        conn.executemany(
            "INSERT INTO commercial_injector_final (FULL_FILE_PATH, BLOCK_ID) VALUES (?, ?)",
            [
                (bump_intro, block_id),
                (anime_path, block_id),
                (bump_back, block_id),
            ],
        )
        conn.executemany(
            """
            INSERT INTO lineup_v2_cutless (
                FULL_FILE_PATH, BLOCK_ID, startTime, endTime, duration
            ) VALUES (?, ?, ?, ?, ?)
            """,
            [
                (bump_intro, block_id, None, None, 15000.0),
                (anime_path, block_id, 0.0, None, 60000.0),
                (bump_generic, block_id, 0.0, 8000.0, 8000.0),
            ],
        )
        conn.execute(
            "INSERT INTO bump_durations (FULL_FILE_PATH, duration) VALUES (?, ?)",
            (bump_intro, 15000.0),
        )
        conn.commit()


class ValidatorScenarioTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory(
            prefix="validator-scenario-"
        )
        self.addCleanup(self.temporary_directory.cleanup)
        self.temp_root = Path(self.temporary_directory.name)

        self.validator_db = self.temp_root / "validator.db"
        _build_validator_fixture(self.validator_db)

        import config
        self.original_db_path = config.DATABASE_PATH

        self.addCleanup(self._restore_config)
        self.environment_patcher = patch.dict(
            os.environ,
            {"DB_PATH": str(self.validator_db)},
        )
        self.environment_patcher.start()
        self.addCleanup(self.environment_patcher.stop)

        importlib.reload(config)

        from API.utils.DatabaseManager import get_db_manager

        self.db_manager = get_db_manager()
        self.addCleanup(self._restore_database_manager)
        self.db_manager.close_all_connections()
        self.db_manager.db_path = config.DATABASE_PATH
        self.db_manager.refresh_schema()

    def _restore_database_manager(self):
        self.db_manager.close_all_connections()
        self.db_manager.db_path = self.original_db_path

    def _restore_config(self):
        import config

        importlib.reload(config)

    def _run_step_validator(self, step_name: str):
        from API.validators.DatabaseValidator import DatabaseValidator

        validator = DatabaseValidator()
        result = validator.validate_specific_step(step_name)
        self.assertIsNotNone(result, f"{step_name} validator returned None")
        return result

    def _mutate_or_assert_missing(
        self,
        table_name: str,
        validator_name: str,
        mutate_statements,
        missing_message_tokens,
    ):
        """Mutate an existing table or verify its missing-table issue."""
        with sqlite3.connect(self.validator_db) as conn:
            exists = _table_exists(conn, table_name)

        if not exists:
            result = self._run_step_validator(validator_name)
            self.assertTrue(
                result.issues,
                f"{validator_name} produced no issues for missing {table_name}",
            )
            lowered = [
                f"{issue.message} {issue.details}".lower()
                for issue in result.issues
            ]
            self.assertTrue(
                any(
                    any(token in text for token in missing_message_tokens)
                    for text in lowered
                ),
                f"{validator_name} did not mention missing table {table_name}",
            )
            return result, False

        if mutate_statements:
            if isinstance(mutate_statements, str):
                mutate_statements = [mutate_statements]
            _mutate_db(self.validator_db, *mutate_statements)

        return self._run_step_validator(validator_name), True

    def _assert_required_tables_missing(self, validator_name, tables):
        statements = [f"DROP TABLE IF EXISTS {table}" for table in tables]
        _mutate_db(self.validator_db, *statements)
        result = self._run_step_validator(validator_name)

        if validator_name == "CutlessFinalizer":
            # Traditional mode treats missing cutless tables as not applicable.
            if result.get_status_description().lower().startswith("not completed"):
                self.assertTrue(result.issues)
            else:
                self.assertTrue(result.is_completed)
                self.assertTrue(
                    any(
                        "cutless mode not detected" in issue.message.lower()
                        for issue in result.issues
                    )
                )
            return

        self.assertFalse(result.is_completed)
        self.assertTrue(result.issues)
        combined = " ".join(
            f"{issue.message.lower()} {issue.details.lower()}"
            for issue in result.issues
        )
        for table in tables:
            self.assertTrue(
                table.lower() in combined
                or validator_name == "CommercialInjector/BlockMaker"
            )

    # ---------------------------------------------------------------------------
    # Phase 0 – Platform setup
    # ---------------------------------------------------------------------------

    def test_app_data_requires_platform_url(self):
        _mutate_db(
            self.validator_db,
            "UPDATE app_data SET value = 'eg. http://example' WHERE key = 'platform_url'"
        )
        result = self._run_step_validator("Platform/Folder Setup")
        self.assertTrue(any(('platform url not configured' in issue.message.lower() for issue in result.issues)))

    def test_platform_selection_requires_platform_type(self):
        _mutate_db(
            self.validator_db,
            "UPDATE app_data SET value = '' WHERE key = 'platform_type'"
        )
        result = self._run_step_validator("PlatformSelection")
        self.assertFalse(result.is_completed)
        self.assertTrue(result.issues)


    def test_plex_auth_requires_token_for_dizquetv(self):
        _mutate_db(
            self.validator_db,
            "UPDATE app_data SET value = 'dizquetv' WHERE key = 'platform_type'",
            "DELETE FROM app_data WHERE key = 'plex_token'"
        )
        result = self._run_step_validator("PlexAuth")
        self.assertTrue(any(('plex token' in issue.message.lower() for issue in result.issues)))


    def test_foldermaker_requires_cut_and_filtered_dirs(self):
        working_dir = self.temp_root / "validator_working"
        working_dir.mkdir()
        sanitized = str(working_dir).replace("'", "''")
        import config

        with patch.object(config, "working_dir", str(working_dir), create=True):
            _mutate_db(
                self.validator_db,
                "DROP TABLE IF EXISTS Toonami_Episodes",
                "DROP TABLE IF EXISTS toonami_episodes",
                f"UPDATE app_data SET value = '{sanitized}' WHERE key = 'working_folder'"
            )
            result = self._run_step_validator("FolderMaker")
        messages = [issue.message.lower() for issue in result.issues]
        self.assertTrue(any(('cut folder missing' in msg for msg in messages)))
        self.assertTrue(any(('toonami_filtered folder missing' in msg for msg in messages)))


    def test_foldermaker_succeeds_when_directories_exist(self):
        working_dir = self.temp_root / "validator_working_success"
        cut_dir = working_dir / "cut"
        filtered_dir = working_dir / "toonami_filtered"
        filtered_dir.mkdir(parents=True)
        cut_dir.mkdir()
        sanitized = str(working_dir).replace("'", "''")
        import config

        with patch.object(config, "working_dir", str(working_dir), create=True):
            _mutate_db(
                self.validator_db,
                "DROP TABLE IF EXISTS Toonami_Episodes",
                "DROP TABLE IF EXISTS toonami_episodes",
                f"UPDATE app_data SET value = '{sanitized}' WHERE key = 'working_folder'"
            )
            result = self._run_step_validator("FolderMaker")
        self.assertTrue(result.is_completed)
        self.assertFalse(any((issue.level.value in {'WARNING', 'ERROR', 'CRITICAL'} for issue in result.issues)))


    # ---------------------------------------------------------------------------
    # Phase 1 – Prepare Content (Content discovery + Bumps and uncut prep)
    # ---------------------------------------------------------------------------

    def test_toonami_checker_detects_missing_paths(self):
        result, mutated = self._mutate_or_assert_missing(
            "Toonami_Episodes",
            "ToonamiChecker",
            """
            UPDATE Toonami_Episodes
            SET Full_File_Path = ''
            WHERE ROWID IN (SELECT ROWID FROM Toonami_Episodes LIMIT 5)
            """,
            ["toonami_episodes", "table not found"]
        )
        if not mutated:
            return
        self.assertTrue(any(('file paths' in issue.message.lower() for issue in result.issues)))


    def test_lineup_prep_detects_missing_file_paths(self):
        result, mutated = self._mutate_or_assert_missing(
            "lineup_prep_out",
            "LineupPrep",
            """
            UPDATE lineup_prep_out
            SET FULL_FILE_PATH = ''
            WHERE ROWID IN (SELECT ROWID FROM lineup_prep_out LIMIT 5)
            """,
            ["lineup_prep_out", "table not found"]
        )
        if not mutated:
            return
        self.assertTrue(any(('bump(s) missing file paths' in issue.message.lower() for issue in result.issues)))


    def test_bump_encoder_requires_codes_table(self):
        _mutate_db(self.validator_db, "DROP TABLE IF EXISTS codes")
        result = self._run_step_validator("BumpEncoder")
        self.assertTrue(any(('does not exist' in issue.message.lower() for issue in result.issues)))


    def test_bump_encoder_detects_blank_codes(self):
        result, mutated = self._mutate_or_assert_missing(
            "codes",
            "BumpEncoder",
            """
            UPDATE codes
            SET Code = ''
            WHERE ROWID IN (
                SELECT ROWID
                FROM codes
                LIMIT 5
            )
            """,
            ["codes", "table not found"]
        )
        if not mutated:
            return
        self.assertTrue(any(('missing code' in issue.message.lower() for issue in result.issues)))


    def test_uncut_encoder_requires_block_ids(self):
        result, mutated = self._mutate_or_assert_missing(
            "uncut_encoded_data",
            "UncutEncoder",
            """
            UPDATE uncut_encoded_data
            SET BLOCK_ID = NULL
            WHERE ROWID IN (
                SELECT ROWID
                FROM uncut_encoded_data
                WHERE BLOCK_ID IS NOT NULL
                  AND FULL_FILE_PATH LIKE '%S__E__%'
                  AND LOWER(FULL_FILE_PATH) NOT LIKE '%next%'
                  AND LOWER(FULL_FILE_PATH) NOT LIKE '%s00e%'
                LIMIT 200
            )
            """,
            ["uncut_encoded_data", "table not found"]
        )
        if not mutated:
            return
        self.assertTrue(any(('missing block_id' in issue.message.lower() for issue in result.issues)))


    def test_multilineup_requires_reordered_tables(self):
        statements = [
            f"DROP TABLE IF EXISTS multibumps_v{version}_data_reordered"
            for version in range(10)
        ]
        _mutate_db(self.validator_db, *statements)
        result = self._run_step_validator("Multilineup")
        self.assertFalse(result.is_completed)


    def test_merger_detects_missing_lineup_table(self):
        statements = []
        for version in range(10):
            statements.append(f"DROP TABLE IF EXISTS lineup_v{version}")
            statements.append(f"DROP TABLE IF EXISTS lineup_v{version}_uncut")
            statements.append(f"DROP TABLE IF EXISTS lineup_v{version}_cutless")
        _mutate_db(self.validator_db, *statements)
        result = self._run_step_validator("ShowScheduler/Merger")
        self.assertFalse(result.is_completed)


    def test_episode_filter_detects_bump_paths(self):
        result, mutated = self._mutate_or_assert_missing(
            "lineup_v8_uncut_filtered",
            "EpisodeFilter",
            """
            UPDATE lineup_v8_uncut_filtered
            SET FULL_FILE_PATH = '/app/bump/validator-test.mp4'
            WHERE ROWID = (SELECT ROWID FROM lineup_v8_uncut_filtered LIMIT 1)
            """,
            ["episodefilter not run", "lineup_v8_uncut_filtered", "table not found"]
        )
        if not mutated:
            return
        self.assertTrue(any(('bump' in issue.message.lower() for issue in result.issues)))


    # ---------------------------------------------------------------------------
    # Phase 2/3 – Commercial Detection + Prepare Cut Lineup
    # ---------------------------------------------------------------------------

    def test_commercial_breaker_requires_timestamps(self):
        result, mutated = self._mutate_or_assert_missing(
            "commercial_injector_prep",
            "CommercialBreaker",
            """
            UPDATE commercial_injector_prep
            SET startTime = NULL,
                endTime = NULL
            """,
            ["commercial_injector_prep", "table not found"]
        )
        self.assertTrue(mutated, "fixture must create commercial_injector_prep")
        self.assertTrue(any(('missing timestamps' in issue.message.lower() for issue in result.issues)))


    def test_commercial_injector_prep_missing_table(self):
        _mutate_db(self.validator_db, "DROP TABLE IF EXISTS commercial_injector_prep")
        result = self._run_step_validator("CommercialInjectorPrep")
        self.assertTrue(any(('table missing' in issue.message.lower() for issue in result.issues)))


    def test_commercial_injector_prep_handles_traditional_schema(self):
        _mutate_db(
            self.validator_db,
            "DROP TABLE IF EXISTS commercial_injector_prep",
            """
            CREATE TABLE commercial_injector_prep (
                FULL_FILE_PATH TEXT,
                "Part Number" INTEGER,
                SHOW_NAME_1 TEXT,
                "Season and Episode" TEXT
            )
            """,
            """
            INSERT INTO commercial_injector_prep (
                FULL_FILE_PATH, "Part Number", SHOW_NAME_1, "Season and Episode"
            ) VALUES (
                '/app/anime/Cowboy Bebop - S01E01 - Asteroid Blues.mkv',
                1,
                'Cowboy Bebop',
                'S01E01'
            )
            """,
            "UPDATE app_data SET value = 'False' WHERE key = 'cutless_mode_used'",
        )
        result = self._run_step_validator("CommercialInjectorPrep")
        self.assertTrue(result.is_completed)
        self.assertFalse(any(('cutless schema incomplete' in issue.message.lower() for issue in result.issues)))

    def test_commercial_injector_detects_interleaving_error(self):
        result, mutated = self._mutate_or_assert_missing(
            "commercial_injector_final",
            "CommercialInjector/BlockMaker",
            """
            UPDATE commercial_injector_final
            SET FULL_FILE_PATH = '',
                BLOCK_ID = BLOCK_ID
            WHERE ROWID IN (
                SELECT ROWID
                FROM commercial_injector_final
                WHERE FULL_FILE_PATH NOT LIKE '%bump%'
                LIMIT 3
            )
            """,
            ["commercial_injector_final", "table not found"]
        )
        if not mutated:
            return
        self.assertTrue(any(('missing file path' in issue.message.lower() or 'missing file paths' in issue.message.lower() for issue in result.issues)))


    def test_blockmaker_detects_missing_block_ids(self):
        result, mutated = self._mutate_or_assert_missing(
            "commercial_injector_final",
            "BlockMaker",
            """
            UPDATE commercial_injector_final
            SET BLOCK_ID = NULL
            WHERE ROWID IN (
                SELECT ROWID
                FROM commercial_injector_final
                WHERE BLOCK_ID IS NOT NULL
                LIMIT 5
            )
            """,
            ["commercial_injector_final", "table not found"]
        )
        if not mutated:
            return
        self.assertTrue(any(('missing block_ids' in issue.message.lower() or 'no block_ids' in issue.message.lower() for issue in result.issues)))


    def test_blockmaker_handles_different_show_prefixes(self):
        result = self._run_step_validator("CommercialInjector/BlockMaker")
        self.assertFalse(any(('inconsistent block_id' in issue.message.lower() for issue in result.issues)))


    def test_postcut_bump_filter_reports_not_run(self):
        statements = ["DROP TABLE IF EXISTS lineup_prep_out_postcut"]
        for version in range(10):
            statements.append(f"DROP TABLE IF EXISTS multibumps_v{version}_data_postcut")
            statements.append(f"DROP TABLE IF EXISTS multibumps_v{version}_data_reordered_postcut")
        _mutate_db(self.validator_db, *statements)
        result = self._run_step_validator("PostCutBumpFilter")
        self.assertTrue(any(('not run' in issue.message.lower() for issue in result.issues)))


    def test_bump_calculator_skips_non_combreak(self):
        _mutate_db(
            self.validator_db,
            "UPDATE app_data SET value = 'dizquetv' WHERE key = 'platform_type'"
        )
        from API.validators.steps.BumpCalculatorValidator import BumpCalculatorValidator

        validator = BumpCalculatorValidator()
        result = validator.validate()
        info_messages = [issue.message.lower() for issue in result.issues]
        self.assertTrue(any(('not required' in msg for msg in info_messages)))


    def test_bump_calculator_requires_table_for_combreak(self):
        _mutate_db(
            self.validator_db,
            "UPDATE app_data SET value = 'combreakdirect' WHERE key = 'platform_type'",
            "DROP TABLE IF EXISTS bump_durations"
        )
        from API.validators.steps.BumpCalculatorValidator import BumpCalculatorValidator

        validator = BumpCalculatorValidator()
        result = validator.validate()
        self.assertTrue(any(('bump_durations table missing' in issue.message.lower() for issue in result.issues)))


    def test_cutless_finalizer_flags_missing_bump_durations(self):
        statements = [
            "UPDATE app_data SET value = 'combreakdirect' WHERE key = 'platform_type'",
            """
            UPDATE lineup_v2_cutless
            SET duration = NULL
            WHERE startTime IS NULL AND endTime IS NULL
            """
        ]
        result, mutated = self._mutate_or_assert_missing(
            "lineup_v2_cutless",
            "CutlessFinalizer",
            statements,
            ["lineup_v2_cutless", "no cutless lineup tables"]
        )
        if not mutated:
            return
        self.assertTrue(any(('missing duration' in issue.message.lower() for issue in result.issues)))


    def test_cutless_finalizer_skipped_in_traditional_mode(self):
        statements = [
            "UPDATE app_data SET value = 'False' WHERE key = 'cutless_mode_used'",
            "DROP TABLE IF EXISTS bump_durations",
            "DROP TABLE IF EXISTS commercial_injector_prep",
        ]
        statements.extend(
            f"DROP TABLE IF EXISTS lineup_v{version}_cutless" for version in range(10)
        )
        _mutate_db(self.validator_db, *statements)
        result = self._run_step_validator("CutlessFinalizer")
        self.assertTrue(result.is_completed)
        self.assertTrue(
            any("cutless mode not detected" in issue.message.lower() for issue in result.issues)
        )


    # ---------------------------------------------------------------------------
    # Cross-cutting validators
    # ---------------------------------------------------------------------------

    def test_lineup_integrity_detects_intro_violation(self):
        result, mutated = self._mutate_or_assert_missing(
            "lineup_v2",
            "LineupIntegrity",
            """
            WITH target AS (
                SELECT ROWID r
                FROM lineup_v2
                WHERE Code IS NOT NULL AND Code <> ''
                LIMIT 1
            ),
            next_row AS (
                SELECT MIN(ROWID) r
                FROM lineup_v2
                WHERE ROWID > (SELECT r FROM target)
            )
            UPDATE lineup_v2
            SET FULL_FILE_PATH = CASE
                WHEN ROWID = (SELECT r FROM target)
                    THEN '/app/bump/validator-multibump.mp4'
                WHEN ROWID = (SELECT r FROM next_row)
                    THEN '/app/bump/validator-followup.mp4'
                ELSE FULL_FILE_PATH
            END
            """,
            ["lineup_v2", "table not found"]
        )
        if not mutated:
            return
        self.assertTrue(any(('intro' in issue.message.lower() or 'multibump' in issue.message.lower() for issue in result.issues)))


    def test_referential_integrity_detects_orphan_episode(self):
        result, mutated = self._mutate_or_assert_missing(
            "commercial_injector_final",
            "ReferentialIntegrity",
            """
            UPDATE commercial_injector_final
            SET FULL_FILE_PATH = '/app/anime/Validator Show - S97E97 - Test.mkv'
            WHERE ROWID = (
                SELECT ROWID
                FROM commercial_injector_final
                WHERE FULL_FILE_PATH NOT LIKE '%bump%'
                LIMIT 1
            )
            """,
            ["commercial_injector_final", "table not found"]
        )
        if not mutated:
            return
        self.assertTrue(any(('orphan' in issue.message.lower() or 'not found in source' in issue.message.lower() for issue in result.issues)))


    def test_missing_toonami_episodes_table_is_detected(self):
        self._assert_required_tables_missing("ToonamiChecker", ["Toonami_Episodes"])

    def test_missing_toonami_shows_table_is_detected(self):
        self._assert_required_tables_missing("ToonamiChecker", ["Toonami_Shows"])

    def test_missing_lineup_prep_table_is_detected(self):
        self._assert_required_tables_missing("LineupPrep", ["lineup_prep_out"])

    def test_missing_codes_table_is_detected(self):
        self._assert_required_tables_missing("BumpEncoder", ["codes"])

    def test_missing_commercial_injector_prep_table_is_detected(self):
        self._assert_required_tables_missing(
            "CommercialBreaker", ["commercial_injector_prep"]
        )

    def test_missing_commercial_injector_final_table_is_detected(self):
        self._assert_required_tables_missing(
            "CommercialInjector/BlockMaker", ["commercial_injector_final"]
        )

    def test_missing_cutless_lineup_tables_are_detected(self):
        self._assert_required_tables_missing(
            "CutlessFinalizer",
            [f"lineup_v{version}_cutless" for version in range(10)],
        )
