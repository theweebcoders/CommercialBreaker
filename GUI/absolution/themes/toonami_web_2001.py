"""
toonami.com, 2001 — the era theme, built from Wayback Machine receipts.

Primary sources: cartoonnetwork.com/TOONAMI snapshots from 2001-2002.
The real site was a pure #000000 void, link blue #3366FF, HELVETICA/ARIAL,
a fixed ~780px table layout with a monitor-wall nav (monitors.gif), sliced
GIF buttons, a banner-ad slot up top, and an all-caps Time-Warner legal
footer. Nothing glowed. It TILED. This theme reproduces that language:
hard edges, zero glow, beveled image-button chrome, a fake banner-ad
crawl, the monitor wall as a generated CSS strip, the legal footer, and a
real server-side hit counter (wants_hit_counter — count lives in
app_data, rendered by the shell as odometer digits).
"""

from API.utils.FontAssets import text_font_faces


THEME = {
    'slug': 'toonami_web_2001',
    'name': 'toonami.com (2001)',
    'era': '2001-2002',
    'default': False,
    'wants_hit_counter': True,
    'tokens': {
        # Colors — the void and the blue
        'bg': '#000000',
        'bg-alt': '#0a0a0a',
        'surface': '#101010',
        'surface-alt': '#1a1a2e',
        'fg': '#cccccc',
        'fg-dim': '#888888',
        'accent': '#3366FF',
        'accent-2': '#FF7F00',
        'danger': '#ff3333',
        'warn': '#ffcc00',
        'ok': '#33cc33',
        'border': '#333333',
        # Fonts — exactly what the FONT FACE attributes said
        'font-display': "'Helvetica', 'Arial Black', Arial, sans-serif",
        'font-body': "Helvetica, Arial, sans-serif",
        'font-mono': "'Courier New', Courier, monospace",
        # Glow — the era did not glow
        'glow-color': 'rgba(0, 0, 0, 0)',
        'glow-soft': '0 0 0 rgba(0, 0, 0, 0)',
        'text-glow': 'none',
        'title-glow': 'none',
        # Shape — hard edges, no clips, no radii
        'clip-panel': 'none',
        'clip-button': 'none',
        'border-width': '1px',
        'radius': '0',
        # FX — a black void tiles nothing
        'scanline-opacity': '0',
        'scanline-size': '4px',
        'crt-flicker': 'none',
        'bg-pattern': 'none',
        'bg-size': 'auto',
        'bg-anim': 'none',
        'letter-display': '0.04em',
    },
    'font_faces': text_font_faces(),
    'extra_css': """
/* ---- the 780px fixed shell, floating in the void ---------------------------- */

.shell {
  max-width: 780px;
  border-left: 1px solid #222222;
  border-right: 1px solid #222222;
  background: #000000;
  padding-top: 0;
}

/* ---- banner-ad slot (every era page had one) --------------------------------- */

.shell::before {
  content: 'ADVERTISEMENT \\2022 ABSOLUTION CRUISES \\2014 SEE THE OUTER RIM \\2022 CLYDE\\2019S DINER: OPEN 24 HRS \\2022 DIAL 0 FOR ROOM SERVICE \\2022 VISIT WWW.TOONAMI.COM';
  display: block;
  width: 468px;
  max-width: 100%;
  margin: 10px auto 14px auto;
  padding: 12px 8px;
  border: 1px solid #3366FF;
  background: linear-gradient(180deg, #101040 0%, #000020 100%);
  color: #ffcc00;
  font-family: Helvetica, Arial, sans-serif;
  font-weight: 700;
  font-size: 11px;
  letter-spacing: 0.08em;
  text-align: center;
  white-space: nowrap;
  overflow: hidden;
  animation: tw-ad-blink 1.2s steps(1) infinite;
}

@keyframes tw-ad-blink { 0%, 74% { border-color: #3366FF; } 75%, 100% { border-color: #ffcc00; } }

/* ---- title: hard shadow, no glow, ALL CAPS HELVETICA ------------------------- */

h1.page-title {
  font-size: 2rem;
  color: #3366FF;
  text-shadow: 2px 2px 0 #000060;
}

.page-subtitle { color: #FF7F00; font-size: 0.8rem; }

/* ---- nav as sliced-GIF image buttons + the monitor wall ----------------------- */

.navbar {
  background: #0a0a0a;
  border: 1px solid #333333;
  position: relative;
  padding-bottom: 22px;
}

/* the monitor wall — rows of little blue screens, a nod to monitors.gif */
.navbar::after {
  content: '';
  position: absolute;
  left: 6px; right: 6px; bottom: 4px;
  height: 12px;
  background:
    repeating-linear-gradient(90deg,
      #16204a 0, #2a48b0 3px, #16204a 6px, transparent 6px, transparent 9px);
  border-top: 1px solid #222244;
  animation: tw-monitors 1.6s steps(2) infinite;
}

@keyframes tw-monitors { 0%, 100% { filter: brightness(1); } 50% { filter: brightness(1.5); } }

.nav-link {
  border: 2px outset #4466cc;
  background: linear-gradient(180deg, #2244aa 0%, #112266 100%);
  color: #ffffff;
  font-weight: 700;
  font-size: 0.75rem;
}

.nav-link:hover { border-style: inset; transform: none; box-shadow: none; }

.nav-step { transform: none; border-radius: 0; }

/* ---- buttons: outset bevels, pressed on hover — the 90s form control ---------- */

.btn {
  border: 2px outset #4466cc;
  background: linear-gradient(180deg, #2244aa 0%, #112266 100%);
  color: #ffffff;
  text-shadow: 1px 1px 0 #000040;
  font-size: 0.85rem;
}

.btn:hover { border-style: inset; transform: none; box-shadow: none; }
.btn.primary { background: linear-gradient(180deg, #ff9933 0%, #cc5500 100%); border-color: #ffaa55; color: #000000; text-shadow: none; }
.btn.warning { border-color: #ffcc00; }

.card { box-shadow: none; }

/* ---- the legal footer + 800x600 line ------------------------------------------ */

.shell::after {
  content: 'TM & \\00A9 2001 THE ABSOLUTION. A TOONAMI COMPANY. ALL RIGHTS RESERVED. ALL CHARACTERS ON THIS INTERFACE ARE PROTECTED BY VIBES. \\2014 BEST VIEWED AT 800\\00D7 600 IN NETSCAPE NAVIGATOR 4.7 \\2014 INTERNATIONAL SITES CLICK HERE!';
  display: block;
  margin: 26px auto 8px auto;
  max-width: 620px;
  color: #666666;
  font-family: Helvetica, Arial, sans-serif;
  font-size: 10px;
  letter-spacing: 0.06em;
  text-align: center;
  line-height: 1.7;
  border-top: 1px solid #222222;
  padding-top: 10px;
}

/* ---- the hit counter (shell renders it when wants_hit_counter) ----------------- */

.hit-counter {
  display: flex;
  justify-content: center;
  align-items: center;
  gap: 8px;
  margin: 18px 0 6px 0;
  color: #888888;
  font-family: 'Courier New', Courier, monospace;
  font-size: 11px;
  letter-spacing: 0.1em;
}

.hit-counter .odo {
  display: inline-block;
  background: #000000;
  border: 1px solid #444444;
  color: #33ff33;
  font-weight: 700;
  font-size: 14px;
  padding: 2px 4px;
  margin: 0 1px;
  box-shadow: inset 0 2px 4px rgba(0, 0, 0, 0.9);
}
""",
}
