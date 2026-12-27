"""
i-Guide — the Comcast cable box, mid-2000s.

Canonical behaviors: the video keeps playing full screen while the grid
slides up over the bottom third, purple-blue gradient chrome, yellow
selection accents. Pressing Guide on the remote never stopped the show.
"""

from ..guide import grid
from ..html import esc
from . import _retro_fx as fx


def _render(ctx, channel, guide):
    return f"""
<div class="ig">
  <div class="gv-slot ig-slot"></div>
  <div class="ig-panel">
    <div class="ig-head">
      <span class="ig-brand">i-GUIDE</span>
      <span class="ig-chan">Watching CH {esc(channel)}</span>
      <a href="/watch/{esc(channel)}">Exit</a>
      <a href="/watch">Channels</a>
    </div>
    <div class="ig-grid">{grid(guide)}</div>
  </div>
</div>"""


_CSS = """
/* i-Guide (Comcast) skin — generated from Python */

.ig { position: fixed; inset: 0; background: transparent; font-family: 'Breaker Text', 'Verdana', sans-serif; }

/* the picture keeps playing full screen BEHIND the rising guide — the whole
   viewport is the hole; only the panel sheet paints. */
.ig-slot { position: fixed; inset: 0; }
body.gv-parent .gv-video { inset: 0; width: 100vw; height: 100vh; object-fit: contain; }

.ig-panel {
  position: absolute;
  left: 0; right: 0; bottom: 0;
  height: 42vh;
  display: flex;
  flex-direction: column;
  background: linear-gradient(180deg, #2c2254 0%, #1b1440 40%, #120e2e 100%);
  border-top: 3px solid #f0c020;
  box-shadow: 0 -12px 40px rgba(0, 0, 0, 0.8);
  animation: ig-rise 0.4s ease-out;
  color: #e8e4ff;
}

@keyframes ig-rise {
  from { transform: translateY(100%); }
  to   { transform: translateY(0); }
}

.ig-head {
  display: flex;
  align-items: center;
  gap: 22px;
  padding: 10px 22px;
  background: linear-gradient(90deg, #3b2d73 0%, #241b52 100%);
  border-bottom: 1px solid #f0c020;
}

.ig-brand { color: #f0c020; font-weight: 700; letter-spacing: 0.2em; font-size: 1.1rem; }
.ig-chan { color: #cfc8f2; flex: 1; }
.ig-head a { color: #f0c020; text-decoration: none; font-weight: 600; letter-spacing: 0.06em; }
.ig-head a:hover { color: #ffffff; }

.ig-grid { flex: 1; overflow-y: auto; padding: 8px 18px; }

.ig .g-timebar { position: relative; height: 22px; margin-left: 168px; }
.ig .g-timeslot { position: absolute; color: #f0c020; font-size: 0.78rem; font-weight: 700; }

.ig .g-row { display: flex; margin: 4px 0; }

.ig .g-chan {
  flex: 0 0 160px;
  padding: 8px 10px;
  background: linear-gradient(180deg, #2f2566 0%, #1d1545 100%);
  """ + fx.bevel_out('#5a4aa8', '#0d0a24', 1) + """
  font-weight: 700;
  """ + fx.hard_shadow(1, 1) + """
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}

.ig .g-chan a { color: #e8e4ff; text-decoration: none; }
.ig .g-chan a:hover { color: #f0c020; }

.ig .g-lane { position: relative; flex: 1; height: 36px; margin-left: 6px; overflow: hidden; }

.ig .g-cell {
  position: absolute; top: 0; bottom: 0;
  background: #322a63;
  border: 1px solid #4b3d8f;
  padding: 7px 8px;
  font-size: 0.88rem;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}

.ig .g-cell.now { background: #f0c020; border-color: #f0c020; color: #1b1440; font-weight: 700; }
"""

SKIN = {
    'slug': 'iguide_comcast',
    'name': 'i-Guide (Comcast)',
    'default': False,
    'render': _render,
    'css': _CSS,
}
