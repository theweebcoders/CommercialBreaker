"""
DirecTV — the Advanced Program Guide, aqua-glass era.

Canon: glassy header banners — a white sheen poured over saturated
receiver blue — embossed silver cell bevels on a navy grid, the yellow
selection BOX (an outline, never a fill; the navy must read through),
italic channel numbers, and the live picture preserved in a preview
quadrant top-right. Fades in like the receiver switching modes.
"""

from ..guide import grid
from ..html import esc
from . import _retro_fx as fx


def _render(ctx, channel, guide):
    return f"""
<div class="dtv">
  <div class="dtv-head">
    <div class="dtv-info">
      <div class="dtv-brand">DIRECT<span class="dtv-globe">&#9678;</span>TV
        <span class="dtv-r">&reg;</span></div>
      <div class="dtv-watching">CH <i>{esc(channel)}</i> &mdash; ADVANCED PROGRAM GUIDE</div>
      <div class="dtv-links">
        <a href="/watch/{esc(channel)}">Exit</a>
        <a href="/watch">Channels</a>
      </div>
    </div>
    <div class="gv-slot dtv-slot"></div>
  </div>
  <div class="dtv-grid">{grid(guide)}</div>
</div>"""


_CSS = f"""
/* DirecTV Advanced Program Guide skin — generated from Python */

.dtv {{
  position: fixed; inset: 0;
  display: flex; flex-direction: column;
  background: linear-gradient(180deg, #0a1e42 0%, #06142e 50%, #040d1f 100%);
  font-family: 'Breaker Text', 'Verdana', sans-serif;
  color: #dce8f8;
  animation: dtv-fade 0.45s ease-out;
}}

@keyframes dtv-fade {{ from {{ opacity: 0; }} to {{ opacity: 1; }} }}

/* --- glass header ------------------------------------------------------------- */

.dtv-head {{
  display: flex;
  height: 30vh;
  min-height: 170px;
  {fx.glass_sheen('#1d55b8', '#0a1e42')}
  border-bottom: 2px solid #7fa8e0;
}}

.dtv-info {{ flex: 1; padding: 26px 34px; }}

.dtv-brand {{
  font-size: 2.1rem;
  font-weight: 700;
  letter-spacing: 0.04em;
  color: #ffffff;
  text-shadow: 0 2px 3px rgba(0, 0, 0, 0.6);
}}

.dtv-globe {{ color: #9cc4ff; }}
.dtv-r {{ color: #7fa8e0; font-size: 0.9rem; vertical-align: super; }}

.dtv-watching {{ color: #cfe0f8; margin-top: 10px; letter-spacing: 0.06em; }}
.dtv-watching i {{ font-style: italic; color: #ffd200; }}

.dtv-links {{ margin-top: 20px; display: flex; gap: 20px; }}
.dtv-links a {{
  color: #ffffff; text-decoration: none; font-weight: 600;
  {fx.glass_sheen('#2a6ed4', '#123268')}
  {fx.bevel_out('#9cc4ff', '#04102a', 1)}
  padding: 8px 20px; border-radius: 4px; letter-spacing: 0.05em;
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.7);
}}

/* --- preview quadrant (hole + parent video geometry) --------------------------- */

.dtv-slot {{
  position: fixed;
  top: 0; right: 0;
  width: 34vw; height: 30vh;
  max-width: 500px;
  border-left: 2px solid #7fa8e0;
  border-bottom: 2px solid #7fa8e0;
}}

body.gv-parent .gv-video {{
  top: 0; right: 0;
  width: 34vw; height: 30vh;
  max-width: 500px;
  object-fit: cover;
}}

/* --- the grid ------------------------------------------------------------------- */

.dtv-grid {{ flex: 1; overflow-y: auto; padding: 14px 26px; }}

.dtv .g-timebar {{
  position: relative; height: 26px; margin-left: 172px;
  {fx.glass_sheen('#16418c', '#0a1e42')}
}}
.dtv .g-timeslot {{
  position: absolute; top: 4px;
  color: #ffffff; font-size: 0.8rem; font-weight: 700;
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.8);
}}

.dtv .g-row {{ display: flex; margin: 5px 0; }}

.dtv .g-chan {{
  flex: 0 0 164px;
  padding: 9px 10px;
  {fx.glass_sheen('#16418c', '#0a2050')}
  {fx.bevel_out('#8aa2c8', '#03102a', 1)}
  font-weight: 700;
  font-style: italic;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}}
.dtv .g-chan a {{ color: #ffffff; text-decoration: none; }}
.dtv .g-chan a:hover {{ color: #ffd200; }}

.dtv .g-lane {{ position: relative; flex: 1; height: 38px; margin-left: 8px; overflow: hidden; }}

.dtv .g-cell {{
  position: absolute; top: 0; bottom: 0;
  background: linear-gradient(180deg, #16418c 0%, #0d2a5e 100%);
  {fx.bevel_out('#5f7cb0', '#03102a', 1)}
  padding: 8px 9px;
  font-size: 0.9rem;
  color: #dce8f8;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}}

/* the canonical yellow selection BOX — outline, never a fill */
.dtv .g-cell.now {{
  outline: 3px solid #ffd200;
  outline-offset: -2px;
  color: #ffffff;
  font-weight: 700;
}}
"""

SKIN = {
    'slug': 'directv',
    'name': 'DirecTV',
    'default': False,
    'render': _render,
    'css': _CSS,
    'video_mode': 'overlay',  # opaque glass chrome — video rides above the iframe
}
