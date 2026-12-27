"""Watch uses the tuner lineup, not the set of running studios."""

import io
import json
import re
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError

from API.utils.WebRuntime import WebApplication
from ComBreakDirect.docks.FactoryFloor import FactoryFloor
from GUI.absolution import guide
from GUI.absolution.routes import watch


class WatchLineupTests(unittest.TestCase):
    base = 'http://127.0.0.1:18083/tuner'

    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.app = WebApplication(__name__)
        self.app.register_blueprint(watch.bp)
        self.stack.enter_context(patch.object(guide.config, 'CBDIRECT_BASE_URL', self.base + '/'))
        self.open = self.stack.enter_context(patch.object(guide._opener, 'open'))
        ctx = self.stack.enter_context(patch.object(watch, 'get_context')).return_value
        ctx.platform_type.return_value = 'combreakdirect'
        ctx.active_theme.return_value = {'slug': 'test'}
        ctx.active_guide_skin.return_value = {'slug': 'test'}
        ctx.guide_skins = {}

    def request(self, path, method='GET'):
        return self.app._handle(method, path, {}, b'', '127.0.0.1')

    def test_idle_channels_and_immediate_create_wipe(self):
        directory = self.stack.enter_context(tempfile.TemporaryDirectory())
        floor = FactoryFloor(self.base, storage_path=Path(directory) / 'channels.json')

        def lineup(url, timeout):
            self.assertEqual(url, self.base + '/lineup.json')
            return io.BytesIO(json.dumps(floor.generate_lineup_json('tuner')).encode())

        self.open.side_effect = lineup
        self.assertIn('No Channels', self.request('/watch').body)
        for number in (10, 2):
            floor.store_channel({'number': number, 'name': 'Test', 'programs': []})
        home = self.request('/watch').body
        self.assertEqual(re.findall(r'href="(/watch/[^" ]+)"', home), [
            '/watch/2', '/watch/2/guide', '/watch/10', '/watch/10/guide',
        ])
        for path in ('/watch/2', '/watch/2/guide'):
            page = self.request(path)
            self.assertEqual(page.status, 200)
            self.assertIn('src="/video/2.mp4"', page.body)
            self.assertIn('src="/hls/2/live.m3u8"', page.body)
        with patch.object(watch, '_ffmpeg_path', return_value='ffmpeg'):
            self.assertEqual(self.request('/video/2.mp4', 'HEAD').status, 200)
            floor.channels.clear()
            self.assertEqual(self.request('/video/2.mp4', 'HEAD').status, 404)
            self.assertEqual(self.request('/hls/2/live.m3u8').status, 404)
        self.assertEqual(self.request('/watch/2').headers['Location'], '/watch')
        self.assertIn('No Channels', self.request('/watch').body)

    def test_hls_uses_configured_tuner_not_lineup_url(self):
        self.open.return_value = io.BytesIO(b'[{"GuideNumber":"5","URL":"http://other/5"}]')
        directory = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        (directory / 'live.m3u8').write_text('#EXTM3U')
        with patch.object(watch, '_ffmpeg_path', return_value='ffmpeg'), \
                patch.object(watch.hls, 'lane_dir', return_value=directory) as lane:
            response = self.request('/hls/5/live.m3u8')
            self.assertEqual(response.status, 200)
            self.assertEqual(b''.join(response.body), b'#EXTM3U')
            lane.assert_called_once_with('5', self.base + '/video/channel/5', 'ffmpeg')

    def test_offline_or_unusable_lineup_is_not_empty(self):
        for result in (URLError('offline'), io.BytesIO(b'bad json'),
                       io.BytesIO(b'{"channels":{"active_channels":0,"studios":{}}}'),
                       io.BytesIO(b'[{},null,{"GuideNumber":"../status"}]')):
            with self.subTest(result=result):
                self.open.side_effect = [result]
                self.assertIn('Broadcast Tower Offline', self.request('/watch').body)
