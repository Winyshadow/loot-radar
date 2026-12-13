"""Loot Radar Display: our own all-caps headline lettering, drawn from scratch.

Style: wide and geometric, one even stroke, soft round corners, and a 45-degree chamfer on the
top-left (and often bottom-right) corner as its signature cut. Every letter is a centre line
("skeleton") that gets a stroke of width W; the outlines are computed here, so the same data
draws the preview (SVG) and builds the font file (fontTools).
"""
import math

CAP = 700          # cap height (font units, 1000 per em)
SB = 64            # side bearing on each side


def _norm(x, y):
    l = math.hypot(x, y) or 1
    return x / l, y / l


def _isect(p, d, q, e):
    den = d[0] * e[1] - d[1] * e[0]
    if abs(den) < 1e-9:
        return None
    t = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / den
    return p[0] + d[0] * t, p[1] + d[1] * t


def _area(poly):
    return sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1] for i in range(len(poly))) / 2


def _dedupe(pts, closed):
    out = []
    for p in pts:
        if not out or math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > .5:
            out.append(p)
    if closed and len(out) > 2 and math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) < .5:
        out.pop()
    return out


def _corner(prev, c, nxt, kind, size):
    """Points that replace vertex c: square (miter), 45-degree chamfer, or round."""
    if kind == "s":
        return [c]
    din, dout = _norm(c[0] - prev[0], c[1] - prev[1]), _norm(nxt[0] - c[0], nxt[1] - c[1])
    a = (c[0] - din[0] * size, c[1] - din[1] * size)
    b = (c[0] + dout[0] * size, c[1] + dout[1] * size)
    if kind == "c":
        return [a, b]
    cen = (a[0] + dout[0] * size, a[1] + dout[1] * size)
    a0, a1 = math.atan2(a[1] - cen[1], a[0] - cen[0]), math.atan2(b[1] - cen[1], b[0] - cen[0])
    da = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
    n = max(4, int(abs(da) / math.radians(5)))
    return [(cen[0] + size * math.cos(a0 + da * i / n), cen[1] + size * math.sin(a0 + da * i / n)) for i in range(n + 1)]


def path(*items, closed=False):
    """Items are (x, y) or (x, y, kind, size) with kind 's' square, 'c' chamfer, 'r' round."""
    pts = [it[:2] for it in items]
    out = []
    for i, it in enumerate(items):
        if len(it) == 4 and (closed or 0 < i < len(items) - 1):
            out += _corner(pts[i - 1], pts[i], pts[(i + 1) % len(pts)], it[2], it[3])
        else:
            out.append(pts[i])
    return _dedupe(out, closed)


def stroke(pts, w, closed=False, cap0=None, cap1=None):
    """Outline(s) of a centre line stroked with width w. cap0/cap1: direction of the end cut
    (None = square to the stroke, (1, 0) = level with the baseline / cap line)."""
    hw = w / 2
    n = len(pts)
    segs = n if closed else n - 1
    dirs = [_norm(pts[(i + 1) % n][0] - pts[i][0], pts[(i + 1) % n][1] - pts[i][1]) for i in range(segs)]
    nrm = [(-d[1], d[0]) for d in dirs]

    def side(sg):
        res = []
        for i in range(n):
            if not closed and i == 0:
                d, nn = dirs[0], nrm[0]
                q = (pts[0][0] + nn[0] * hw * sg, pts[0][1] + nn[1] * hw * sg)
                res.append(_isect(q, d, pts[0], cap0) if cap0 else q)
            elif not closed and i == n - 1:
                d, nn = dirs[-1], nrm[-1]
                q = (pts[-1][0] + nn[0] * hw * sg, pts[-1][1] + nn[1] * hw * sg)
                res.append(_isect(q, d, pts[-1], cap1) if cap1 else q)
            else:
                d0, n0, d1, n1 = dirs[i - 1], nrm[i - 1], dirs[i % segs], nrm[i % segs]
                q0 = (pts[i][0] + n0[0] * hw * sg, pts[i][1] + n0[1] * hw * sg)
                q1 = (pts[i][0] + n1[0] * hw * sg, pts[i][1] + n1[1] * hw * sg)
                res.append(_isect(q0, d0, q1, d1) or q1)
        return res

    left, right = side(1), side(-1)
    if closed:
        a, b = left, right[::-1]
        outer, inner = (a, b) if abs(_area(a)) > abs(_area(b)) else (b, a)
        if _area(outer) > 0:
            outer = outer[::-1]
        if _area(inner) < 0:
            inner = inner[::-1]
        return [outer, inner]
    poly = left + right[::-1]
    return [poly[::-1] if _area(poly) > 0 else poly]   # clockwise = filled (TrueType)


H = (1, 0)   # end cut level with the baseline / cap line


def build(W):
    """All glyphs for stroke width W: {char: (advance, [contours])}."""
    h = W / 2
    T, Bt = CAP - h, h
    M = CAP / 2
    rc, ch, rm = 150, 118, 118    # round corner, chamfer, small round (centre line)
    G = {}

    def add(c, body, *strokes):
        cont = []
        for s in strokes:
            cont += s
        G[c] = (body + 2 * SB, [[(x + SB, y) for x, y in poly] for poly in cont])

    def S(pts, **k):
        return stroke(pts, W, **k)

    def box(x0, y0, x1, y1, bl, br, tr, tl):
        return S(path((x0, y0) + bl, (x1, y0) + br, (x1, y1) + tr, (x0, y1) + tl, closed=True), closed=True)

    r, c, s = ("r", rc), ("c", ch), ("s", 0)

    # ---- letters
    B = 720; L, R = h, B - h
    add("O", B, box(L, Bt, R, T, r, c, r, c))
    add("Q", B, box(L, Bt, R, T, r, c, r, c), S([(B * .58, 210), (B + 30, -60)], cap1=H))
    add("C", B, S(path((B, T), (L, T) + c, (L, Bt) + r, (B, Bt))))
    add("G", B, S(path((B, T), (L, T) + c, (L, Bt) + r, (R, Bt) + c, (R, M - 10) , (B * .52, M - 10))))
    add("D", 680, box(h, Bt, 680 - h, T, s, c, r, s))
    add("U", B, S(path((L, CAP), (L, Bt) + r, (R, Bt) + c, (R, CAP))))

    B = 640; L, R = h, B - h
    add("A", B, S(path((L, 0), (B / 2 - 70, T), (B / 2 + 70, T), (R, 0)), cap0=H, cap1=H),
        S([(L + 70, 250), (R - 70, 250)]))
    add("B", B, box(L, Bt, R, M + 10, s, c, r, s), box(L, M + 10, R - 50, T, s, r, c, s))
    add("P", B, box(L, M - 20, R, T, s, r, c, s), S([(L, 0), (L, T)]))
    add("R", B, box(L, M - 20, R, T, s, r, c, s), S([(L, 0), (L, T)]), S([(L + 150, M - 20), (R, 0)], cap0=H, cap1=H))
    add("H", B, S([(L, 0), (L, CAP)]), S([(R, 0), (R, CAP)]), S([(L, M), (R, M)]))
    add("K", B, S([(L, 0), (L, CAP)]), S([(L, 250), (R, CAP)], cap0=H, cap1=H), S([(L + 190, 420), (R, 0)], cap0=H, cap1=H))
    add("N", B, S([(L, 0), (L, CAP)]), S([(R, 0), (R, CAP)]), S([(L, CAP), (R, 0)], cap0=H, cap1=H))
    add("S", B, S(path((B, T), (L, T) + c, (L, M) + ("r", rm), (R, M) + ("r", rm), (R, Bt) + c, (0, Bt))))
    add("T", B, S([(0, T), (B, T)]), S([(B / 2, 0), (B / 2, T)]))
    add("V", B, S(path((L, CAP), (B / 2 - 60, Bt), (B / 2 + 60, Bt), (R, CAP)), cap0=H, cap1=H))
    add("X", B, S([(L, 0), (R, CAP)], cap0=H, cap1=H), S([(L, CAP), (R, 0)], cap0=H, cap1=H))
    add("Y", B, S(path((L, CAP), (B / 2, M - 10), (R, CAP)), cap0=H, cap1=H), S([(B / 2, 0), (B / 2, M)]))
    add("Z", B, S([(0, T), (B, T)]), S([(0, Bt), (B, Bt)]), S([(R - 20, CAP), (L + 20, 0)], cap0=H, cap1=H))

    B = 560; L, R = h, B - h
    add("E", B, S(path((B, T), (L, T) + c, (L, Bt) + s, (B, Bt))), S([(L, M), (B - 70, M)]))
    add("F", B, S(path((B, T), (L, T) + c, (L, 0))), S([(L, M), (B - 70, M)]))
    add("L", B, S(path((L, CAP), (L, Bt) + s, (B, Bt))))
    add("J", B, S(path((R, CAP), (R, Bt) + r, (L, Bt) + s, (L, 230))))
    add("I", W, S([(h, 0), (h, CAP)]))

    B = 880; L, R = h, B - h
    add("M", B, S([(L, 0), (L, CAP)]), S([(R, 0), (R, CAP)]), S(path((L, CAP), (B / 2, 200), (R, CAP)), cap0=H, cap1=H))
    add("W", B, S(path((L, CAP), (B * .27 - 40, Bt), (B * .27 + 40, Bt), (B / 2, 520), (B * .73 - 40, Bt), (B * .73 + 40, Bt), (R, CAP)), cap0=H, cap1=H))

    # ---- digits
    B = 620; L, R = h, B - h
    add("0", B, box(L, Bt, R, T, r, c, r, c), S([(L + 120, 190), (R - 120, CAP - 190)]))
    add("1", 420, S([(420 - h - 40, 0), (420 - h - 40, CAP)]), S([(420 - h - 40, T), (40, T - 150)]))
    add("2", B, S(path((0, T), (R, T) + ("r", rm), (R, M) + c, (L, M) + c, (L, Bt) + s, (B, Bt))))
    add("3", B, S(path((0, T), (R, T) + ("r", rm), (R, Bt) + c, (0, Bt))), S([(L + 110, M), (R, M)]))
    add("4", B, S(path((L, CAP), (L, M - 60) + s, (B, M - 60))), S([(R - 40, 0), (R - 40, CAP - 120)]))
    add("5", B, S(path((B, T), (L, T) + s, (L, M + 10) + s, (R, M + 10) + ("r", rm), (R, Bt) + c, (0, Bt))))
    add("6", B, S(path((B, T), (L, T) + c, (L, M + 10))), box(L, Bt, R, M + 10, r, c, r, s))
    add("7", B, S(path((0, T), (R, T) + s, (B * .36, 0)), cap1=H))
    add("8", B, box(L + 30, M + 10, R - 30, T, s, r, c, r), box(L, Bt, R, M + 10, r, c, s, s))
    add("9", B, box(L, M - 10, R, T, r, s, r, c), S(path((R, M), (R, Bt) + c, (0, Bt))))

    # ---- punctuation
    dot = lambda x, y: S([(x, y), (x, y + W)])
    add(".", W, dot(h, 0))
    add(",", W + 30, S([(h + 30, W), (h - 10, -130)], cap0=H, cap1=H))
    add(":", W, dot(h, 0), dot(h, 430))
    add("·", W, dot(h, M - h))
    add("-", 320, S([(0, M - 10), (320, M - 10)]))
    add("+", 480, S([(0, M - 10), (480, M - 10)]), S([(240, M - 250), (240, M + 230)]))
    add("!", W, S([(h, 230), (h, CAP)]), dot(h, 0))
    add("?", 540, S(path((0, T), (540 - h, T) + ("r", rm), (540 - h, M + 40) + c, (270, M + 40) + s, (270, 230))), dot(270, 0))
    add("'", W, S([(h, CAP - 200), (h, CAP)]))
    add("/", 380, S([(0, 0), (380, CAP)], cap0=H, cap1=H))
    add("(", 260, S(path((260, CAP), (h, CAP - 160) + s, (h, 160) + s, (260, 0)), cap0=H, cap1=H))
    add(")", 260, S(path((0, CAP), (260 - h, CAP - 160) + s, (260 - h, 160) + s, (0, 0)), cap0=H, cap1=H))
    add("&", 680, box(110, M + 50, 410, T, s, ("r", 70), ("r", 70), ("c", 60)), S([(110, M + 50), (650, 0)], cap1=H),
        S(path((330, M + 50), (h, 220) + s, (h, Bt) + ("r", 70), (460, Bt) + s, (640, 250))))
    rs, cs = ("r", 60), ("c", 50)
    add("%", 640, box(h, M + 90, 230, T, rs, rs, rs, cs), box(640 - 230, Bt, 640 - h, M - 90, rs, cs, rs, rs), S([(80, 0), (560, CAP)], cap0=H, cap1=H))
    add("#", 640, S([(0, 460), (640, 460)]), S([(0, 240), (640, 240)]), S([(220, 0), (260, CAP)], cap0=H, cap1=H), S([(400, 0), (440, CAP)], cap0=H, cap1=H))
    G[" "] = (300, [])
    return G


def svg_text(G, text, size=48, fill="#fff", ls=.08, x0=0):
    """An SVG <path> for a string (all caps), and its width in px."""
    k = size / 1000
    x, d = 0.0, []
    for ch_ in text.upper():
        g = G.get(ch_) or G[" "]
        for poly in g[1]:
            d.append("M" + "L".join(f"{(px + x) * k:.1f} {(CAP - py) * k:.1f}" for px, py in poly) + "Z")
        x += g[0] + ls * 1000
    return "".join(d), (x - ls * 1000) * k
