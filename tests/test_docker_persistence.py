"""Exercise the same channel store used by the subprocess and the WebUI fallback."""

import json
import os
from contextlib import ExitStack
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from API.utils.FlagManager import FlagManager
from ComBreakDirect.docks.FactoryFloor import FactoryFloor
from ComBreakDirect.utilities import configuration as paths


class DockerPersistenceTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.app = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.working = self.app / 'working/combreak_direct'
        self.legacy = self.app / 'combreak_direct_data'
        self.channel = {'number': 17, 'programs': [{'title': 'S1E2'}],
                        '_infinite_meta': {'extension_seq': 5}}
        # Mirror example-config.py, including the derived storage value.
        for context in (
            patch.dict(os.environ, {'CBDIRECT_DOCKER': '1'}, clear=True),
            patch.object(FlagManager, 'docker', False),
            patch.object(paths, '_DOCKER_ROOT', self.working),
            patch.object(paths, '_LEGACY_ROOT', self.legacy),
            patch.object(paths.config, '__file__', str(self.app / 'config.py')),
            patch.object(paths.config, 'CBDIRECT_DATA_ROOT', str(self.legacy)),
            patch.object(paths.config, 'CBDIRECT_STORAGE_PATH', str(self.legacy / 'channels.json')),
        ):
            stack.enter_context(context)

    def seed(self, folder, channels):
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / 'channels.json'
        path.write_text(json.dumps({'version': 1, 'channels': channels}))
        return path

    def test_image_environment_with_packaged_config(self):
        repo = Path(__file__).resolve().parents[1]
        shutil.copyfile(repo / 'example-config.py', self.app / 'config.py')
        # Load the image's real marker and start a fresh interpreter like run_server.py,
        # without CLI flags. Empty optional values mimic packaged Compose.
        dockerfile = (repo / 'Dockerfile').read_text()
        image_env = {item for line in dockerfile.replace("\\\n", " ").splitlines()
                     if line.startswith('ENV ') for item in line.split()[1:]}
        self.assertIn('CBDIRECT_DOCKER=1', image_env)
        env = dict(os.environ, PYTHONPATH=str(repo), CBDIRECT_DATA_ROOT='',
                   CBDIRECT_STORAGE_PATH='', DB_DIR=str(self.app / 'data'),
                   DB_PATH=str(self.app / 'data/Toonami.db'),
                   COMMERCIAL_FOLDER=str(self.app / 'commercials'))
        probe = """
from pathlib import Path
from ComBreakDirect.utilities import configuration as paths
paths._DOCKER_ROOT = Path.cwd() / 'working/combreak_direct'
paths._LEGACY_ROOT = Path.cwd() / 'combreak_direct_data'
print(paths.resolve_storage_path(), paths.config.DATABASE_PATH, paths.resolve_commercial_folder(), sep='\\n')
"""
        output = subprocess.check_output([sys.executable, '-c', probe], cwd=self.app,
                                         env=env, text=True, timeout=15)
        self.assertEqual(output.splitlines()[-3:], [str(self.working / 'channels.json'),
                                                   env['DB_PATH'], env['COMMERCIAL_FOLDER']])

    def test_image_and_fallback_share_persistent_lineup(self):
        # LoadingDock can create this directory for temporary segments.
        (self.legacy / 'segments').mkdir(parents=True)
        server = FactoryFloor('http://localhost:8083')
        self.assertEqual(server.storage_path, self.working / 'channels.json')
        server.store_channel(self.channel)
        FlagManager.docker = True
        fallback = FactoryFloor('http://localhost:8083')
        self.assertEqual(fallback.channels, {'17': self.channel})
        self.assertEqual(fallback.storage_path, server.storage_path)
        self.assertFalse((self.legacy / 'channels.json').exists())

    def test_legacy_bind_is_reused_in_place_by_both_hosts(self):
        old = self.seed(self.legacy, {'17': self.channel})
        self.working.mkdir(parents=True)
        for fallback in (False, True):
            FlagManager.docker = fallback
            store = FactoryFloor('http://localhost:8083')
            self.assertEqual(store.storage_path, old)
            self.assertEqual(store.channels, {'17': self.channel})
        self.assertFalse((self.working / 'channels.json').exists())

    def test_conflict_requires_a_choice_even_if_one_store_is_empty(self):
        old = self.seed(self.legacy, {'17': self.channel})
        new = self.seed(self.working, {})
        before = [path.read_bytes() for path in (old, new)]
        for fallback in (False, True):
            FlagManager.docker = fallback
            with self.assertRaisesRegex(RuntimeError, 'CBDIRECT_STORAGE_PATH'):
                paths.resolve_storage_path()
        self.assertEqual([path.read_bytes() for path in (old, new)], before)
        os.environ['CBDIRECT_STORAGE_PATH'] = str(old)
        self.assertEqual(paths.resolve_storage_path(), old)
        del os.environ['CBDIRECT_STORAGE_PATH']
        os.environ['CBDIRECT_DATA_ROOT'] = str(self.working)
        self.assertEqual(paths.resolve_storage_path(), new)

    def test_root_override_and_explicit_filename_take_precedence(self):
        custom = self.app / 'custom'
        filename = self.app / 'elsewhere/my-lineup.json'
        self.seed(self.legacy, {'17': self.channel})
        for fallback in (False, True):
            FlagManager.docker = fallback
            with patch.dict(os.environ, CBDIRECT_DATA_ROOT=str(custom)):
                self.assertEqual(paths.resolve_data_root(), custom)
                self.assertEqual(paths.resolve_storage_path(), custom / 'channels.json')
                os.environ['CBDIRECT_STORAGE_PATH'] = str(filename)
                self.assertEqual(paths.resolve_storage_path(), filename)
                self.assertTrue(filename.parent.is_dir())

    def test_custom_config_paths_survive_image_upgrade(self):
        custom = self.app / 'custom'
        paths.config.CBDIRECT_DATA_ROOT = str(custom)
        paths.config.CBDIRECT_STORAGE_PATH = str(custom / 'saved.json')
        self.assertEqual(paths.resolve_data_root(), custom)
        self.assertEqual(paths.resolve_storage_path(), custom / 'saved.json')

    def test_invalid_mount_never_loads_as_an_empty_store(self):
        old = self.seed(self.legacy, {})
        for content in ('{', '{"version": 1}'):
            old.write_text(content)
            with self.assertRaisesRegex(RuntimeError, 'restore a verified backup'):
                FactoryFloor('http://localhost:8083')
            self.assertEqual(old.read_text(), content)

    def test_native_and_cli_defaults_without_image_marker(self):
        del os.environ['CBDIRECT_DOCKER']
        self.assertEqual(paths.resolve_data_root(), self.legacy)
        self.assertEqual(paths.resolve_storage_path(), self.legacy / 'channels.json')
        FlagManager.docker = True
        self.assertEqual(paths.resolve_storage_path(), self.working / 'channels.json')
