"""
TOM 5 — the Adult Swim revival, 2013+.

Near-black broadcast dark, hard neon edges, no scanlines, no nostalgia
filter — the night shift. Sharpest and quietest of the eras.
"""

from API.utils.FontAssets import text_font_faces


THEME = {
    'slug': 'tom5_adultswim',
    'name': 'TOM 5 — Revival',
    'era': '2013+',
    'default': False,
    'tokens': {
        'bg': '#050507',
        'bg-alt': 'rgba(12, 12, 16, 0.95)',
        'surface': 'rgba(18, 18, 24, 0.85)',
        'surface-alt': 'rgba(28, 28, 38, 0.7)',
        'fg': '#f2f2f5',
        'fg-dim': '#9a9aa8',
        'accent': '#00b3ff',
        'accent-2': '#ff2e63',
        'danger': '#ff2e63',
        'warn': '#ffb020',
        'ok': '#2ee6a8',
        'border': 'rgba(0, 179, 255, 0.35)',
        'font-display': "'Breaker Wide', 'Arial Black', sans-serif",
        'font-body': "'Breaker Text', 'Segoe UI', Arial, sans-serif",
        'font-mono': "'Consolas', 'Menlo', monospace",
        'glow-color': 'rgba(0, 179, 255, 0.4)',
        'glow-soft': '0 0 12px rgba(0, 179, 255, 0.25)',
        'text-glow': 'none',
        'title-glow': '0 0 8px rgba(0, 179, 255, 0.7)',
        'clip-panel': 'none',
        'clip-button': ('polygon(6px 0, 100% 0, 100% calc(100% - 6px), '
                        'calc(100% - 6px) 100%, 0 100%, 0 6px)'),
        'border-width': '1px',
        'radius': '2px',
        'scanline-opacity': '0',
        'scanline-size': '4px',
        'crt-flicker': 'none',
        'bg-pattern': 'linear-gradient(180deg, rgba(0, 179, 255, 0.04) 0%, transparent 30%)',
        'bg-size': 'auto',
        'bg-anim': 'none',
        'letter-display': '0.04em',
    },
    'font_faces': [
        {'family': 'Breaker Wide', 'file': 'BreakerWide-Regular.ttf'},
    ] + text_font_faces(),
    'extra_css': """
/* Wide has its own drawn weight and optical spacing. */
h1.page-title, h2.section-title, .btn.primary {
  font-weight: 400;
  font-synthesis: none;
  font-kerning: normal;
}
""",
}
