"""Exercise the real font-serving routes without starting media processing."""

import importlib
import pkgutil
import re
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from API.utils.FontAssets import FONT_DIRECTORY, text_font_faces
from API.utils.WebRuntime import WebApplication
from ComBreakDirect.ComBreakDirectServer import ComBreakDirectServer
from GUI.absolution import themes
from GUI.absolution.routes import assets
from tests.test_web_runtime import fetch, running_app


class FontAssetTests(unittest.TestCase):
    def test_theme_stylesheets_and_font_bytes_are_available_on_both_servers(self):
        # Register production routes while keeping the media factory idle.
        direct = ComBreakDirectServer.__new__(ComBreakDirectServer)
        direct.app = WebApplication('font-direct-test')
        direct.host, direct.port = '127.0.0.1', 8083
        direct._setup_routes()
        absolution = WebApplication('font-absolution-test')
        absolution.register_blueprint(assets.bp)

        expected_files = {face['file'] for face in text_font_faces()} | {
            'BreakerBars-Regular.ttf', 'BreakerDisplay-Regular.ttf', 'BreakerWide-Regular.ttf',
        }
        self.assertEqual({p.name for p in FONT_DIRECTORY.glob('*.ttf')}, expected_files)
        with running_app(absolution) as base, running_app(direct.app) as direct_base:
            referenced = set()
            for info in pkgutil.iter_modules(themes.__path__):
                if info.name.startswith('_'):
                    continue
                theme = importlib.import_module(f'{themes.__name__}.{info.name}').THEME
                context = SimpleNamespace(active_theme=lambda: theme)
                with self.subTest(theme=theme['slug']), patch.object(assets, 'get_context', return_value=context):
                    status, body, headers = fetch(f'{base}/theme.css')
                    self.assertEqual(status, 200)
                    self.assertIn('text/css', headers['Content-Type'])
                    css = body.decode()
                    self.assertNotRegex(css, r'https?://')
                    files = set(re.findall(r"url\('/fonts/([^']+)'\)", css))
                    self.assertTrue(files)
                    referenced.update(files)
                    self.assertTrue({f['file'] for f in text_font_faces()} <= files)
            self.assertEqual(referenced, expected_files)
            status, body, _headers = fetch(direct_base + '/')
            self.assertEqual(status, 200)
            landing = body.decode()
            self.assertNotIn('fonts.googleapis.com', landing)
            self.assertNotIn('fonts.gstatic.com', landing)
            self.assertEqual(set(re.findall(r"url\('/fonts/([^']+)'\)", landing)),
                             {face['file'] for face in text_font_faces()})
            for server in (base, direct_base):
                for filename in sorted(expected_files):
                    with self.subTest(server=server, filename=filename):
                        status, body, headers = fetch(f'{server}/fonts/{filename}')
                        self.assertEqual(status, 200)
                        self.assertEqual(body, (FONT_DIRECTORY / filename).read_bytes())
                        self.assertTrue(body.startswith(b'\x00\x01\x00\x00'), 'Expected a TrueType font')
                        self.assertIn('font/ttf', headers['Content-Type'])
                        status, head_body, head_headers = fetch(f'{server}/fonts/{filename}', method='HEAD')
                        self.assertEqual(status, 200)
                        self.assertEqual(head_body, b'')
                        self.assertEqual(int(head_headers['Content-Length']), len(body))
                self.assertEqual(fetch(f'{server}/fonts/missing.ttf')[0], 404)
                self.assertEqual(fetch(f'{server}/fonts/%2e%2e/css.py')[0], 404)


if __name__ == '__main__':
    unittest.main()
