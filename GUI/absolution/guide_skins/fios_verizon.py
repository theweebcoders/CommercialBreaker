"""
FiOS — Verizon's fiber guide, late 2000s.

Canonical behaviors: black glass with red accents, the guide sliding in
as a left sidebar while the picture stays live on the right. The sleek
one of the bunch.
"""

from ..guide import grid
from ..html import esc
from . import _retro_fx as fx


def _render(ctx, channel, guide):
    return f"""
<div class="fi">
  <div class="fi-side">
    <div class="fi-head">
      <span class="fi-brand">fios<span>tv</span></span>
      <span class="fi-chan">CH {esc(channel)}</span>
    </div>
    <div class="fi-grid">{grid(guide)}</div>
    <div class="fi-foot">
      <a href="/watch/{esc(channel)}">Exit Guide</a>
      <a href="/watch">All Channels</a>
    </div>
  </div>
  <div class="gv-slot fi-slot"></div>
</div>"""


_CSS = """
/* FiOS (Verizon) skin — generated from Python */

.fi { position: fixed; inset: 0; display: flex; background: transparent; font-family: 'Breaker Text', 'Verdana', sans-serif; }

/* picture fills everything right of the sidebar; replaced elements keep
   intrinsic width unless told otherwise, so the width is explicit. */
.fi-slot { position: fixed; top: 0; right: 0; bottom: 0; left: max(46vw, 420px); }
body.gv-parent .gv-video {
  top: 0; left: max(46vw, 420px);
  width: calc(100vw - max(46vw, 420px));
  height: 100vh;
  object-fit: contain;
}

.fi-side {
  width: 46vw; min-width: 420px;
  display: flex; flex-direction: column;
  background: linear-gradient(135deg, #16161a 0%, #0a0a0c 100%);
  border-right: 2px solid #e00000;
  box-shadow: 8px 0 34px rgba(0, 0, 0, 0.8);
  animation: fi-slide 0.4s cubic-bezier(0.25, 0.9, 0.3, 1);
  color: #e8e8ea;
}

@keyframes fi-slide { from { transform: translateX(-100%); } to { transform: translateX(0); } }

.fi-head {
  display: flex; align-items: baseline; gap: 18px;
  padding: 18px 22px;
  border-bottom: 1px solid #e00000;
}

.fi-brand { font-size: 1.7rem; font-weight: 700; color: #ffffff; letter-spacing: 0.02em; }
.fi-brand span { color: #e00000; }
.fi-chan { color: #9a9aa0; }

.fi-grid { flex: 1; overflow-y: auto; padding: 12px 16px; }

.fi-foot { display: flex; gap: 20px; padding: 12px 22px; border-top: 1px solid #2c2c30; }
.fi-foot a { color: #e00000; text-decoration: none; font-weight: 600; letter-spacing: 0.05em; }
.fi-foot a:hover { color: #ffffff; }


.fi .g-timebar { position: relative; height: 22px; margin-left: 120px; }
.fi .g-timeslot { position: absolute; color: #9a9aa0; font-size: 0.75rem; font-weight: 600; }

.fi .g-row { display: flex; margin: 4px 0; }

.fi .g-chan {
  flex: 0 0 112px;
  padding: 8px 9px;
  background: #1c1c20;
  border-left: 3px solid #e00000;
  font-weight: 700;
  font-size: 0.85rem;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.fi .g-chan a { color: #e8e8ea; text-decoration: none; }
.fi .g-chan a:hover { color: #e00000; }

.fi .g-lane { position: relative; flex: 1; height: 34px; margin-left: 6px; overflow: hidden; }

.fi .g-cell {
  position: absolute; top: 0; bottom: 0;
  background: #232327;
  border: 1px solid #333338;
  padding: 6px 8px;
  font-size: 0.85rem;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}

.fi .g-cell.now { background: #e00000; border-color: #e00000; color: #ffffff; font-weight: 700; }
"""

SKIN = {
    'slug': 'fios_verizon',
    'name': 'FiOS (Verizon)',
    'default': False,
    'render': _render,
    'css': _CSS,
    'video_mode': 'overlay',  # video sits beside the opaque sidebar, above the iframe
}
