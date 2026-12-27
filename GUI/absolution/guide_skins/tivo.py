"""
TiVo — early Series 1/2 TiVo Central, done right this time.

Canon (avid.wiki, era screenshots): the Central screen is GREEN — a bright
friendly field split by a big sweeping curve, whimsical factory/character
art in the outer zone, a left menu list with the yellow selection bar, and
the live picture tucked top-right. Starring an original rendition of the
mascot: a black anthropomorphic TV with four-color blocky lettering on his
face — ours spells TOOM (in-universe, per 先輩) — a white smile, two
out-of-phase wiggling antennae, and little feet.

Sound effects are impossible without JavaScript; the bloops live in your
heart.
"""

from ..guide import grid
from ..html import esc
from ..wasm import boop_glue
from . import _retro_fx as fx


def _tivo_guy(size=150):
    """The TOOM guy — layered original SVG. Groups ant-l/ant-r are animated
    by the skin CSS (transform-box: fill-box makes the origins behave)."""
    return f"""<svg viewBox="0 0 240 300" width="{size}" height="{int(size * 1.25)}"
     class="tivo-guy" role="img" aria-label="TOOM guy">
  <g class="ant-l">
    <path d="M 82 70 C 74 46 62 34 48 24" fill="none" stroke="#141414"
          stroke-width="9" stroke-linecap="round"/>
    <circle cx="46" cy="21" r="11" fill="#141414"/>
  </g>
  <g class="ant-r">
    <path d="M 158 70 C 166 46 178 34 192 24" fill="none" stroke="#141414"
          stroke-width="9" stroke-linecap="round"/>
    <circle cx="194" cy="21" r="11" fill="#141414"/>
  </g>
  <g class="feet">
    <rect x="62" y="234" width="46" height="30" rx="14" fill="#2a2a2a"
          transform="rotate(-8 85 249)"/>
    <rect x="132" y="234" width="46" height="30" rx="14" fill="#2a2a2a"
          transform="rotate(8 155 249)"/>
  </g>
  <rect x="30" y="64" width="180" height="176" rx="36" fill="#141414"
        stroke="#333333" stroke-width="3"/>
  <rect x="52" y="86" width="136" height="112" rx="24" fill="#3a3a3a"/>
  <rect x="58" y="92" width="124" height="34" rx="17" fill="#ffffff" opacity="0.10"/>
  <g class="wordmark" stroke-linecap="square">
    <g fill="#f5c518">
      <rect x="66" y="128" width="26" height="9"/>
      <rect x="75" y="128" width="9" height="34"/>
    </g>
    <circle cx="111" cy="145" r="14" fill="none" stroke="#e03c31" stroke-width="9"/>
    <circle cx="143" cy="145" r="14" fill="none" stroke="#00b050" stroke-width="9"/>
    <path d="M 163 162 V 130 L 172 148 L 181 130 V 162" fill="none"
          stroke="#3a7bd5" stroke-width="8" stroke-linejoin="round"/>
  </g>
  <path d="M 88 176 Q 120 198 152 176" fill="none" stroke="#ffffff"
        stroke-width="8" stroke-linecap="round"/>
</svg>"""


_MENU = [
    ('Now Playing', '/watch', False),
    ('Watch Live TV', None, False),          # per-channel link filled at render
    ('Program Guide', '#', True),
    ('Pick Programs to Record', None, False),
    ('Messages &amp; Setup', None, False),
]


def _menu_items(channel):
    items = []
    for label, href, selected in _MENU:
        if label == 'Watch Live TV':
            href = f'/watch/{channel}'
        classes = 'tc-item sel' if selected else 'tc-item'
        arrow = '<span class="tc-arrow">&#9654;</span>' if selected else ''
        if href and href != '#':
            items.append(f'<a class="{classes}" href="{esc(href)}">{label}{arrow}</a>')
        else:
            items.append(f'<span class="{classes}">{label}{arrow}</span>')
    return ''.join(items)


def _factory_art():
    """The whimsy zone: a little conveyor of TOOM guys rolling off the line."""
    guys = ''.join(
        f'<span class="tc-mini" style="animation-delay: {-i * 2.4}s;">'
        f'{_tivo_guy(size=44)}</span>'
        for i in range(3)
    )
    return (f'<div class="tc-factory">'
            f'<div class="tc-belt">{guys}</div>'
            f'<div class="tc-belt-track"></div>'
            f'</div>')


def _render(ctx, channel, guide):
    return f"""
<div class="tc">
  <svg class="tc-curve" viewBox="0 0 100 100" preserveAspectRatio="none">
    <path d="M 62 0 C 46 30 46 70 62 100 L 100 100 L 100 0 Z" fill="#4fc46f"/>
    <path d="M 62 0 C 46 30 46 70 62 100" fill="none" stroke="#ffffff"
          stroke-width="1.2" opacity="0.7"/>
  </svg>
  <div class="tc-head">
    {_tivo_guy()}
    <div class="tc-title">Absolution Central<span class="tc-tm">&reg;</span></div>
  </div>
  <div class="tc-menu">
    {_menu_items(esc(channel))}
  </div>
  <div class="gv-slot tc-slot"></div>
  <div class="tc-guide">
    {grid(guide)}
  </div>
  {_factory_art()}
  <div class="tc-foot">Press GUIDE again to return &middot; CH {esc(channel)}</div>
</div>"""


_CSS = f"""
/* TiVo Central guide skin — generated from Python */

.tc {{
  position: fixed;
  inset: 0;
  background: linear-gradient(180deg, #00a24b 0%, #008f42 55%, #007a38 100%);
  font-family: 'Breaker Text', 'Verdana', 'Trebuchet MS', sans-serif;
  overflow: hidden;
  animation: tc-zip 0.35s cubic-bezier(0.2, 0.8, 0.3, 1);
}}

@keyframes tc-zip {{
  0%   {{ transform: translateX(-100%); opacity: 0.4; }}
  70%  {{ transform: translateX(2%); }}
  100% {{ transform: translateX(0); opacity: 1; }}
}}

/* the big curve dividing menu zone from the whimsy zone */
.tc-curve {{
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  z-index: 0;
}}

/* --- header with the guy ------------------------------------------------------ */

.tc-head {{
  position: absolute;
  top: 3vh; left: 3vw;
  display: flex;
  align-items: center;
  gap: 22px;
  z-index: 2;
}}

.tc-title {{
  font-size: 2.4rem;
  font-weight: 700;
  color: #ffffff;
  text-shadow: 2px 3px 0 rgba(0, 60, 25, 0.55);
  letter-spacing: 0.01em;
}}

.tc-tm {{ font-size: 0.9rem; vertical-align: super; }}

/* the guy: antennae wiggle out of phase, whole body idles on a bob */
.tivo-guy {{ animation: tc-bob 2.6s ease-in-out infinite; }}
.tivo-guy .ant-l, .tivo-guy .ant-r {{
  transform-box: fill-box;
  transform-origin: bottom center;
}}
.tivo-guy .ant-l {{ animation: tc-wiggle 1.8s ease-in-out infinite; }}
.tivo-guy .ant-r {{ animation: tc-wiggle 1.8s ease-in-out infinite; animation-delay: -0.9s; }}

@keyframes tc-wiggle {{ 0%, 100% {{ transform: rotate(-6deg); }} 50% {{ transform: rotate(6deg); }} }}
@keyframes tc-bob    {{ 0%, 100% {{ transform: translateY(0); }} 50% {{ transform: translateY(-7px); }} }}

/* --- menu ----------------------------------------------------------------------- */

.tc-menu {{
  position: absolute;
  top: 26vh; left: 3vw;
  width: 34vw;
  min-width: 300px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  z-index: 2;
}}

.tc-item {{
  display: flex;
  justify-content: space-between;
  align-items: center;
  color: #ffffff;
  text-decoration: none;
  font-size: 1.25rem;
  font-weight: 600;
  padding: 10px 18px;
  border-radius: 18px;
  text-shadow: 1px 2px 0 rgba(0, 60, 25, 0.5);
}}

a.tc-item:hover {{ background: rgba(255, 255, 255, 0.15); }}

.tc-item.sel {{
  background: linear-gradient(180deg, #ffe14d 0%, #f5c518 100%);
  color: #103300;
  text-shadow: none;
  box-shadow: 0 3px 10px rgba(0, 40, 15, 0.45);
}}

.tc-arrow {{ font-size: 0.9rem; }}

/* --- picture top-right (hole + parent video geometry) ---------------------------- */

.tc-slot {{
  position: fixed;
  top: 3vh; right: 3vw;
  width: 30vw; height: 26vh;
  border: 5px solid #103300;
  border-radius: 18px;
  box-shadow: 0 6px 22px rgba(0, 40, 15, 0.5);
  z-index: 2;
}}

body.gv-parent .gv-video {{
  top: 3vh; right: 3vw;
  width: 30vw; height: 26vh;
  object-fit: cover;
  border-radius: 14px;
}}

/* --- the guide grid ---------------------------------------------------------------- */

.tc-guide {{
  position: absolute;
  top: 33vh; right: 3vw;
  width: 56vw;
  bottom: 15vh;
  overflow-y: auto;
  z-index: 2;
  padding: 4px;
}}

.tc .g-timebar {{ position: relative; height: 24px; margin-left: 168px; }}
.tc .g-timeslot {{
  position: absolute;
  color: #ffffff;
  font-weight: 700;
  font-size: 0.8rem;
  text-shadow: 1px 1px 0 rgba(0, 60, 25, 0.6);
}}

.tc .g-row {{ display: flex; margin: 5px 0; animation: tc-zip 0.5s cubic-bezier(0.2, 0.8, 0.3, 1); }}

.tc .g-chan {{
  flex: 0 0 158px;
  padding: 9px 11px;
  background: #0b6b31;
  color: #ffffff;
  font-weight: 700;
  border-radius: 12px 0 0 12px;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}}

.tc .g-chan a {{ color: #ffffff; text-decoration: none; }}
.tc .g-chan a:hover {{ color: #ffe14d; }}

.tc .g-lane {{
  position: relative;
  flex: 1;
  height: 40px;
  margin-left: 8px;
  background: rgba(0, 60, 25, 0.35);
  border-radius: 0 12px 12px 0;
  overflow: hidden;
}}

.tc .g-cell {{
  position: absolute;
  top: 3px; bottom: 3px;
  background: #f2eeda;
  color: #1c2e10;
  border-radius: 10px;
  padding: 6px 10px;
  font-weight: 600;
  font-size: 0.92rem;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  box-shadow: 0 2px 4px rgba(0, 40, 15, 0.35);
}}

.tc .g-cell.now {{
  background: linear-gradient(180deg, #ffe14d 0%, #f5c518 100%);
  font-weight: 700;
}}

/* --- the factory (whimsy zone) ------------------------------------------------------- */

.tc-factory {{
  position: absolute;
  left: 0; right: 0; bottom: 4vh;
  height: 10vh;
  z-index: 1;
  overflow: hidden;
  pointer-events: none;
}}

.tc-belt-track {{
  position: absolute;
  left: 0; right: 0; bottom: 0;
  height: 10px;
  background: repeating-linear-gradient(90deg, #0b6b31 0, #0b6b31 26px,
              #085225 26px, #085225 52px);
  animation: tc-belt 1.2s linear infinite;
}}

@keyframes tc-belt {{ from {{ background-position: 0 0; }} to {{ background-position: 52px 0; }} }}

.tc-belt {{ position: absolute; inset: 0; }}

.tc-mini {{
  position: absolute;
  bottom: 8px;
  left: -60px;
  animation: tc-ride 7.2s linear infinite;
}}

@keyframes tc-ride {{
  from {{ transform: translateX(0); }}
  to   {{ transform: translateX(110vw); }}
}}

.tc-foot {{
  position: absolute;
  bottom: 1vh; left: 3vw;
  color: rgba(255, 255, 255, 0.85);
  font-weight: 600;
  text-shadow: 1px 1px 0 rgba(0, 60, 25, 0.5);
  z-index: 2;
}}
"""

SKIN = {
    'slug': 'tivo',
    'name': 'TiVo',
    'default': True,
    'render': _render,
    'css': _CSS,
    'video_mode': 'overlay',  # opaque green field — video rides above the iframe
    # The boops. Hand-assembled wasm (see ../wasm.py); hover the menu after
    # the first click arms the AudioContext. The bloops are back.
    'extra_head': boop_glue(),
}
