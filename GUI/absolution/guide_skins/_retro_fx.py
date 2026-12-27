"""
Shared era-authentic CSS primitives for guide skins ("the eyebleed kit").

Pure functions returning CSS fragments — no request handling, no I/O. Skins compose
these into their _CSS strings instead of re-deriving bevel math three
different ways. The leading underscore keeps this module invisible to
skin discovery (context._discover skips _-prefixed modules).

The one function that emits a whole <style> block is stepped_scroll_style,
because its keyframes are data-dependent (row count changes per render).
"""

import math


def bevel_out(hi='#ffffff', lo='#000000', px=2):
    """Embossed 'raised button' edges — the 90s outset look."""
    return (
        f'border-top: {px}px solid {hi}; border-left: {px}px solid {hi}; '
        f'border-bottom: {px}px solid {lo}; border-right: {px}px solid {lo}; '
        f'box-shadow: inset 1px 1px 0 rgba(255,255,255,0.35), '
        f'inset -1px -1px 0 rgba(0,0,0,0.45);'
    )


def bevel_in(hi='#ffffff', lo='#000000', px=2):
    """Pressed/inset variant — swap the light direction."""
    return (
        f'border-top: {px}px solid {lo}; border-left: {px}px solid {lo}; '
        f'border-bottom: {px}px solid {hi}; border-right: {px}px solid {hi}; '
        f'box-shadow: inset 2px 2px 3px rgba(0,0,0,0.5);'
    )


def hard_shadow(dx=2, dy=2, color='#000000'):
    """Character-generator text: hard offset shadow, no blur, ever."""
    return f'text-shadow: {dx}px {dy}px 0 {color};'


def dither(color_a, color_b, px=2):
    """Two-tone micro-stripe texture — reads as dithered gradient on CRT."""
    return (
        f'background-image: repeating-linear-gradient(0deg, {color_a} 0, '
        f'{color_a} {px}px, {color_b} {px}px, {color_b} {px * 2}px);'
    )


def glass_sheen(base_top, base_bottom):
    """The aqua-glass receiver look: white sheen over a saturated gradient."""
    return (
        'background: '
        'linear-gradient(180deg, rgba(255,255,255,0.38) 0%, '
        'rgba(255,255,255,0.08) 46%, rgba(255,255,255,0) 47%), '
        f'linear-gradient(180deg, {base_top} 0%, {base_bottom} 100%); '
        'border-top: 1px solid rgba(255,255,255,0.5); '
        'box-shadow: inset 0 1px 0 rgba(255,255,255,0.4), '
        'inset 0 -2px 6px rgba(0,0,0,0.5);'
    )


def carousel_delays(panel_count, period_s, now_epoch):
    """Negative animation-delays that stagger N stacked panels AND phase the
    whole cycle to wall-clock, so a page refresh lands mid-rotation instead
    of restarting the show."""
    panel_count = max(int(panel_count), 1)
    period_s = max(float(period_s), 1.0)
    slot = period_s / panel_count
    base = now_epoch % period_s
    return [-(base + i * slot) for i in range(panel_count)]


def carousel_keyframes(name, panel_count, period_s, fade_s=0.6):
    """One static keyframe shared by every panel in an N-up crossfade
    carousel; per-panel phase comes from carousel_delays()."""
    panel_count = max(int(panel_count), 1)
    period_s = max(float(period_s), 1.0)
    slot_pct = 100.0 / panel_count
    fade_pct = min(fade_s / period_s * 100.0, slot_pct / 2)
    return (
        f'@keyframes {name} {{\n'
        f'  0% {{ opacity: 0; }}\n'
        f'  {fade_pct:.2f}% {{ opacity: 1; }}\n'
        f'  {slot_pct - fade_pct:.2f}% {{ opacity: 1; }}\n'
        f'  {slot_pct:.2f}% {{ opacity: 0; }}\n'
        f'  100% {{ opacity: 0; }}\n'
        f'}}'
    )


def stepped_scroll_style(anim_name, selector, rows, row_height_px,
                         rows_per_screen, hold_s=4.0, move_s=0.8,
                         now_epoch=0.0):
    """The canonical Prevue rhythm: glide one screenful, hold ~4 seconds,
    glide again — encoded as multi-stop translateY keyframes.

    The scrolled content must be rendered TWICE; 100% lands exactly at the
    top of the second copy for a seamless wrap. Returns a full <style>
    block (keyframes are data-dependent) whose animation-delay is phased to
    wall-clock so refreshes never snap the scroll back to the top.
    """
    rows = max(rows, 1)
    rows_per_screen = max(rows_per_screen, 1)
    move_s = max(move_s, 0.1)
    hold_s = max(hold_s, 0.0)
    steps = max(math.ceil(rows / rows_per_screen), 1)
    step_s = move_s + hold_s
    total_s = steps * step_s

    stops = []
    for k in range(steps):
        start_pct = (k * step_s) / total_s * 100.0
        move_end_pct = (k * step_s + move_s) / total_s * 100.0
        from_px = min(k * rows_per_screen, rows) * row_height_px
        to_px = min((k + 1) * rows_per_screen, rows) * row_height_px
        stops.append(f'  {start_pct:.3f}% {{ transform: translateY(-{from_px}px); }}')
        stops.append(f'  {move_end_pct:.3f}% {{ transform: translateY(-{to_px}px); }}')
    stops.append(f'  100% {{ transform: translateY(-{rows * row_height_px}px); }}')

    phase = -(now_epoch % total_s)
    keyframes = f'@keyframes {anim_name} {{\n' + '\n'.join(stops) + '\n}'
    rule = (f'{selector} {{ animation: {anim_name} {total_s:.1f}s linear infinite; '
            f'animation-delay: {phase:.2f}s; }}')
    return f'<style>\n{keyframes}\n{rule}\n</style>'
