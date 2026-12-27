"""Independent original filled-polygon heading alphabets.

SPDX-License-Identifier: CC0-1.0

Each alphabet is drawn here, independently of the Text letter drawings. These
are original constructions informed by broad retro broadcast design features;
no font outlines or logo contours are inputs. Display has a consistent 640-unit cap
height, upright stems, selective diagonals and deliberate stroke interruptions.
Bars uses upright rail geometry with segmented horizontal bands. Wide uses its
own lighter 650-unit geometric alphabet, open A and angular diagonal joins.
"""
import unicodedata
import pathops
from fontTools.pens.transformPen import TransformPen


def poly(*points):
    p = pathops.Path()
    p.moveTo(*points[0])
    for point in points[1:]:
        p.lineTo(*point)
    p.close()
    return p


def box(x, y, right, top):
    return poly((x,y),(right,y),(right,top),(x,top))


def bevel(x, y, right, top, cut=35):
    return poly((x+cut,y),(right-cut,y),(right,y+cut),(right,top-cut),
                (right-cut,top),(x+cut,top),(x,top-cut),(x,y+cut))


def union(*paths):
    result = pathops.Path()
    # Boolean union is required: raw contour concatenation can cancel overlapping
    # solids when subtraction outputs and hand-drawn polygons have opposite winding.
    for p in paths:
        result = pathops.op(result, p, pathops.PathOp.UNION, fix_winding=True)
    return result


def difference(outer, *holes):
    for hole in holes:
        outer = pathops.op(outer, hole, pathops.PathOp.DIFFERENCE, fix_winding=True)
    return outer


def move(p, sx=1, sy=1, dx=0, dy=0, shear=0):
    result=pathops.Path()
    p.draw(TransformPen(result.getPen(), (sx,0,shear,sy,dx,dy)))
    return result


def rounded_box(x, y, right, top, radius):
    """A controlled corner radius, rather than a rounded outside/sharp inside join."""
    r = radius
    k = r * .55228475
    p = pathops.Path()
    p.moveTo(x+r, y)
    p.lineTo(right-r, y)
    p.cubicTo(right-r+k, y, right, y+r-k, right, y+r)
    p.lineTo(right, top-r)
    p.cubicTo(right, top-r+k, right-r+k, top, right-r, top)
    p.lineTo(x+r, top)
    p.cubicTo(x+r-k, top, x, top-r+k, x, top-r)
    p.lineTo(x, y+r)
    p.cubicTo(x, y+r-k, x+r-k, y, x+r, y)
    p.close()
    return p


def segmented():
    """One upright skeleton, with measured interruptions and optical stroke weights."""
    d = {}

    def stroke(*points, width=100, closed=False):
        path = pathops.Path()
        path.moveTo(*points[0])
        for point in points[1:]:
            path.lineTo(*point)
        if closed:
            path.close()
        path.stroke(width, pathops.LineCap.ROUND_CAP, pathops.LineJoin.ROUND_JOIN, 4)
        path.convertConicsToQuads(.25)
        return pathops.simplify(path, fix_winding=True)

    def interrupted(start, end, *positions, gap=44, width=94):
        # Centerline endpoints include a half-stroke allowance on each side:
        # the visible gap between rounded terminals is gap, not gap minus width.
        dx, dy = end[0]-start[0], end[1]-start[1]
        length = (dx*dx + dy*dy)**.5
        half_cut = (gap+width)/(2*length)
        sections = []
        previous = 0
        for t in (*positions, 1+half_cut):
            stop = min(1, t-half_cut)
            if stop > previous:
                sections.append(stroke((start[0]+previous*dx, start[1]+previous*dy),
                                       (start[0]+stop*dx, start[1]+stop*dy), width=width))
            previous = t+half_cut
        return union(*sections)

    def put(char, width, *parts):
        d[char] = (width, union(*parts))

    # Round bowls receive a six-unit overshoot; their strokes remain slightly
    # stronger than straight stems, while horizontal bars are slightly lighter.
    ring = difference(rounded_box(45,-6,585,646,115),
                      rounded_box(149,88,481,552,40))
    left = stroke((95,50),(95,590))
    put('A',650,stroke((65,50),(535,590),(535,50)),
        stroke((211,220),(393,220),width=92))
    put('B',640,difference(rounded_box(45,0,575,640,90),
        rounded_box(145,359,473,547,34),rounded_box(145,93,478,267,34)))
    put('C',640,difference(ring,box(412,164,650,476)))
    put('D',665,difference(rounded_box(45,0,600,640,140),
        rounded_box(145,94,497,546,57)),box(45,0,145,640))
    put('E',595,left,stroke((95,594),(510,594),width=92),
        stroke((95,46),(510,46),width=92),stroke((231,320),(466,320),width=92))
    put('F',585,left,stroke((95,594),(510,594),width=92),stroke((231,320),(466,320),width=92))
    put('G',665,difference(ring,box(415,341,655,480)),box(360,263,585,357))
    put('H',665,left,stroke((565,50),(565,590)),stroke((233,320),(427,320),width=92))
    put('I',285,stroke((142,50),(142,590)))
    put('J',590,difference(rounded_box(45,0,535,640,110),
        rounded_box(145,94,435,720,34),box(-10,252,285,720)))
    put('K',660,left,stroke((230,320),(555,592),width=96),
        stroke((230,320),(555,48),width=96))
    put('L',570,left,stroke((95,46),(493,46),width=92))
    # Both bays in M share an angle. Its interruption lies on the second ramp,
    # so the repeated rhythm survives without a floating half-height diagonal.
    put('M',820,stroke((70,50),(395,590),(395,50)),
        interrupted((395,50),(720,590),.30),stroke((720,50),(720,590)))
    # A central break leaves two anchored halves, with no floating diagonal or
    # short corner stubs competing with the full-height uprights.
    put('N',660,left,stroke((560,50),(560,590)),
        interrupted((95,590),(560,50),.5))
    put('O',640,ring)
    put('P',640,left,difference(rounded_box(45,274,580,640,88),
        rounded_box(145,368,477,547,34)))
    put('Q',675,ring,stroke((408,167),(578,-40),width=96))
    put('R',660,left,difference(rounded_box(45,286,580,640,88),
        rounded_box(145,380,477,547,34)),
        interrupted((380,308),(560,48),.24,width=96))
    put('S',640,difference(rounded_box(45,-6,585,646,94),
        rounded_box(145,366,680,552,35),rounded_box(-50,88,481,273,35)))
    put('T',635,stroke((65,594),(570,594),width=92),stroke((317,451),(317,50)))
    put('U',650,difference(rounded_box(45,-6,595,640,120),
        rounded_box(145,88,495,735,42)),
        stroke((95,520),(95,590)),stroke((545,520),(545,590)))
    put('V',650,stroke((65,590),(315,50),(565,590)))
    w = stroke((65,590),(242,50),(420,490),(598,50),(775,590))
    put('W',875,w)
    diagonal = stroke((85,590),(555,50))
    crossing = interrupted((85,50),(555,590),.5,gap=188,width=96)
    put('X',655,diagonal,crossing)
    put('Y',645,stroke((75,590),(322,333),(569,590)),stroke((322,196),(322,50)))
    put('Z',640,stroke((90,590),(550,590),(90,50),(550,50)))
    put('0',640,ring,stroke((315,316),(315,324)))
    put('1',405,stroke((85,445),(300,590),(300,50)))
    put('2',635,stroke((95,477),(95,527),(160,590),(460,590),(535,515),
                        (535,420),(95,50),(535,50)))
    put('3',635,stroke((90,590),(465,590),(535,520),(535,390),(465,320)),
        stroke((272,320),(465,320),(535,250),(535,120),(465,50),(90,50)))
    put('4',650,stroke((330,590),(75,237),(550,237)),stroke((550,590),(550,50)))
    put('5',635,stroke((535,590),(95,590),(95,326),(460,326),(535,251),
                        (535,120),(465,50),(90,50)))
    put('6',640,difference(rounded_box(45,-6,585,646,94),
        rounded_box(145,88,481,267,34),rounded_box(145,366,690,552,35)))
    put('7',640,stroke((90,590),(550,590),(203,50)))
    put('8',640,difference(rounded_box(45,-6,585,646,94),
        rounded_box(149,364,481,552,35),rounded_box(145,88,485,272,35)))
    put('9',640,difference(rounded_box(45,-6,585,646,94),
        rounded_box(149,366,481,552,35),rounded_box(-50,88,481,272,35)))
    return d


def rails():
    """Upright segmented architecture, with broad square joins and rail caps."""
    d={}
    def put(c,w,*parts): d[c]=(w,union(*parts))
    l=box(45,0,175,610); r=box(495,0,625,610)
    t=box(45,480,625,610); b=box(45,0,625,130); m=box(45,245,625,375)
    ring=difference(box(45,0,625,610),box(175,130,495,480))
    put('A',670,poly((45,0),(45,450),(205,610),(465,610),(625,450),(625,0),(495,0),(495,235),(175,235),(175,0)),box(175,235,495,365))
    # The upper aperture is square; rails remain flat across the cap.
    d['A']=(670,difference(d['A'][1],box(175,365,495,480)))
    put('B',685,difference(poly((45,0),(550,0),(640,90),(640,245),(600,305),(640,365),(640,520),(550,610),(45,610)),box(175,370,490,480),box(175,130,490,240)))
    put('C',670,difference(ring,box(425,130,700,480)))
    put('D',690,difference(poly((45,0),(495,0),(640,145),(640,465),(495,610),(45,610)),box(175,130,490,480)))
    put('E',650,l,box(45,480,615,610),box(45,0,615,130),box(45,245,550,375))
    put('F',640,l,box(45,480,615,610),box(45,245,550,375))
    put('G',685,difference(ring,box(445,345,700,480)),box(355,245,625,375))
    put('H',675,l,r,m)
    put('I',365,box(45,480,320,610),box(120,0,245,610),box(45,0,320,130))
    put('J',665,difference(ring,box(0,275,450,700)))
    put('K',680,l,poly((165,210),(430,610),(625,610),(395,305),(650,0),(455,0)))
    put('L',620,l,box(45,0,580,130))
    put('M',860,box(45,0,175,610),box(685,0,815,610),poly((170,610),(305,610),(430,330),(555,610),(690,610),(505,120),(355,120)))
    put('N',690,l,box(515,0,645,610),poly((150,610),(285,610),(540,0),(400,0)))
    put('O',670,ring)
    put('P',670,l,difference(box(45,230,625,610),box(175,360,495,480)))
    put('Q',685,ring,poly((355,160),(505,160),(670,-100),(520,-100)))
    put('R',685,l,difference(box(45,245,625,610),box(175,375,495,480)),poly((325,260),(480,260),(650,0),(485,0)))
    put('S',670,difference(box(45,0,625,610),box(175,375,700,480),box(-10,130,495,245)))
    put('T',665,box(35,480,630,610),box(267,0,398,610))
    put('U',670,difference(ring,box(175,450,495,700)))
    put('V',680,poly((30,610),(180,610),(340,155),(500,610),(650,610),(430,0),(250,0)))
    put('W',940,poly((25,610),(170,610),(280,170),(400,500),(540,500),(660,170),(770,610),(915,610),(760,0),(575,0),(470,265),(365,0),(180,0)))
    put('X',680,poly((30,610),(200,610),(340,410),(480,610),(650,610),(425,305),(650,0),(480,0),(340,200),(200,0),(30,0),(255,305)))
    put('Y',680,poly((30,610),(195,610),(340,385),(485,610),(650,610),(405,245),(405,0),(275,0),(275,245)))
    put('Z',670,poly((45,610),(625,610),(625,475),(230,130),(625,130),(625,0),(45,0),(45,135),(440,480),(45,480)))
    put('0',670,ring,poly((175,130),(245,130),(495,480),(425,480)))
    put('1',425,box(235,0,365,610),poly((45,435),(235,610),(365,610),(365,440),(175,310),(45,310)))
    put('2',670,poly((45,610),(625,610),(625,250),(175,250),(175,130),(625,130),(625,0),(45,0),(45,380),(495,380),(495,480),(45,480)))
    put('3',660,box(45,480,620,610),box(45,0,620,130),box(220,245,620,375),box(490,0,620,610))
    put('4',670,box(45,245,625,375),box(495,0,625,610),box(45,245,175,610))
    put('5',670,poly((45,610),(625,610),(625,480),(175,480),(175,375),(625,375),(625,0),(45,0),(45,130),(495,130),(495,245),(45,245)))
    put('6',670,difference(box(45,0,625,610),box(175,130,495,245),box(175,375,700,480)))
    put('7',670,poly((45,610),(625,610),(625,475),(280,0),(110,0),(455,480),(45,480)))
    put('8',670,difference(box(45,0,625,610),box(175,375,495,480),box(175,130,495,245)))
    put('9',670,difference(box(45,0,625,610),box(175,375,495,480),box(-10,130,495,245)))
    # This is a dedicated segmented face: substantial rails, not thin cuts in Text.
    cuts=union(*(box(-100,y,1200,y+26) for y in (88,188,288,388,488)))
    return {c:(w,difference(p,cuts)) for c,(w,p) in d.items()}


def ellipse(x,y,right,top):
    p=pathops.Path()
    cx=(x+right)/2;cy=(y+top)/2;rx=(right-x)/2;ry=(top-y)/2;k=.55228475
    p.moveTo(cx,top)
    p.cubicTo(cx+rx*k,top,right,cy+ry*k,right,cy)
    p.cubicTo(right,cy-ry*k,cx+rx*k,y,cx,y)
    p.cubicTo(cx-rx*k,y,x,cy-ry*k,x,cy)
    p.cubicTo(x,cy+ry*k,cx-rx*k,top,cx,top)
    p.close()
    return p


def wide():
    """A separate modern alphabet with open triangular A and angular diagonal joins."""
    d={}
    def put(c,w,*parts): d[c]=(w,union(*parts))
    l=box(55,0,145,650); r=box(635,0,725,650)
    ring=difference(ellipse(55,0,725,650),ellipse(145,90,635,560))
    put('A',800,poly((35,0),(333,650),(467,650),(765,0),(657,0),(400,548),(143,0)))
    put('B',800,difference(bevel(55,0,740,650,55),box(145,365,640,560),box(145,90,640,275)))
    open_arc=difference(ring,poly((390,325),(1200,1005),(1200,-355)))
    put('C',780,open_arc)
    put('D',810,difference(poly((55,0),(610,0),(755,145),(755,505),(610,650),(55,650)),poly((145,90),(567,90),(655,178),(655,472),(567,560),(145,560))))
    put('E',735,l,box(55,560,705,650),box(55,0,705,90),box(55,275,620,365))
    put('F',735,l,box(55,560,705,650),box(55,275,620,365))
    g_arc=difference(ring,poly((390,325),(1200,1005),(1200,325)))
    put('G',800,g_arc,box(435,275,725,365),box(635,125,725,325))
    put('H',795,l,r,box(55,275,725,365))
    put('I',285,box(95,0,190,650))
    put('J',765,difference(bevel(55,0,710,650,65),box(145,90,620,720),box(-10,265,260,720)))
    put('K',810,l,poly((125,295),(610,650),(750,650),(360,315),(775,0),(620,0)))
    put('L',730,l,box(55,0,695,90))
    put('M',1020,poly((55,0),(55,650),(150,650),(505,170),(865,650),(965,650),(965,0),(870,0),(870,485),(560,55),(450,55),(150,485),(150,0)))
    # The diagonal enters both complete stems at their outer corners. A narrow
    # top attachment otherwise makes the left stem appear unrelated to the ramp.
    put('N',820,l,box(670,0,765,650),poly((55,650),(175,650),(765,0),(645,0)))
    put('O',780,ring)
    put('P',785,l,difference(bevel(55,245,730,650,55),box(145,335,630,560)))
    put('Q',810,ring,poly((465,170),(575,170),(795,-110),(685,-110)))
    put('R',810,l,difference(bevel(55,265,735,650,55),box(145,355,635,560)),poly((445,295),(555,295),(780,0),(655,0)))
    put('S',785,difference(bevel(55,0,730,650,45),box(145,365,800,560),box(-10,90,635,275)))
    put('T',775,box(30,560,745,650),box(340,0,435,650))
    u=pathops.Path()
    u.moveTo(55,650);u.lineTo(145,650);u.lineTo(145,210)
    u.cubicTo(145,120,225,90,390,90);u.cubicTo(555,90,635,120,635,210)
    u.lineTo(635,650);u.lineTo(725,650);u.lineTo(725,210)
    u.cubicTo(725,55,620,0,390,0);u.cubicTo(160,0,55,55,55,210);u.close()
    put('U',790,u)
    put('V',800,poly((30,650),(140,650),(400,100),(660,650),(770,650),(465,0),(335,0)))
    put('W',1120,poly((30,650),(140,650),(315,110),(510,545),(610,545),(805,110),(980,650),(1090,650),(875,0),(740,0),(560,410),(380,0),(245,0)))
    put('X',795,poly((35,650),(155,650),(397,395),(640,650),(760,650),(455,325),(760,0),(640,0),(397,255),(155,0),(35,0),(340,325)))
    put('Y',795,poly((30,650),(150,650),(397,360),(645,650),(765,650),(445,275),(445,0),(350,0),(350,275)))
    put('Z',780,poly((55,650),(725,650),(725,555),(205,90),(725,90),(725,0),(55,0),(55,95),(575,560),(55,560)))
    put('0',780,ring,poly((145,90),(210,90),(635,560),(570,560)))
    put('1',465,poly((55,445),(270,650),(365,650),(365,0),(270,0),(270,520),(55,315)))
    put('2',780,poly((55,650),(725,650),(725,305),(145,90),(725,90),(725,0),(55,0),(55,150),(630,365),(630,560),(55,560)))
    put('3',765,box(55,560,710,650),box(55,0,710,90),box(265,275,710,365),box(620,0,710,650))
    put('4',785,box(630,0,725,650),box(55,235,725,325),poly((55,325),(340,650),(465,650),(175,325),(175,235),(55,235)))
    put('5',780,poly((55,650),(725,650),(725,560),(145,560),(145,365),(725,365),(725,0),(55,0),(55,90),(630,90),(630,275),(55,275)))
    put('6',780,difference(bevel(55,0,725,650,45),box(145,90,635,275),box(145,365,800,560)))
    put('7',775,poly((55,650),(725,650),(725,550),(290,0),(165,0),(610,560),(55,560)))
    put('8',780,difference(bevel(55,0,725,650,45),box(145,365,635,560),box(145,90,635,275)))
    put('9',780,difference(bevel(55,0,725,650,45),box(145,365,635,560),box(-10,90,635,275)))
    strengthened = {}
    for char, (width, path) in d.items():
        edge = pathops.Path(path)
        edge.stroke(20, pathops.LineCap.ROUND_CAP, pathops.LineJoin.ROUND_JOIN, 4)
        edge.convertConicsToQuads(.25)
        strengthened[char] = (width, move(union(path, edge), sy=650/670, dy=6500/670))
    return strengthened


ALPHABETS={'Breaker Display': segmented(), 'Breaker Bars': rails(), 'Breaker Wide': wide()}
HEIGHTS={'Breaker Display':640, 'Breaker Bars':610, 'Breaker Wide':650}


def accent(mark, x, top):
    """Original polygon accents, sized for heavy heading caps."""
    marks={
        '\u0300':poly((-135,175),(-40,175),(65,65),(-30,65)),
        '\u0301':poly((-65,65),(30,65),(135,175),(40,175)),
        '\u0302':poly((-165,65),(-55,185),(55,185),(165,65),(65,65),(0,130),(-65,65)),
        '\u030c':poly((-165,185),(-65,185),(0,120),(65,185),(165,185),(55,65),(-55,65)),
        '\u0308':union(box(-145,80,-50,175),box(50,80,145,175)),
        '\u0303':poly((-170,80),(-90,175),(-25,175),(75,100),(125,160),(180,105),(95,15),(30,15),(-65,90),(-110,35)),
        '\u030a':difference(bevel(-100,50,100,235,25),box(-35,105,35,180)),
        '\u0327':poly((-40,-5),(40,-5),(20,-65),(85,-100),(85,-190),(-75,-215),(-90,-155),(15,-140),(15,-120),(-75,-85)),
    }
    return move(marks[mark],dx=x,dy=0 if mark=='\u0327' else top)


def heading(char, family, fallback):
    alphabet=ALPHABETS[family]
    cap=HEIGHTS[family]
    def get(c):
        upper=c.upper()
        if len(upper)==1 and upper in alphabet:
            return alphabet[upper]
        decomposition=unicodedata.normalize('NFD',upper)
        if len(decomposition)==2 and decomposition[0] in alphabet and unicodedata.combining(decomposition[1]):
            width,base=alphabet[decomposition[0]]
            return width,union(base,accent(decomposition[1],width/2,cap))
        if c in 'ÆæŒœ':
            a,b=('A','E') if c in 'Ææ' else ('O','E')
            wa,pa=alphabet[a]; wb,pb=alphabet[b]
            return (wa+wb)*.7,union(move(pa,.7),move(pb,.7,dx=wa*.7-20))
        if c in 'Øø':
            w,p=alphabet['O']
            return w,union(p,poly((75,0),(170,0),(w-75,cap),(w-170,cap)))
        if c in 'Ðð':
            w,p=alphabet['D']
            return w,union(p,box(0,cap*.43,w*.45,cap*.58))
        if c in 'Þþ':
            w,p=alphabet['P']
            return w,union(move(p,1,.72,dy=35),box(40,0,145,cap))
        if c=='ß':
            w,p=alphabet['S']
            return w*1.55,union(move(p,.75),move(p,.75,dx=w*.8))
        if c=='µ':
            w,p=alphabet['U']
            return w,union(p,box(45,-180,145,150))
        if c=='ƒ':
            w,p=alphabet['F'];return w,move(p,dy=-70)
        if c in '¹²³ªº':
            base={'¹':'1','²':'2','³':'3','ª':'A','º':'O'}[c]
            w,p=alphabet[base];return w*.6,move(p,.6,.6,dy=cap*.45)
        if c in '¼½¾':
            a,b={'¼':('1','4'),'½':('1','2'),'¾':('3','4')}[c]
            wa,pa=alphabet[a];wb,pb=alphabet[b]
            return 900,union(move(pa,.52,.52,dy=cap*.48),move(pb,.52,.52,dx=505),poly((300,0),(375,0),(620,cap),(545,cap)))
        if c in '©®™':
            if c=='™':
                wt,pt=alphabet['T'];wm,pm=alphabet['M']
                return 800,union(move(pt,.45,.45,dy=cap*.6),move(pm,.45,.45,dx=wt*.45,dy=cap*.6))
            w,p=alphabet['C' if c=='©' else 'R']
            surround=difference(bevel(35,-35,765,cap+75,50),bevel(90,20,710,cap+20,25))
            return 800,union(surround,move(p,.65,.65,dx=140,dy=cap*.17))
        # Punctuation retains the shared symbol drawings, matched to each cap height.
        w,p=fallback(c)
        return w,move(p,1,cap/700)
    width,path=get(char)
    if family in ('Breaker Display', 'Breaker Wide'):
        bearings = DISPLAY_BEARINGS if family == 'Breaker Display' else WIDE_BEARINGS
        # Translate the complete glyph, including its accents, preserving all
        # outline geometry while deriving spacing from its visible silhouette.
        base=unicodedata.normalize('NFD',char.upper())[0]
        if char in 'Øø':
            base='O'
        if base in bearings:
            left,right=bearings[base]
            x_min,_y_min,x_max,_y_max=path.bounds
            shift=round(left-x_min)
            path=move(path,dx=shift)
            width=round(x_max)+shift+right
    return round(width),path


# Wide uses its own optical pairs: straight, round and diagonal forms have
# different white-space relationships from the heavy Display/Bars alphabets.
WIDE_KERN = {
    'NO':-10, 'ON':-10, 'OW':-30,
    'MI':12, 'IM':12, 'NI':8, 'IN':8,
    'AV':-60, 'AW':-45, 'AY':-65, 'AT':-45,
    'VA':-60, 'WA':-45, 'YA':-65, 'TA':-45,
    'FA':-35, 'PA':-40, 'RA':-10, 'LA':30,
    'LT':-45, 'LV':-40, 'LW':-30, 'LY':-55,
    'AO':-15, 'OA':-15, 'AC':-15, 'GA':-10,
    'CO':-10, 'OC':-10, 'OO':-10, 'OG':-10, 'GO':-10,
    'VO':-25, 'WO':-20, 'YO':-45, 'TO':-35, 'FO':-10,
    # Balance C between T's overhang and H's straight stem in WATCH.
    'VC':-25, 'WC':-20, 'YC':-45, 'TC':-55, 'CH':60,
    'VG':-20, 'WG':-15, 'YG':-40, 'TG':-30,
    'VQ':-25, 'WQ':-20, 'YQ':-45, 'TQ':-35,
    'V.':-35, 'W.':-25, 'Y.':-45, 'T.':-35,
}


# Round sides need less whitespace; the open right of C needs still less.
# I is a narrow stem, rather than a stem centered in a wide empty drawing cell.
WIDE_BEARINGS = {c:(45,45) for c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'}
WIDE_BEARINGS.update({c:(35,35) for c in 'O0'})
WIDE_BEARINGS.update({c:(20,20) for c in 'AVWXY'})
WIDE_BEARINGS.update({'C':(35,25), 'G':(35,40), 'Q':(35,25), 'I':(45,45),
                      'J':(35,40), 'K':(45,25), 'L':(45,25), 'T':(25,25),
                      'B':(45,40), 'D':(45,35), 'R':(45,30), 'S':(40,40)})


# A and M end in upright stems but begin on diagonals. Their right side must
# therefore space like H/N, not inherit the symmetrical spacing of V/W.
DISPLAY_BEARINGS = {c:(43,43) for c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'}
DISPLAY_BEARINGS.update({c:(34,34) for c in 'OQ0689'})
DISPLAY_BEARINGS.update({c:(22,22) for c in 'VWXY'})
DISPLAY_BEARINGS.update({'A':(24,43), 'M':(24,43), 'T':(22,22), 'I':(40,40),
                         'C':(34,27), 'G':(34,38), 'S':(36,36),
                         'L':(43,27), 'K':(43,26), 'R':(43,28), 'J':(32,43)})
DISPLAY_KERN = {
    'NO':-5, 'ON':-5, 'NN':0, 'OO':-5,
    'AV':-15, 'AW':-10, 'AY':-20, 'AT':-15,
    'VA':-20, 'WA':-18, 'YA':-25, 'TA':-25,
    'AO':-5, 'OA':-8, 'AM':-5, 'MA':-8,
    'LA':12, 'LT':-20, 'LV':-12, 'LW':-8, 'LY':-22,
    'PA':-15, 'FA':-12, 'RA':-5,
    'VO':-12, 'WO':-8, 'OW':-12, 'YO':-20, 'TO':-18,
    'TC':-18, 'TG':-18, 'TQ':-18,
    'V.':-20, 'W.':-15, 'Y.':-25, 'T.':-25,
}
