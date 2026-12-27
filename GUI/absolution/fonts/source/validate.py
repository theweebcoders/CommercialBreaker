#!/usr/bin/env python3
"""Validate the shipped original fonts. SPDX-License-Identifier: CC0-1.0."""
from fontTools.ttLib import TTFont
from fontTools.pens.areaPen import AreaPen
from fontTools.pens.recordingPen import RecordingPen
from build import COVERAGE, EPOCH, FONTS, LICENSE, ROOT, glyph_name
from headings import ALPHABETS
import pathops
from fontTools.pens.transformPen import TransformPen


def areas(font, char):
    glyph_set = font.getGlyphSet()
    record = RecordingPen()
    glyph_set[glyph_name(ord(char))].draw(record)
    area = AreaPen(glyph_set)
    values = []
    for operation, arguments in record.value:
        getattr(area, operation)(*arguments)
        if operation == 'closePath':
            values.append(area.value)
            area.value = 0
    return values


def pair_adjustment(font, pair):
    """Read compiled positioning, so a correct source map alone cannot pass."""
    first, second = (glyph_name(ord(char)) for char in pair)
    adjustment = 0
    for lookup in font['GPOS'].table.LookupList.Lookup:
        assert lookup.LookupType == 2
        for subtable in lookup.SubTable:
            assert subtable.Format == 1
            if first in subtable.Coverage.glyphs:
                index = subtable.Coverage.glyphs.index(first)
                for record in subtable.PairSet[index].PairValueRecord:
                    if record.SecondGlyph == second:
                        adjustment += record.Value1.XAdvance
    return adjustment


def glyph_path(font, char):
    path = pathops.Path()
    font.getGlyphSet()[glyph_name(ord(char))].draw(path.getPen())
    return path


def validate_display_stems(font):
    """N's structural uprights survive its cuts from baseline through cap height."""
    n = glyph_path(font, 'N')
    xmin, _, xmax, _ = n.bounds
    for center in (xmin+50, xmax-50):
        core = pathops.Path()
        core.moveTo(center-20, 60)
        core.lineTo(center+20, 60)
        core.lineTo(center+20, 580)
        core.lineTo(center-20, 580)
        core.close()
        missing = pathops.op(core, n, pathops.PathOp.DIFFERENCE, fix_winding=True)
        assert not list(missing), 'Display N has a shortened or disconnected upright'
    assert pair_adjustment(font, 'TA') == pair_adjustment(font, 'TÀ')


def validate_letter_spacing(font):
    """Check compiled outlines and kerning together at zero added CSS tracking."""
    alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
    shapes = {char:glyph_path(font, char) for char in alphabet}
    for first in alphabet:
        for second in alphabet:
            offset = font['hmtx'][glyph_name(ord(first))][0] + pair_adjustment(font, first+second)
            right = pathops.Path()
            shapes[second].draw(TransformPen(right.getPen(), (1,0,0,1,offset,0)))
            overlap = pathops.op(shapes[first], right, pathops.PathOp.INTERSECTION, fix_winding=True)
            assert not list(overlap), (font['name'].getDebugName(16), first+second, 'letter collision')


def validate_wide_spacing(font):
    """Critical word pairs must stay separate after weight and spacing changes."""
    glyphs = font.getGlyphSet()
    for pair in ('NO', 'ON', 'OW', 'LA', 'WA'):
        first, second = (glyph_name(ord(char)) for char in pair)
        offset = font['hmtx'][first][0] + pair_adjustment(font, pair)
        left, right = pathops.Path(), pathops.Path()
        glyphs[first].draw(left.getPen())
        glyphs[second].draw(TransformPen(right.getPen(), (1, 0, 0, 1, offset, 0)))
        overlap = pathops.op(left, right, pathops.PathOp.INTERSECTION, fix_winding=True)
        assert not list(overlap), (pair, 'adjacent outlines collide')
        assert pair_adjustment(font, pair.lower()) == pair_adjustment(font, pair)
        if pair == 'LA':
            assert right.bounds[0] - left.bounds[2] >= 70, 'LATER needs a visible L–A gap'
    # Optical interlocking is intentional here, unlike L–A; preserve the chosen pair.
    assert pair_adjustment(font, 'MI') > 0 and pair_adjustment(font, 'IM') > 0
    assert pair_adjustment(font, 'WA') == -45
    assert pair_adjustment(font, 'WÀ') == pair_adjustment(font, 'WA')


def validate():
    for alphabet in ALPHABETS.values():
        assert set('ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789') <= set(alphabet)
    for family, style, _stem, _scale, _angular, bars, weight in FONTS:
        path = ROOT / (family.replace(' ', '') + '-' + style + '.ttf')
        with TTFont(path, checkChecksums=2) as font:
            assert set(font.getBestCmap()) == set(COVERAGE), path
            assert font['name'].getDebugName(16) == family, path
            assert font['name'].getDebugName(17) == style, path
            assert font['name'].getDebugName(13) == LICENSE, path
            assert font['name'].getDebugName(14).endswith('/zero/1.0/'), path
            assert font['head'].created == font['head'].modified == EPOCH, path
            assert font['OS/2'].usWeightClass == weight, path
            assert font['OS/2'].fsType == 0, path
            assert 'GPOS' in font, path
            for name in font.getGlyphOrder():
                glyph = font['glyf'][name]
                if glyph.numberOfContours:
                    assert glyph.yMin >= font['hhea'].descent, (path, name)
                    assert glyph.yMax <= font['hhea'].ascent, (path, name)
                    assert len(glyph.endPtsOfContours) == glyph.numberOfContours
                    # Zero-length segments are float-noise slivers that differ by
                    # platform; their presence would make --check platform-dependent.
                    start = 0
                    for end in glyph.endPtsOfContours:
                        points = [(tuple(glyph.coordinates[i]), glyph.flags[i] & 1)
                                  for i in range(start, end + 1)]
                        start = end + 1
                        for (a, on_a), (b, on_b) in zip(points, points[1:] + points[:1]):
                            assert not (on_a and on_b and a == b and len(points) > 1), \
                                (path, name, 'zero-length segment', a)
                assert font['hmtx'][name][0] > 0, (path, name)
            if not bars:
                # Closed bowls must retain their counters with TrueType winding.
                for char, holes in [('O', 1), ('B', 2), ('o', 1)]:
                    signed = areas(font, char)
                    assert sum(a < 0 for a in signed) == 1, (path, char, signed)
                    assert sum(a > 0 for a in signed) == holes, (path, char, signed)
            if family != 'Breaker Text':
                glyf = font['glyf']
                for char in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ':
                    upper = glyph_name(ord(char))
                    lower = glyph_name(ord(char.lower()))
                    assert glyf[upper].compile(glyf) == glyf[lower].compile(glyf), (path, char)
                    assert font['hmtx'][upper] == font['hmtx'][lower], (path, char)
                    # Quadratic control-point rounding can overshoot a curved
                    # cap by one font unit (0.016px at a 16px UI size).
                    top = font['OS/2'].sCapHeight
                    if family == 'Breaker Display' and char in 'CGOQS':
                        top += 6  # Curved bowls need a small optical overshoot.
                    assert abs(glyf[upper].yMax - top) <= 1, (path, char)
                if not bars:
                    # Audit each letter/digit: Display has designed interruptions;
                    # any other islands or lost counters indicate outline damage.
                    holes = dict.fromkeys('ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789', 0)
                    holes.update(B=2, D=1, O=1, P=1, Q=1, R=1)
                    holes.update({'6':1, '8':2, '9':1})
                    holes['A'] = 0
                    holes['0'] = 1 if family == 'Breaker Display' else 2
                    for char, counters in holes.items():
                        signed = areas(font, char)
                        exteriors = ({'0':2, 'E':2, 'F':2, 'H':3, 'K':2, 'M':2,
                                      'N':2, 'R':2, 'T':2, 'X':3, 'Y':2}.get(char, 1)
                                     if family == 'Breaker Display' else 1)
                        assert sum(a < 0 for a in signed) == exteriors, (path, char, signed)
                        assert sum(a > 0 for a in signed) == counters, (path, char, signed)
                        assert all(abs(a) > 100 for a in signed), (path, char, signed)
                else:
                    # Stripe gaps open all basic counters. Every surviving rail
                    # must be a solid exterior, with no slivers or trapped holes.
                    for char in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789':
                        signed = areas(font, char)
                        assert signed and all(a < -100 for a in signed), (path, char, signed)
            if family == 'Breaker Display':
                glyf = font['glyf']
                assert glyf[glyph_name(ord('T'))].yMax == 640
                assert glyf[glyph_name(ord('O'))].yMax == 646
                assert len(areas(font, 'N')) == 2 and len(areas(font, 'M')) == 2
                assert font['post'].italicAngle == 0
                # Upright I must stay upright: shearing the alphabet moves its
                # top and bottom extrema to different horizontal positions.
                upright = glyf[glyph_name(ord('I'))]
                assert upright.xMax - upright.xMin == 100
                validate_display_stems(font)
            if family == 'Breaker Wide':
                assert len(areas(font, 'A')) == 1  # Open triangular A has no closed counter.
                assert len(areas(font, 'N')) == 1  # Diagonal meets both upright stems.
                assert len(areas(font, 'O')) == 2
                validate_wide_spacing(font)
            if family in ('Breaker Display', 'Breaker Wide'):
                validate_letter_spacing(font)
            if family == 'Breaker Text':
                glyf = font['glyf']
                assert glyf[glyph_name(ord('o'))].yMax < glyf[glyph_name(ord('O'))].yMax
                widths = [font['hmtx'][glyph_name(ord(c))][0] for c in 'Il1']
                assert len(set(widths)) == 3
                assert len(areas(font, '0')) == 3  # Outer, counter, distinct central dot.
                umlaut = areas(font, 'ö')
                assert sum(a < 0 for a in umlaut) == 3  # Bowl and two separate dots.
                assert all(-a > 1000 for a in umlaut if a < 0), 'Flat caps erased accent dots'
            print('VALID', path.name)


if __name__ == '__main__':
    validate()
