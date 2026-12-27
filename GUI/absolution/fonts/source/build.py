#!/usr/bin/env python3
"""Build the original CC0 Breaker fonts, or verify checked-in bytes with --check.

SPDX-License-Identifier: CC0-1.0
Development dependencies live in requirements.txt. No font is read as an input.
All unions and cuts precede cubic-to-quadratic conversion, so counters and
stripe edges are genuine non-overlapping filled TrueType outlines.
"""
import argparse
from array import array
from io import BytesIO
from pathlib import Path
import re
import unicodedata

import pathops
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates
from glyphs import GLYPHS, ACCENTS, add
from text_glyphs import TECHNICAL_GLYPHS
from headings import heading, HEIGHTS, WIDE_KERN, DISPLAY_KERN

ROOT = Path(__file__).resolve().parent.parent
EPOCH = 3786912000  # Fixed OpenType timestamp: 2024-01-01, independent of wall clock.
LICENSE = 'Dedicated to the public domain under CC0 1.0 Universal.'


def drawing(source, angular=False):
    path = pathops.Path()
    tokens = iter(re.findall(r'[MLCZ]|-?(?:[0-9]+(?:[.][0-9]*)?)', source))
    for op in tokens:
        if op == 'Z':
            path.close()
        elif op in ('M', 'L'):
            point = (float(next(tokens)), float(next(tokens)))
            (path.moveTo if op == 'M' else path.lineTo)(*point)
        elif op == 'C':
            points = [(float(next(tokens)), float(next(tokens))) for _ in range(3)]
            if angular:
                # Original beveled heading treatment, sampled from our own curves.
                start = point
                for t in (0.25, 0.75, 1):
                    xy = tuple((1-t)**3*start[k] + 3*(1-t)**2*t*points[0][k]
                               + 3*(1-t)*t*t*points[1][k] + t**3*points[2][k]
                               for k in (0, 1))
                    path.lineTo(*xy)
            else:
                path.cubicTo(*(v for pt in points for v in pt))
            point = points[-1]
        else:
            raise ValueError(f'Unknown drawing command {op!r}')
    return path


def transform(path, sx=1, sy=1, dx=0, dy=0):
    out = pathops.Path()
    path.draw(TransformPen(out.getPen(), (sx, 0, 0, sy, dx, dy)))
    return out


def rect(x0, y0, x1, y1):
    return drawing(f'M {x0} {y0} L {x0} {y1} L {x1} {y1} L {x1} {y0} Z')


def merge(*paths):
    result = pathops.Path()
    for path in paths:
        result.addPath(path)
    return pathops.simplify(result, fix_winding=True)


def stroked(source, weight, angular=False, technical=False):
    # Disconnected accent dots each need their own flat-cap treatment.
    if technical and source.count('M') > 1:
        return merge(*(stroked('M'+part, weight, angular, technical)
                       for part in source.split('M')[1:]))
    path = drawing(source, angular)
    # The short center paths used for dots need square area even with flat caps.
    if technical:
        x0, y0, x1, y1 = path.bounds
        if max(x1-x0, y1-y0) <= 12:
            cx, cy = (x0+x1)/2, (y0+y1)/2
            return rect(cx-weight/2, cy-weight/2, cx+weight/2, cy+weight/2)
    path.stroke(weight, pathops.LineCap.BUTT_CAP if technical else pathops.LineCap.ROUND_CAP,
                pathops.LineJoin.ROUND_JOIN, 4)
    path.convertConicsToQuads(0.25)
    return path


def basic(char, weight, angular=False, technical=False):
    advance, sources = (TECHNICAL_GLYPHS.get(char, GLYPHS[char])
                        if technical else GLYPHS[char])
    return advance, merge(*(stroked(s, weight, angular, technical) for s in sources))


# Additional original drawings, keeping Latin-1 coverage explicit and reviewable.
add('ß', 565, 'M 85 0 L 85 534 C 85 800 461 786 461 575 C 461 458 358 419 307 378 C 550 307 569 -9 285 0')
add('Æ', 805, 'M 50 0 L 365 700 L 720 700', 'M 445 700 L 445 0 L 735 0', 'M 155 230 L 445 230', 'M 445 365 L 695 365')
add('æ', 780, 'M 365 401 C 296 551 65 550 65 245 C 65 -39 309 -53 365 100', 'M 365 490 L 365 0', 'M 365 264 L 703 264 C 723 592 364 584 364 247 C 364 -41 594 -54 699 64')
add('Þ', 565, 'M 90 0 L 90 700', 'M 90 545 L 310 545 C 555 545 555 175 310 175 L 90 175')
add('þ', 550, *GLYPHS['p'][1], 'M 90 490 L 90 735')
add('ð', 550, *GLYPHS['o'][1], 'M 430 340 C 474 617 360 726 205 744', 'M 230 570 L 411 726')
add('£', 560, 'M 470 623 C 399 769 155 743 155 540 L 155 174 C 155 75 124 18 75 0 L 480 0', 'M 65 315 L 370 315')
add('€', 610, *GLYPHS['C'][1], 'M 45 430 L 415 430', 'M 45 275 L 390 275')
add('¥', 580, *GLYPHS['Y'][1], 'M 100 315 L 480 315', 'M 100 180 L 480 180')
add('¢', 505, *GLYPHS['c'][1], 'M 280 625 L 230 -110')
add('¤', 590, 'M 80 85 L 168 173', 'M 425 430 L 510 515', 'M 80 515 L 165 430', 'M 425 170 L 510 85', 'M 295 488 C 30 488 30 112 295 112 C 560 112 560 488 295 488 Z')
add('§', 520, 'M 426 655 C 328 757 78 737 99 566 C 107 486 195 444 320 391 C 602 266 388 27 185 169 C -57 335 207 547 351 421', 'M 99 44 C 200 -70 458 -44 423 122 C 406 201 320 244 185 305')
add('¶', 570, 'M 470 -135 L 470 700 L 283 700 C 19 700 19 344 283 344 L 330 344', 'M 330 700 L 330 -135')
add('×', 560, 'M 100 110 L 460 470', 'M 100 470 L 460 110')
add('÷', 560, 'M 80 290 L 480 290', 'M 280 100 L 280 105', 'M 280 475 L 280 480')
add('¬', 560, 'M 80 375 L 480 375 L 480 155')
add('°', 340, 'M 170 730 C 11 730 11 510 170 510 C 329 510 329 730 170 730 Z')
add('µ', 550, *GLYPHS['u'][1], 'M 90 147 L 90 -215')
add('†', 400, 'M 200 700 L 200 -130', 'M 50 450 L 350 450')
add('‡', 400, *GLYPHS['†'][1], 'M 50 160 L 350 160')
add('←', 760, 'M 670 300 L 80 300 L 295 515', 'M 80 300 L 295 85')
add('→', 760, 'M 90 300 L 680 300 L 465 515', 'M 680 300 L 465 85')
add('↑', 560, 'M 280 0 L 280 650 L 75 445', 'M 280 650 L 485 445')
add('↓', 560, 'M 280 650 L 280 0 L 75 205', 'M 280 0 L 485 205')
add('↔', 860, 'M 80 300 L 780 300', 'M 295 515 L 80 300 L 295 85', 'M 565 515 L 780 300 L 565 85')
add('−', 560, 'M 80 290 L 480 290')
add('–', 570, 'M 65 280 L 505 280')
add('—', 920, 'M 65 280 L 855 280')
add('‘', 220, 'M 140 730 C 84 687 79 651 90 587')
add('’', 220, 'M 130 720 C 141 656 136 620 80 577')
add('‚', 220, 'M 130 50 C 141 -14 136 -50 80 -93')
add('‹', 300, 'M 235 440 L 75 270 L 235 100')
add('›', 300, 'M 75 440 L 235 270 L 75 100')
add('·', 240, 'M 120 290 L 120 295')
add('•', 310, 'M 155 287 L 155 298')

add('¦', 240, 'M 120 -150 L 120 235', 'M 120 395 L 120 780')
add('±', 560, *GLYPHS['+'][1], 'M 80 -30 L 480 -30')
ACCENTS['\u030c'] = 'M -130 190 L 0 70 L 130 190'

COVERAGE = sorted(set(range(32, 127)) | set(range(160, 256)) |
                  {ord(c) for c in 'ŒœŠšŽžŸƒˆ˜–—‘’‚“”„†‡•…‰‹›€™←↑→↓↔−'})


def outline(char, weight, angular=False, technical=False):
    if char in GLYPHS:
        return basic(char, weight * (1.7 if char == '•' else 1), angular, technical)
    if char in ('\xa0', '\xad'):
        return basic(' ' if char == '\xa0' else '-', weight, angular, technical)
    if char in ('Ø', 'ø', 'Ð'):
        base = {'Ø': 'O', 'ø': 'o', 'Ð': 'D'}[char]
        advance, path = basic(base, weight, angular, technical)
        slash = 'M 65 -15 L 585 715' if char == 'Ø' else 'M 75 -10 L 475 505'
        if char == 'Ð':
            slash = 'M 25 350 L 280 350'
        return advance, merge(path, stroked(slash, weight, angular, technical))
    if char in ('Œ', 'œ'):
        upper = char == 'Œ'
        wa, a = basic('O' if upper else 'o', weight, angular, technical)
        wb, b = basic('E' if upper else 'e', weight, angular, technical)
        shift = wa - 165
        return shift + wb, merge(a, transform(b, dx=shift))
    if char in ('“', '”', '„', '«', '»'):
        single = {'“': '‘', '”': '’', '„': '‚', '«': '‹', '»': '›'}[char]
        width, p = outline(single, weight, angular, technical)
        return width * 2 - 25, merge(p, transform(p, dx=width-25))
    if char == '…':
        width, p = basic('.', weight, angular, technical)
        return 3 * width, merge(p, transform(p, dx=width), transform(p, dx=2*width))
    if char in ('¡', '¿'):
        width, p = basic('!' if char == '¡' else '?', weight, angular, technical)
        return width, transform(p, -1, -1, width, 500)
    if char in ('©', '®'):
        width, p = basic('C' if char == '©' else 'R', weight, angular, technical)
        circle = stroked('M 360 730 C -55 730 -55 -30 360 -30 C 775 -30 775 730 360 730 Z', weight*0.65)
        return 720, merge(circle, transform(p, .55, .55, 190, 155))
    if char == '™':
        wt, t = basic('T', weight, angular, technical)
        wm, m = basic('M', weight, angular, technical)
        return 730, merge(transform(t, .5, .5, 20, 370), transform(m, .5, .5, 305, 370))
    if char in ('¹', '²', '³', 'ª', 'º'):
        base = {'¹': '1', '²': '2', '³': '3', 'ª': 'a', 'º': 'o'}[char]
        width, p = basic(base, weight, angular, technical)
        return round(width*.65+40), transform(p, .65, .65, 20, 310)
    if char in ('¼', '½', '¾'):
        num, den = {'¼': ('1','4'), '½': ('1','2'), '¾': ('3','4')}[char]
        _, a = basic(num, weight, angular, technical)
        _, b = basic(den, weight, angular, technical)
        return 840, merge(transform(a,.55,.55,10,345), transform(b,.55,.55,500,0), stroked('M 275 0 L 590 700', weight*.75))
    if char == '‰':
        width, p = basic('%', weight, angular, technical)
        _, zero = basic('0', weight, angular, technical)
        return 1070, merge(p, transform(zero,.5,.4,765,0))
    if char == 'ƒ':
        width, p = basic('f', weight, angular, technical)
        return width+100, transform(p, 1, 1, 35, -30)
    if char in ('¨', '¯', '´', '¸', 'ˆ', '˜'):
        if char == '¯':
            return 400, stroked('M 60 665 L 340 665', weight)
        accent = {'¨':'\u0308','´':'\u0301','¸':'\u0327','ˆ':'\u0302','˜':'\u0303'}[char]
        return 400, transform(stroked(ACCENTS[accent], weight*.8), dx=200, dy=500 if char != '¸' else 0)
    decomposed = unicodedata.normalize('NFD', char)
    if len(decomposed) == 2 and decomposed[0] in GLYPHS and decomposed[1] in ACCENTS:
        base, accent = decomposed
        advance, path = basic(base, weight, angular, technical)
        if base == 'i':  # Accent replaces the dot, it does not stack above it.
            path = stroked('M 117 0 L 117 490', weight, angular, technical)
        top = 700 if base.isupper() else 500
        dy = 0 if accent == '\u0327' else top
        mark = transform(stroked(ACCENTS[accent], weight*.8, angular, technical), dx=advance/2, dy=dy)
        return advance, merge(path, mark)
    raise ValueError(f'No original glyph drawing for U+{ord(char):04X} {char!r}')


def glyph_name(code):
    return 'uni%04X' % code


def drop_zero_length_segments(glyph):
    """Remove on-curve points that repeat the previous one on the integer grid.

    Skia's stroke and simplify can emit sliver edges far shorter than one font
    unit where a round join meets a butt cap. Whether the sliver appears depends
    on the CPU's floating-point evaluation: with the pinned skia-pathops 0.9.2
    wheels, macOS arm64 emits one in Text Medium's left arrow and Linux x86_64
    does not. After TrueType rounding that sliver is a zero-length segment, so
    dropping it changes no shape and gives every platform the same bytes.
    """
    if glyph.numberOfContours <= 0:
        return glyph
    coordinates, flags, ends, start = [], [], [], 0
    for end in glyph.endPtsOfContours:
        contour = []
        for index in range(start, end + 1):
            point, flag = tuple(glyph.coordinates[index]), glyph.flags[index]
            if contour and flag & 1 and contour[-1][1] & 1 and contour[-1][0] == point:
                continue
            contour.append((point, flag))
        # The contour closes implicitly; a final point equal to the first is redundant.
        while (len(contour) > 1 and contour[0][1] & 1 and contour[-1][1] & 1
               and contour[0][0] == contour[-1][0]):
            contour.pop()
        coordinates += [point for point, _ in contour]
        flags += [flag for _, flag in contour]
        ends.append(len(coordinates) - 1)
        start = end + 1
    glyph.coordinates = GlyphCoordinates(coordinates)
    glyph.flags = array('B', flags)
    glyph.endPtsOfContours = ends
    return glyph


def build(family, style, stem, width_scale=1, angular=False, bars=False, weight_class=400):
    fb = FontBuilder(1000, isTTF=True)
    order = ['.notdef'] + [glyph_name(c) for c in COVERAGE]
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap({c:glyph_name(c) for c in COVERAGE})
    glyphs, metrics = {}, {}
    for code, name in [(None, '.notdef')] + [(c, glyph_name(c)) for c in COVERAGE]:
        if code is None:
            advance = 600
            path = merge(stroked('M 90 0 L 90 700 L 510 700 L 510 0 Z', stem), stroked('M 150 100 L 450 600', stem))
        else:
            char = chr(code)
            # Heading faces have a deliberate small-cap-free uppercase alphabet.
            if family != 'Breaker Text' and char.islower() and char not in 'µƒ' and len(char.upper()) == 1:
                char = char.upper()
            if family == 'Breaker Text':
                advance, path = outline(char, stem, angular, technical=True)
            else:
                advance, path = heading(char, family, lambda c: outline(c, stem, False))
        path = transform(path, width_scale)
        pen = TTGlyphPen(None)
        path.draw(Cu2QuPen(pen, max_err=0.5, reverse_direction=True))
        glyph = drop_zero_length_segments(pen.glyph())
        glyphs[name] = glyph
        # Side bearing follows actual outline bounds, preserving advance intent.
        glyph.recalcBounds(glyphs)
        metrics[name] = (round(advance*width_scale), getattr(glyph, 'xMin', 0))
    fb.setupGlyf(glyphs)
    fb.setupHorizontalMetrics(metrics)
    fb.setupHorizontalHeader(ascent=1040, descent=-300, lineGap=0)
    fb.setupOS2(version=4, fsType=0, sTypoAscender=1040, sTypoDescender=-300, sTypoLineGap=0,
                usWinAscent=1040, usWinDescent=300, usWeightClass=weight_class,
                usWidthClass=7 if family=='Breaker Wide' else 5, sxHeight=500, sCapHeight=HEIGHTS.get(family,700),
                fsSelection=0xA0 if weight_class==700 else 0xC0)
    legacy_family = family if style in ('Regular', 'Bold') else family+' '+style
    fb.setupNameTable(dict(familyName=legacy_family, styleName=style if style in ('Regular','Bold') else 'Regular',
        typographicFamily=family, typographicSubfamily=style,
        uniqueFontIdentifier=f'1.000;CC0;{family.replace(" ", "")}-{style}',
        fullName=family+' '+style, psName=family.replace(' ','')+'-'+style,
        version='Version 1.000', copyright='Original Breaker font drawings. '+LICENSE,
        manufacturer='CommercialBreaker contributors', designer='CommercialBreaker contributors',
        description='Original proportional outlines drawn in Python. '+LICENSE,
        licenseDescription=LICENSE, licenseInfoURL='https://creativecommons.org/publicdomain/zero/1.0/'))
    fb.setupPost(italicAngle=0)
    fb.setupMaxp()
    fb.setupHead(created=EPOCH, modified=EPOCH, macStyle=1 if weight_class==700 else 0)
    # Pair positioning is shared by the original families, scaled with their width.
    pairs = {'AV':-60, 'AW':-45, 'AY':-65, 'AT':-35, 'VA':-60, 'WA':-45,
             'YA':-65, 'TA':-35, 'To':-45, 'Ta':-45, 'Te':-40, 'Yo':-50,
             'Va':-40, 'Vo':-40, 'Wo':-30, 'LT':-30, 'LY':-50, 'FA':-30,
             'PA':-35, 'Ty':-30, 'ry':-10, 'v.':-25, 'w.':-20, 'T.':-45}
    if family in ('Breaker Display', 'Breaker Wide'):
        pairs = DISPLAY_KERN if family == 'Breaker Display' else WIDE_KERN
    if family != 'Breaker Text':
        # Heading lowercase is an alias of uppercase, including pair spacing.
        upper_pairs = {pair.upper(): value for pair, value in pairs.items()}
        pairs = {a+b: value for pair, value in upper_pairs.items()
                 for a in sorted(set((pair[0], pair[0].lower())))
                 for b in sorted(set((pair[1], pair[1].lower())))}
    if family in ('Breaker Display', 'Breaker Wide'):
        family_pairs = DISPLAY_KERN if family == 'Breaker Display' else WIDE_KERN
        # Accented Latin capitals inherit the matching base-form spacing.
        # The heading face also maps lowercase to the same outlines.
        aliases = {}
        for code in COVERAGE:
            char = chr(code)
            base = unicodedata.normalize('NFD', char.upper())[0]
            if char in 'Øø':
                base = 'O'
            aliases.setdefault(base, []).append(char)
        pairs = {a+b: value for pair,value in family_pairs.items()
                 for a in aliases.get(pair[0], [pair[0]])
                 for b in aliases.get(pair[1], [pair[1]])}
    rules = '\n'.join(f'pos {glyph_name(ord(a))} {glyph_name(ord(b))} {round(v*width_scale)};'
                      for (a,b),v in pairs.items())
    addOpenTypeFeaturesFromString(fb.font, 'languagesystem DFLT dflt; languagesystem latn dflt; feature kern { '+rules+' } kern;')
    fb.font.recalcTimestamp = False
    output = BytesIO()
    fb.font.save(output, reorderTables=True)
    return output.getvalue()


FONTS = [('Breaker Text', style, stem, .9, False, False, weight)
         for style, stem, weight in [('Regular',62,400), ('Medium',74,500), ('SemiBold',86,600), ('Bold',100,700)]] + [
    ('Breaker Bars','Regular',110,1,False,True,400),
    ('Breaker Display','Regular',100,1,False,False,400),
    ('Breaker Wide','Regular',110,1,False,False,400)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='compare rebuilt bytes without writing outputs')
    args = parser.parse_args()
    failed = []
    for spec in FONTS:
        name = spec[0].replace(' ', '')+'-'+spec[1]+'.ttf'
        data = build(*spec)
        target = ROOT / name
        if args.check:
            if not target.is_file() or target.read_bytes() != data:
                failed.append(name)
            else:
                print('MATCH', name)
        else:
            target.write_bytes(data)
            print('BUILT', name, len(data), 'bytes', len(COVERAGE), 'codepoints')
    if failed:
        raise SystemExit('Rebuild required: '+', '.join(failed))


if __name__ == '__main__':
    main()
