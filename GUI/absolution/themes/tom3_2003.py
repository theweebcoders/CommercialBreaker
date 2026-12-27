"""
TOM 3 — post-Intruder refit, 2003-2004.

The cleaner bridge: blue-silver plating, green telemetry accents, softer
edges. The show got slicker and so did the ship.
"""

from API.utils.FontAssets import text_font_faces


THEME = {
    'slug': 'tom3_2003',
    'name': 'TOM 3 — Refit',
    'era': '2003-2004',
    'default': False,
    'tokens': {
        'bg': '#04101e',
        'bg-alt': 'rgba(8, 22, 38, 0.92)',
        'surface': 'rgba(16, 38, 62, 0.7)',
        'surface-alt': 'rgba(30, 58, 92, 0.55)',
        'fg': '#e6f2ff',
        'fg-dim': '#9fc2dd',
        'accent': '#2ea8ff',
        'accent-2': '#9fe870',
        'danger': '#ff5566',
        'warn': '#ffd166',
        'ok': '#9fe870',
        'border': 'rgba(160, 190, 220, 0.4)',
        'font-display': "'Breaker Display', 'Arial Black', sans-serif",
        'font-body': "'Breaker Text', 'Trebuchet MS', Arial, sans-serif",
        'font-mono': "'Consolas', 'Menlo', monospace",
        'glow-color': 'rgba(46, 168, 255, 0.45)',
        'glow-soft': '0 0 14px rgba(46, 168, 255, 0.3)',
        'text-glow': '0 0 5px rgba(120, 200, 255, 0.55)',
        'title-glow': '0 0 6px #2ea8ff, 0 0 14px #1177cc, 0 0 28px #0a4d88',
        'clip-panel': ('polygon(0 8px, 8px 0, calc(100% - 8px) 0, 100% 8px, '
                       '100% calc(100% - 8px), calc(100% - 8px) 100%, 8px 100%, '
                       '0 calc(100% - 8px))'),
        'clip-button': ('polygon(8px 0, 100% 0, 100% calc(100% - 8px), '
                        'calc(100% - 8px) 100%, 0 100%, 0 8px)'),
        'border-width': '1px',
        'radius': '6px',
        'scanline-opacity': '0.03',
        'scanline-size': '4px',
        'crt-flicker': 'none',
        'bg-pattern': ('radial-gradient(circle at 20% 10%, rgba(46, 168, 255, 0.08) 0, '
                       'transparent 45%), radial-gradient(circle at 85% 80%, '
                       'rgba(159, 232, 112, 0.05) 0, transparent 40%)'),
        'bg-size': 'auto',
        'bg-anim': 'none',
        'letter-display': '0.04em',
    },
    'font_faces': [
        {'family': 'Breaker Display', 'file': 'BreakerDisplay-Regular.ttf'},
    ] + text_font_faces(),
    'extra_css': """
/* The heading face already carries its drawn weight; synthesis closes counters. */
h1.page-title, h2.section-title, .btn.primary {
  font-weight: 400;
  font-synthesis: none;
}
h1.page-title { text-shadow: 0 0 12px var(--glow-color); }
""",
}
