"""
Token -> stylesheet compiler for Absolution.

The entire visual identity lives in per-theme token dicts (see
themes/tom2_absolution.py). This module owns the STRUCTURE: layout, panel
shapes, scanline/CRT effects, form chrome, nav, stream bars. Structure
never states a literal color or font — every visual decision reads a
CSS custom property that the active theme supplies.

TOKEN CONTRACT — every theme must provide these keys in THEME['tokens']:

  Colors   bg, bg-alt, surface, surface-alt, fg, fg-dim, accent, accent-2,
           danger, warn, ok, border
  Fonts    font-display, font-body, font-mono   (full font-family stacks)
  Glow     glow-color, glow-soft, text-glow, title-glow
  Shape    clip-panel, clip-button, border-width, radius
  FX       scanline-opacity, scanline-size, crt-flicker (animation value or
           none), bg-pattern (background-image value), bg-size, bg-anim
           (animation value or none), letter-display (letter-spacing)

Optional theme keys: 'font_faces' (list of {family,file,weight,style} —
files served from /fonts/<file>), 'extra_css' (verbatim append, e.g. the
keyframes an fx token names).
"""

from API.utils.FontAssets import font_face_rules


_REQUIRED_TOKENS = (
    'bg', 'bg-alt', 'surface', 'surface-alt', 'fg', 'fg-dim',
    'accent', 'accent-2', 'danger', 'warn', 'ok', 'border',
    'font-display', 'font-body', 'font-mono',
    'glow-color', 'glow-soft', 'text-glow', 'title-glow',
    'clip-panel', 'clip-button', 'border-width', 'radius',
    'scanline-opacity', 'scanline-size', 'crt-flicker',
    'bg-pattern', 'bg-size', 'bg-anim', 'letter-display',
)


def missing_tokens(theme):
    """Return the token keys a theme forgot — used at discovery time."""
    tokens = theme.get('tokens', {})
    return [key for key in _REQUIRED_TOKENS if key not in tokens]


def _font_faces(theme):
    return font_face_rules(theme.get('font_faces', []))


def _root(theme):
    lines = [f"  --{key}: {value};" for key, value in theme['tokens'].items()]
    return ":root {\n" + "\n".join(lines) + "\n}"


_BASE = """
* { margin: 0; padding: 0; box-sizing: border-box; }

html { height: 100%; }

body {
  min-height: 100%;
  font-family: var(--font-body);
  color: var(--fg);
  background-color: var(--bg);
  background-image: var(--bg-pattern);
  background-size: var(--bg-size);
  animation: var(--bg-anim);
}

/* CRT scanline overlay — dialed per theme, sits above everything, eats no clicks */
body::after {
  content: '';
  position: fixed;
  inset: 0;
  pointer-events: none;
  z-index: 1000;
  background: repeating-linear-gradient(
    to bottom,
    transparent 0,
    transparent calc(var(--scanline-size) - 1px),
    rgba(0, 0, 0, var(--scanline-opacity)) calc(var(--scanline-size) - 1px),
    rgba(0, 0, 0, var(--scanline-opacity)) var(--scanline-size)
  );
  animation: var(--crt-flicker);
}

.shell { max-width: 1100px; margin: 0 auto; padding: 16px 20px 132px 20px; }

/* ---- header / title ------------------------------------------------------ */

h1.page-title {
  font-family: var(--font-display);
  font-size: 2.6rem;
  text-align: center;
  color: var(--accent);
  text-shadow: var(--title-glow);
  letter-spacing: var(--letter-display);
  margin: 18px 0 6px 0;
  text-transform: uppercase;
}

h1.page-title a { color: inherit; text-decoration: none; cursor: default; }

.page-subtitle {
  text-align: center;
  color: var(--fg-dim);
  letter-spacing: 0.2em;
  margin-bottom: 22px;
  font-weight: 600;
  text-transform: uppercase;
}

h2.section-title {
  font-family: var(--font-display);
  color: var(--accent);
  text-shadow: var(--text-glow);
  font-size: 1.35rem;
  margin-bottom: 14px;
  letter-spacing: 0.08em;
}

/* ---- nav ------------------------------------------------------------------ */

.navbar {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 10px 14px;
  background: var(--surface);
  border: var(--border-width) solid var(--border);
  clip-path: var(--clip-panel);
  margin-bottom: 18px;
}

.nav-steps { display: flex; gap: 8px; flex: 1; justify-content: center; }

.nav-step {
  width: 30px; height: 8px;
  background: var(--surface-alt);
  border: 1px solid var(--border);
  transform: skewX(-20deg);
}

.nav-step.active   { background: var(--accent); box-shadow: var(--glow-soft); }
.nav-step.done     { background: var(--fg-dim); }
.nav-step.optional { border-style: dashed; }

.nav-link {
  font-family: var(--font-display);
  color: var(--accent);
  text-decoration: none;
  letter-spacing: 0.1em;
  font-size: 0.9rem;
  text-transform: uppercase;
  padding: 6px 12px;
  border: 1px solid var(--border);
  clip-path: var(--clip-button);
  background: var(--surface-alt);
  transition: box-shadow 0.25s ease, transform 0.25s ease;
}

.nav-link:hover { box-shadow: var(--glow-soft); transform: translateY(-1px); }

.nav-link.locked, .btn.locked {
  opacity: 0.35;
  pointer-events: none;
  filter: saturate(0.3);
}

/* ---- cards ---------------------------------------------------------------- */

.card {
  background: var(--surface);
  border: var(--border-width) solid var(--border);
  clip-path: var(--clip-panel);
  box-shadow: var(--glow-soft);
  padding: 26px;
  margin: 18px 0;
}

.card p { color: var(--fg-dim); line-height: 1.7; }
.card b, .card strong { color: var(--accent); }

/* ---- buttons -------------------------------------------------------------- */

.btn {
  display: inline-block;
  font-family: var(--font-display);
  font-size: 1rem;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--accent);
  background: var(--surface-alt);
  border: var(--border-width) solid var(--border);
  clip-path: var(--clip-button);
  padding: 11px 26px;
  cursor: pointer;
  text-decoration: none;
  text-shadow: var(--text-glow);
  transition: box-shadow 0.25s ease, transform 0.25s ease;
}

.btn:hover { box-shadow: var(--glow-soft); transform: translateY(-2px); }

.btn.primary   { color: var(--bg); background: var(--accent); text-shadow: none; font-weight: 700; }
.btn.warning   { color: var(--warn); border-color: var(--warn); }
.btn.danger    { color: var(--danger); border-color: var(--danger); }
.btn.utility   { font-size: 0.85rem; padding: 8px 18px; }

.btn-row { display: flex; gap: 14px; flex-wrap: wrap; margin-top: 16px; align-items: center; }

/* ---- forms ---------------------------------------------------------------- */

label.field-label {
  display: block;
  color: var(--accent);
  font-weight: 600;
  letter-spacing: 0.06em;
  margin: 14px 0 6px 0;
  text-transform: uppercase;
  font-size: 0.85rem;
}

input[type=text], input[type=password], input[type=number], select, textarea {
  width: 100%;
  font-family: var(--font-mono);
  font-size: 0.95rem;
  color: var(--fg);
  background: var(--bg-alt);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 10px 12px;
}

input:focus, select:focus, textarea:focus { outline: none; box-shadow: var(--glow-soft); }

select option { background: var(--bg-alt); color: var(--fg); }

.check-row { display: flex; align-items: center; gap: 10px; margin: 8px 0; color: var(--fg-dim); }
.check-row input[type=checkbox] { width: 16px; height: 16px; accent-color: var(--accent); }
.check-row label { cursor: pointer; }

.check-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 4px 18px;
  max-height: 420px;
  overflow-y: auto;
  padding: 10px;
  background: var(--bg-alt);
  border: 1px solid var(--border);
}

.radio-row { display: flex; gap: 22px; margin: 10px 0; color: var(--fg-dim); flex-wrap: wrap; }
.radio-row input[type=radio] { accent-color: var(--accent); }

/* ---- bump chain choice: two lineups side by side, seam in the middle ------- */

.choice-columns { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; align-items: start; }
@media (max-width: 760px) { .choice-columns { grid-template-columns: 1fr; } }
.choice-col { background: var(--bg-alt); border: 1px solid var(--border); padding: 12px; }
.choice-col h3 { margin: 0 0 8px; font-size: 1rem; }
.choice-col ol { list-style: none; margin: 0; padding: 0; font-family: var(--font-mono); font-size: 0.82rem; }
.choice-col li { padding: 4px 6px; color: var(--fg-dim); border-left: 3px solid transparent; }
.choice-col li.seam { border-left-color: var(--warn); color: var(--fg); background: rgba(255,255,255,0.04); }
.choice-col li.seam::before { content: "\21B3  "; color: var(--warn); }
.choice-col .played { margin: 10px 0 0; color: var(--fg-dim); font-size: 0.82rem; }
.choice-col .played b { color: var(--fg); }
.choice-col .excluded { margin: 10px 0 0; color: var(--warn); font-size: 0.85rem; }
.choice-col .btn-row { margin-top: 12px; }

textarea.report {
  min-height: 320px;
  white-space: pre;
  font-size: 0.8rem;
}

/* ---- stream bars (forever-frame iframes) ----------------------------------- */

.stream-dock {
  position: fixed;
  left: 0; right: 0; bottom: 0;
  z-index: 900;
  border-top: var(--border-width) solid var(--border);
  background: var(--surface);
}

.stream-dock iframe { display: block; width: 100%; border: 0; }
iframe.status-frame { height: 44px; }
iframe.error-frame  { height: 58px; }
iframe.progress-frame { height: 26px; }

/* Inside a stream document: each push paints over the last. */
body.stream { background: transparent; animation: none; overflow: hidden; }
body.stream::after { content: none; }

.push {
  position: fixed;
  inset: 0;
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 0 16px;
  background: var(--surface);
  font-family: var(--font-body);
  color: var(--fg);
  font-size: 0.95rem;
}

.push .tag {
  font-family: var(--font-display);
  color: var(--accent);
  letter-spacing: 0.12em;
  font-size: 0.75rem;
  text-transform: uppercase;
  white-space: nowrap;
}

.push.working .tag { animation: absolution-pulse 1.6s ease-in-out infinite; }

.push.err-CRITICAL { background: color-mix(in srgb, var(--danger) 34%, var(--surface)); }
.push.err-ERROR    { background: color-mix(in srgb, var(--danger) 18%, var(--surface)); }
.push.err-WARNING  { background: color-mix(in srgb, var(--warn) 18%, var(--surface)); }
.push.err-INFO     { background: color-mix(in srgb, var(--accent) 12%, var(--surface)); }

.push .detail { color: var(--fg-dim); font-size: 0.85rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.clyde-dock { width: 34px; height: 34px; flex: none; }
.clyde-dock svg { width: 100%; height: 100%; animation: clyde-bob 1.4s ease-in-out infinite; }

.progress-track { flex: 1; height: 10px; background: var(--bg-alt); border: 1px solid var(--border); }
.progress-fill  { height: 100%; background: var(--accent); box-shadow: var(--glow-soft); }

/* ---- advanced disclosure (floating, pure <details>) ------------------------ */

details.advanced {
  position: fixed;
  right: 20px;
  bottom: 128px;
  z-index: 950;
  width: auto;
  max-width: min(380px, 90vw);
}

details.advanced summary {
  list-style: none;
  cursor: pointer;
  float: right;
  font-family: var(--font-display);
  font-size: 0.8rem;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--fg-dim);
  background: var(--surface-alt);
  border: 1px solid var(--border);
  clip-path: var(--clip-button);
  padding: 7px 16px;
  opacity: 0.8;
}

details.advanced summary::-webkit-details-marker { display: none; }
details.advanced summary:hover { opacity: 1; box-shadow: var(--glow-soft); }

details.advanced .advanced-body {
  clear: both;
  margin-top: 8px;
  background: var(--bg-alt);
  border: var(--border-width) solid var(--border);
  clip-path: var(--clip-panel);
  padding: 18px;
  max-height: 60vh;
  overflow-y: auto;
}

/* ---- mascots / misc -------------------------------------------------------- */

.sara-stage { display: flex; justify-content: center; padding: 10px 0 4px 0; }
.sara-stage svg { width: 170px; height: 170px; filter: drop-shadow(var(--glow-soft)); }
.sara-stage.validating svg { animation: absolution-pulse 1.2s ease-in-out infinite; }

.status-chip { color: var(--ok); font-weight: 700; }
.status-chip.bad { color: var(--danger); }
.status-chip.warn { color: var(--warn); }

.mono { font-family: var(--font-mono); color: var(--fg-dim); }

a { color: var(--accent); }

table.grid { width: 100%; border-collapse: collapse; }
table.grid th, table.grid td {
  border: 1px solid var(--border);
  padding: 8px 10px;
  text-align: left;
  color: var(--fg-dim);
  font-size: 0.9rem;
}
table.grid th { color: var(--accent); font-family: var(--font-display); letter-spacing: 0.06em; }

/* ---- the TV (player + guide pages, full-bleed) ------------------------------ */

body.tv {
  background: #000;
  animation: none;
  overflow: hidden;
  height: 100vh;
}

body.tv::after { content: none; }

/* Guide split: parent holds the never-reloading video; the skin's document
   rides in a transparent full-viewport iframe above it, with a see-through
   hole (.gv-slot) where the skin wants the picture. Skins own all geometry:
   their CSS positions .gv-video (parent side) and .gv-slot (panel side). */
body.gv-parent .gv-panel {
  position: fixed;
  inset: 0;
  width: 100vw;
  height: 100vh;
  border: 0;
  background: transparent;
  z-index: 2;
}

body.gv-parent .gv-video { position: fixed; z-index: 1; background: #000; }

/* overlay mode: opaque-field skins (green TiVo, navy Prevue) can't punch a
   real hole through their own painted chrome, so the parent lifts the video
   ABOVE the iframe instead; the skin's .gv-slot becomes the bezel beneath. */
body.gv-parent.gv-overlay .gv-video { z-index: 3; }

body.gv-panel-doc { background: transparent; }
body.gv-panel-doc::after { content: none; }

.gv-slot { background: transparent; }

.tv-stage { position: relative; width: 100vw; height: 100vh; background: #000; }
.tv-stage video { width: 100%; height: 100%; object-fit: contain; background: #000; }

.tv-chrome {
  position: absolute;
  top: 18px; left: 18px;
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 8px 16px;
  background: var(--surface);
  border: 1px solid var(--border);
  clip-path: var(--clip-button);
  opacity: 0.35;
  transition: opacity 0.3s ease;
}

.tv-chrome:hover { opacity: 1; }

.tv-chrome .tv-chan {
  font-family: var(--font-display);
  color: var(--accent);
  letter-spacing: 0.15em;
  text-shadow: var(--text-glow);
}

.tv-chrome a {
  font-family: var(--font-display);
  color: var(--fg-dim);
  text-decoration: none;
  font-size: 0.85rem;
  letter-spacing: 0.1em;
  text-transform: uppercase;
}

.tv-chrome a:hover { color: var(--accent); }

@keyframes absolution-pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.55; }
}

@keyframes clyde-bob {
  0%, 100% { transform: translateY(0); }
  50% { transform: translateY(-4px); }
}
"""


def compile_theme(theme):
    """Compile the active theme + base structure into one stylesheet string."""
    parts = [
        f"/* Absolution stylesheet — generated from Python. Theme: {theme['slug']} */",
        _font_faces(theme),
        _root(theme),
        _BASE,
        theme.get('extra_css', ''),
    ]
    return "\n\n".join(part for part in parts if part)
