"""
TOM 2 — the Absolution bridge, 2000-2003.

Deep-navy space, cyan hologram glow, angular cut-corner panels, the slow
diagonal grid drifting like a starfield readout. The default theme, and
the direct descendant of the interface's original look — this IS the ship
the web UI is named after.
"""

from API.utils.FontAssets import text_font_faces


THEME = {
    'slug': 'tom2_absolution',
    'name': 'TOM 2 — Absolution',
    'era': '2000-2003',
    'default': True,
    'tokens': {
        # Colors
        'bg': '#000924',
        'bg-alt': 'rgba(0, 18, 40, 0.92)',
        'surface': 'rgba(0, 30, 60, 0.72)',
        'surface-alt': 'rgba(0, 50, 100, 0.55)',
        'fg': '#d6f7ff',
        'fg-dim': '#a5f3fc',
        'accent': '#00ccff',
        'accent-2': '#ffd700',
        'danger': '#ff5566',
        'warn': '#ffcc00',
        'ok': '#33ff99',
        'border': 'rgba(0, 140, 255, 0.45)',
        # Fonts — bundled via font_faces below; stacks degrade gracefully
        'font-display': "'Breaker Display', 'Arial Black', sans-serif",
        'font-body': "'Breaker Text', 'Trebuchet MS', Arial, sans-serif",
        'font-mono': "'Consolas', 'Menlo', monospace",
        # Glow
        'glow-color': 'rgba(0, 255, 255, 0.5)',
        'glow-soft': '0 0 18px rgba(0, 140, 255, 0.35)',
        'text-glow': '0 0 6px rgba(0, 255, 255, 0.6)',
        'title-glow': '0 0 5px #00ccff, 0 0 10px #0099ff, 0 0 20px #0066ff, 0 0 40px #003399',
        # Shape — the cut-corner sci-fi bevels
        'clip-panel': ('polygon(0 12px, 12px 0, calc(100% - 12px) 0, 100% 12px, '
                       '100% calc(100% - 12px), calc(100% - 12px) 100%, 12px 100%, '
                       '0 calc(100% - 12px))'),
        'clip-button': ('polygon(14px 0, 100% 0, 100% calc(100% - 14px), '
                        'calc(100% - 14px) 100%, 0 100%, 0 14px)'),
        'border-width': '1px',
        'radius': '4px',
        # FX
        'scanline-opacity': '0.05',
        'scanline-size': '3px',
        'crt-flicker': 'none',
        'bg-pattern': ('linear-gradient(45deg, rgba(0, 140, 255, 0.18) 1px, transparent 1px), '
                       'linear-gradient(-45deg, rgba(0, 140, 255, 0.26) 1px, transparent 1px)'),
        'bg-size': '30px 30px',
        'bg-anim': 'tom2-grid-scroll 20s linear infinite',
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

@keyframes tom2-grid-scroll {
  0%   { background-position: 0 0, 0 0; }
  100% { background-position: 60px 60px, 60px 60px; }
}

/* The Absolution's gold — for the rare shimmer accent (subtitles, S.A.R.A. callouts) */
.gold-shimmer {
  background: linear-gradient(90deg, #8B7355 0%, #D4AF37 20%, #FFD700 40%,
              #FFED4E 50%, #FFD700 60%, #D4AF37 80%, #8B7355 100%);
  background-size: 200% auto;
  -webkit-background-clip: text;
  background-clip: text;
  -webkit-text-fill-color: transparent;
  animation: tom2-gold-shimmer 3s linear infinite;
}

@keyframes tom2-gold-shimmer {
  0%   { background-position: -200% center; }
  100% { background-position: 200% center; }
}
""",
}
