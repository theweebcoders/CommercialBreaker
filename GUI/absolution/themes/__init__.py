"""
Absolution era themes — one module per Toonami generation.

A theme is a single .py file in this package exporting a THEME dict:

    THEME = {
        'slug': 'my_theme',          # unique, used in URLs and persistence
        'name': 'Display Name',
        'era': '2000-2003',
        'default': False,            # exactly one theme should set True
        'tokens': { ... },           # full token contract — see css.py
        'font_faces': [ ... ],       # optional bundled fonts (files in ../fonts/)
        'extra_css': ' ... ',        # optional keyframes / flourishes
    }

Drop a file in, restart, and it appears in the theme picker. No core edits.
"""
