# Breaker fonts

The Breaker font sources and compiled font files are original CommercialBreaker
assets dedicated to the public domain under CC0 1.0 Universal. You may use,
modify, redistribute, and sell them without asking permission or giving credit.
The full dedication is in [CC0-1.0.txt](CC0-1.0.txt).

## Families

| Family | Purpose | Files |
| --- | --- | --- |
| Breaker Bars | Striped TOM 1 headings | `BreakerBars-Regular.ttf` |
| Breaker Display | Segmented TOM 2 and TOM 3 headings with upright stems and selective diagonals | `BreakerDisplay-Regular.ttf` |
| Breaker Wide | Medium-weight geometric TOM 5 / revival headings with an open A | `BreakerWide-Regular.ttf` |
| Breaker Text | Compact, squared technical body text, guide skins, and ComBreakDirect | `BreakerText-Regular.ttf`, `BreakerText-Medium.ttf`, `BreakerText-SemiBold.ttf`, `BreakerText-Bold.ttf` |

`source/` contains the editable Python glyph geometry and the reproducible font
builder. The glyphs are authored for this project; no third-party font outlines
are inputs to the build. `text_glyphs.py` supplies Text-only letter drawings,
keeping heading symbols independent. Display uses designed stroke interruptions
and letter-specific diagonals, full-height N stems, and repeated-angle M bays.
Its rounded bowls extend slightly beyond the cap and baseline for optical balance.
Both heading faces have their own sidebearings and pair spacing.
Wide has optical spacing for round, upright, and
diagonal neighbors, with distinct L–A separation and interlocking W–A.
Fonts are original designs, not official network
branding or claims of affiliation.

## Character coverage

Every face covers 224 characters: printable ASCII, Latin-1, common typographic
punctuation, euro, selected additional Latin letters, and directional arrows.
Breaker Text has separate lowercase glyphs. Display families map ordinary
lowercase letters to uppercase forms. Characters outside this set use the
browser's system fallback fonts, including Japanese titles.

## Serving

Both HTTP interfaces serve the same checked-in TTF files at `/fonts/<filename>`.
`API/utils/FontAssets.py` owns the font directory, body-weight declarations, and
CSS face generation. Themes select a display face and include `text_font_faces()`.
The 2001 web theme uses installed system fonts for its own typography and declares
Breaker Text for the guide skins. System fallback names do not bundle font files.

Application startup and font serving use the Python standard library. Font build
tools are development dependencies only; users need no compiler, package install,
font service, or network access to load the bundled fonts.

## Building

Run from the repository root. Keep the development environment outside the
checkout so normal source scans do not traverse installed packages.

```sh
python3 -m venv /tmp/commercialbreaker-font-build
/tmp/commercialbreaker-font-build/bin/python -m pip install -r GUI/absolution/fonts/source/requirements.txt
/tmp/commercialbreaker-font-build/bin/python GUI/absolution/fonts/source/build.py
/tmp/commercialbreaker-font-build/bin/python GUI/absolution/fonts/source/build.py --check
/tmp/commercialbreaker-font-build/bin/python GUI/absolution/fonts/source/validate.py
```

The checked-in TTFs are the distribution assets. Commit the editable source and
its corresponding rebuilt fonts together. `--check` verifies that rebuilding
produces the checked-in bytes. `validate.py` checks character coverage, font
metadata, metrics, and outline structure. The builder drops zero-length segments
after TrueType rounding. Path operations leave sub-unit slivers whose presence
varies by CPU, so without that step Linux x86_64 and macOS arm64 would build
different bytes.
