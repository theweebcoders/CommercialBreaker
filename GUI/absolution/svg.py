"""
Generated SVG art for Absolution — original, minimal, theme-aware.

All art is emitted inline so it inherits the active theme via CSS custom
properties (var(--accent) etc.). Original stylized renditions in the
spirit of the Toonami universe — no ripped assets.
"""


def sara_head():
    """S.A.R.A. — the Absolution's diagnostics AI, as a floating holographic
    face: containment ring, minimal feminine features, all theme-lit."""
    return """<svg viewBox="0 0 200 200" role="img" aria-label="S.A.R.A.">
  <defs>
    <radialGradient id="sara-glow" cx="50%" cy="45%" r="60%">
      <stop offset="0%" stop-color="var(--accent)" stop-opacity="0.35"/>
      <stop offset="70%" stop-color="var(--accent)" stop-opacity="0.08"/>
      <stop offset="100%" stop-color="var(--accent)" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <circle cx="100" cy="100" r="96" fill="url(#sara-glow)"/>
  <circle cx="100" cy="100" r="88" fill="none" stroke="var(--border)" stroke-width="1.5"
          stroke-dasharray="4 6"/>
  <circle cx="100" cy="100" r="78" fill="none" stroke="var(--accent)" stroke-width="1" opacity="0.7"/>
  <path d="M 60 78 Q 100 40 140 78 L 140 108 Q 140 150 100 162 Q 60 150 60 108 Z"
        fill="none" stroke="var(--accent)" stroke-width="2" opacity="0.9"/>
  <path d="M 74 96 Q 82 90 90 96" fill="none" stroke="var(--accent)" stroke-width="2.5"
        stroke-linecap="round"/>
  <path d="M 110 96 Q 118 90 126 96" fill="none" stroke="var(--accent)" stroke-width="2.5"
        stroke-linecap="round"/>
  <path d="M 96 112 Q 100 116 104 112" fill="none" stroke="var(--fg-dim)" stroke-width="1.5"
        stroke-linecap="round"/>
  <path d="M 88 132 Q 100 140 112 132" fill="none" stroke="var(--accent)" stroke-width="2"
        stroke-linecap="round"/>
  <line x1="52" y1="100" x2="66" y2="100" stroke="var(--accent-2)" stroke-width="1.5" opacity="0.8"/>
  <line x1="134" y1="100" x2="148" y2="100" stroke="var(--accent-2)" stroke-width="1.5" opacity="0.8"/>
</svg>"""


def clyde():
    """Clyde 49/50 — the Absolution's little maintenance drone. Serves as the
    'working' indicator: CSS bobs him while an operation runs."""
    return """<svg viewBox="0 0 100 100" role="img" aria-label="Clyde">
  <line x1="50" y1="12" x2="50" y2="24" stroke="var(--accent)" stroke-width="2"/>
  <circle cx="50" cy="10" r="3.5" fill="var(--accent-2)"/>
  <circle cx="50" cy="52" r="28" fill="var(--surface-alt)" stroke="var(--accent)" stroke-width="2.5"/>
  <circle cx="50" cy="48" r="11" fill="var(--bg-alt)" stroke="var(--accent)" stroke-width="2"/>
  <circle cx="50" cy="48" r="4.5" fill="var(--accent)"/>
  <path d="M 22 52 Q 12 56 14 66" fill="none" stroke="var(--accent)" stroke-width="2.5"
        stroke-linecap="round"/>
  <path d="M 78 52 Q 88 56 86 66" fill="none" stroke="var(--accent)" stroke-width="2.5"
        stroke-linecap="round"/>
  <path d="M 38 74 Q 50 80 62 74" fill="none" stroke="var(--border)" stroke-width="2"/>
</svg>"""
