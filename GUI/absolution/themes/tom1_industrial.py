"""
TOM 1 — launch era, 1999.

Rust, rivets, and amber warning lights. The first Absolution bridge was
all industrial plating and hazard stripes — the rawest retrofuture look
Toonami ever had. Display type is Breaker Bars, our original striped display face.
"""

from API.utils.FontAssets import text_font_faces


THEME = {
    'slug': 'tom1_industrial',
    'name': 'TOM 1 — Industrial',
    'era': '1999',
    'default': False,
    'tokens': {
        'bg': '#140d07',
        'bg-alt': 'rgba(26, 16, 8, 0.94)',
        'surface': 'rgba(46, 28, 14, 0.78)',
        'surface-alt': 'rgba(74, 44, 20, 0.6)',
        'fg': '#ffe8cc',
        'fg-dim': '#d9a878',
        'accent': '#ff7a00',
        'accent-2': '#ffc400',
        'danger': '#ff3b30',
        'warn': '#ffc400',
        'ok': '#7dd87d',
        'border': 'rgba(255, 122, 0, 0.45)',
        'font-display': "'Breaker Bars', 'Arial Black', sans-serif",
        'font-body': "'Breaker Text', 'Trebuchet MS', Arial, sans-serif",
        'font-mono': "'Consolas', 'Menlo', monospace",
        'glow-color': 'rgba(255, 122, 0, 0.5)',
        'glow-soft': '0 0 16px rgba(255, 122, 0, 0.35)',
        'text-glow': '0 0 6px rgba(255, 160, 0, 0.6)',
        'title-glow': '0 0 5px #ff7a00, 0 0 12px #ff5500, 0 0 26px #cc3300',
        'clip-panel': ('polygon(0 18px, 18px 0, calc(100% - 18px) 0, 100% 18px, '
                       '100% calc(100% - 18px), calc(100% - 18px) 100%, 18px 100%, '
                       '0 calc(100% - 18px))'),
        'clip-button': ('polygon(10px 0, 100% 0, 100% calc(100% - 10px), '
                        'calc(100% - 10px) 100%, 0 100%, 0 10px)'),
        'border-width': '2px',
        'radius': '0',
        'scanline-opacity': '0.09',
        'scanline-size': '3px',
        'crt-flicker': 'tom1-flicker 7s steps(1) infinite',
        'bg-pattern': ('repeating-linear-gradient(-45deg, rgba(255, 122, 0, 0.05) 0, '
                       'rgba(255, 122, 0, 0.05) 2px, transparent 2px, transparent 26px)'),
        'bg-size': 'auto',
        'bg-anim': 'none',
        'letter-display': '0.1em',
    },
    'font_faces': [
        {'family': 'Breaker Bars', 'file': 'BreakerBars-Regular.ttf'},
    ] + text_font_faces(),
    'extra_css': """
@keyframes tom1-flicker {
  0%, 93%, 100% { opacity: 1; }
  94% { opacity: 0.86; }
  95% { opacity: 1; }
  97% { opacity: 0.92; }
}
""",
}
