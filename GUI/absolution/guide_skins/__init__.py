"""
Guide skins — TV-provider looks for the /watch program guide.

A skin is a single .py file in this package exporting a SKIN dict:

    SKIN = {
        'slug': 'tivo',
        'name': 'TiVo',
        'default': False,
        'render': callable(ctx, channel, guide) -> str,   # panel body HTML
        'css': ' ... ',        # skin chrome incl. its canonical entrance animation
        'refresh': 60,         # optional: panel self-refresh seconds (clock/weather)
        'window_hours': 1.5,   # optional: EPG window width (default 3.0)
    }

The guide page is split in two documents so the live video NEVER reloads:
the parent (/watch/<ch>/guide) holds the <video class="gv-video"> plus a
transparent full-viewport iframe; the skin renders into the iframe's panel
document (/watch/<ch>/guide/panel), which is what meta-refreshes.

Geometry contract: the skin's CSS positions BOTH sides —
  body.gv-parent .gv-video { position: fixed; ...coords... }   (the picture)
  .gv-slot { position: fixed; ...same coords... }               (the hole)
and its render() emits a `.gv-slot` element (transparent, optionally with a
bezel border) instead of any <video> tag.

Periodic animations should be phased to wall-clock via negative
animation-delay (see _retro_fx.carousel_delays / stepped_scroll_style) so
each panel refresh lands mid-phase instead of restarting the show.

Helpers in _retro_fx.py (underscore = never discovered as a skin): bevels,
hard shadows, dither, glass sheen, stepped-scroll and carousel math.

Drop a file in, restart, it appears in the skin picker.
"""
