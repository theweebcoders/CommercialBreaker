import importlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


class LogicControllerLifecycleTests(unittest.TestCase):
    def setUp(self):
        import config
        from API.utils.DatabaseManager import get_db_manager

        self.original_db_path = config.DATABASE_PATH
        self.tempdir = tempfile.TemporaryDirectory(prefix="logic-lifecycle-")
        self.addCleanup(self.tempdir.cleanup)
        self.test_db = Path(self.tempdir.name) / "controller.db"

        self.environment = patch.dict(
            os.environ,
            {"DB_DIR": self.tempdir.name, "DB_PATH": str(self.test_db)},
        )
        self.environment.start()
        self.environment_active = True
        self.addCleanup(self._restore_environment)
        importlib.reload(config)

        self.db_manager = get_db_manager()
        self.addCleanup(self._restore_database_manager)
        self.db_manager.close_all_connections()
        self.db_manager.db_path = config.DATABASE_PATH

    def _restore_database_manager(self):
        self.db_manager.close_all_connections()
        self.db_manager.db_path = self.original_db_path

    def _restore_environment(self):
        if self.environment_active:
            self.environment.stop()
            self.environment_active = False
            import config
            importlib.reload(config)

    def _subscription_snapshot(self):
        from API.utils.MessageBroker import get_message_broker

        broker = get_message_broker()
        channels = ("status_updates", "progress_updates", "error_messages")
        return {channel: broker.get_subscriber_count(channel) for channel in channels}

    def test_close_releases_callbacks_subscriptions_and_threads(self):
        from API import LogicController
        from API.utils.FlagManager import FlagManager

        before = self._subscription_snapshot()
        flag_callbacks = len(FlagManager()._cutless_callbacks)
        controller = LogicController()
        unsubscribe = controller.subscribe_to_error_messages(lambda _error: None)
        threads = [controller._message_handler_thread, controller._error_handler_thread]
        with controller._subscription_lock:
            threads.extend(
                thread
                for _queue, _event, thread in controller._external_error_subscriptions
            )

        controller.close()
        unsubscribe()  # The returned cleanup remains idempotent after close().

        self.assertEqual(self._subscription_snapshot(), before)
        self.assertEqual(len(FlagManager()._cutless_callbacks), flag_callbacks)
        self.assertTrue(all(not thread.is_alive() for thread in threads))

    def test_constructor_failure_releases_partial_resources(self):
        from API.FrontEndLogic import LogicController
        from API.utils.FlagManager import FlagManager

        before = self._subscription_snapshot()
        flag_callbacks = len(FlagManager()._cutless_callbacks)
        with patch.object(
            LogicController,
            "_setup_error_handling",
            side_effect=RuntimeError("forced initialization failure"),
        ):
            with self.assertRaisesRegex(RuntimeError, "forced initialization failure"):
                LogicController()

        self.assertEqual(self._subscription_snapshot(), before)
        self.assertEqual(len(FlagManager()._cutless_callbacks), flag_callbacks)

    def test_close_does_not_swallow_constructor_error_when_thread_never_starts(self):
        from API.FrontEndLogic import LogicController

        def fail_to_start(self):
            raise RuntimeError("thread start failed")

        with patch("threading.Thread.start", fail_to_start):
            with self.assertRaisesRegex(RuntimeError, "thread start failed"):
                LogicController()

    def test_on_continue_second_keeps_plex_url_ahead_of_library_names(self):
        from API import LogicController
        from API.utils.FlagManager import FlagManager

        controller = LogicController()
        self.addCleanup(controller.close)
        with patch.object(FlagManager, "evaluate_platform_compatibility", return_value=False):
            controller.on_continue_second(
                "http://localhost:32400",
                "test_token",
                "Anime",
                "Bumps",
                "http://localhost:8080",
                "dizquetv",
            )

        self.assertEqual(controller._get_data("plex_url"), "http://localhost:32400")
        self.assertEqual(controller._get_data("plex_token"), "test_token")
        self.assertEqual(controller._get_data("selected_anime_library"), "Anime")
        self.assertEqual(controller._get_data("selected_toonami_library"), "Bumps")
        self.assertEqual(controller._get_data("platform_url"), "http://localhost:8080")
        self.assertEqual(controller._get_data("platform_type"), "dizquetv")


if __name__ == "__main__":
    unittest.main()
