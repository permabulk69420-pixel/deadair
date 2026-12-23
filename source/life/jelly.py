"""jelly_a: sea-nettle / moon type. jelly_b: deep-sea crown jelly. Single sheets, two-sided material."""
import math
import numpy as np
from lib import *

TAU = 2 * math.pi


def revolve(m, prof, segs, colfn, rfn=None):
    """prof: list of (r,y); first ring may have r=0"""
    verts = []; cols = []
    for k, (r, y) in enumerate(prof):
        for i in range(segs):
            a = TAU * i / segs
            rr, yy = (r, y) if rfn is None else rfn(k, i, a, r, y)
            verts.append([rr * math.cos(a), yy, rr * math.sin(a)]); cols.append(colfn(k, i, a))
    tr = []
    for k in range(len(prof) - 1):
        for i in range(segs):
            a, b = k * segs + i, k * segs + (i + 1) % segs
            tr += [(a, b, a + segs), (b, b + segs, a + segs)]
    verts = np.array(verts); tr = np.array(tr)
    # outward = away from the axis / upwards
    p = verts[tr]; fn = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    out = p.mean(1) - [0, -.05, 0]
    if np.sum(fn * out) < 0: tr = tr[:, [0, 2, 1]]
    m.add(verts, tr, np.array(cols))


def strand(m, path, radius, cols, sides=3):
    v, t = tube(path, radius, radius, sides, cap0=False, cap1=True)
    m.add(v, t, ringcol(len(path), sides, cols, caps=1), orient="vol")


def ribbon(m, path, widths, side_dirs, cols, ruffle, phase):
    n = len(path); verts = []; col = []
    T, _, _ = frames(path)
    for k in range(n):
        s = side_dirs[k] - T[k] * (side_dirs[k] @ T[k]); s /= np.linalg.norm(s)
        nn = np.cross(T[k], s)
        for j, u in enumerate((-1, -.45, 0, .45, 1)):
            r = ruffle[k] * abs(u) ** 1.5 * math.sin(k * 1.9 + phase + (0 if u < 0 else 2.2))
            fold = -.35 * widths[k] * (1 - abs(u))
            verts.append(path[k] + s * widths[k] * u + nn * (r + fold))
            c = np.array(cols[k]); c[0] *= .75 + .25 * abs(u); col.append(c)
    tr = []
    for k in range(n - 1):
        for j in range(4):
            a = k * 5 + j
            tr += [(a, a + 1, a + 5), (a + 1, a + 6, a + 5)]
    m.add(np.array(verts), np.array(tr), np.array(col))


def jelly_a():
    m = Mesh()
    segs = 32
    prof = [(0, .150), (.052, .146), (.104, .132), (.150, .109), (.190, .078), (.221, .042), (.240, .004), (.250, -.028), (.243, -.052)]
    def rfn(k, i, a, r, y):
        lap = .5 + .5 * math.cos(a * 16)
        if k >= 7:
            r *= 1 - .055 * (1 - lap) * (k - 6); y -= .022 * lap * (k - 6) - .006
        return r, y
    def col(k, i, a):
        t = k / (len(prof) - 1)
        canal = .55 * (i % 4 == 0) * float(sm(.15, .5, t))
        rim = .9 if (k == len(prof) - 1 and i % 2 == 0) else 0
        return [1, .28 * t ** 2, .25 * t, max(canal, rim)]
    revolve(m, prof, segs, col, rfn)
    # four horseshoe gonads seen through the bell
    for q in range(4):
        a0 = TAU * q / 4 + TAU / 16
        cx, cz = .078 * math.cos(a0), .078 * math.sin(a0)
        th = np.linspace(-2.3, 2.3, 10) + a0
        path = np.stack([cx + .042 * np.cos(th), np.full(10, .092) - .008 * np.cos(th - a0), cz + .042 * np.sin(th)], 1)
        r = .011 * np.sin(np.linspace(.25, math.pi - .25, 10))
        strand(m, path, r, np.tile([1, .05, .1, 1.0], (10, 1)), sides=4)
    # four frilled oral arms
    for q in range(4):
        a = TAU * q / 4
        n = 21
        t = np.linspace(0, 1, n)
        rad = .022 + .05 * t + .022 * np.sin(t * 7 + q * 1.7) * t
        ang = a + .9 * t + .25 * np.sin(t * 5 + q)
        path = np.stack([rad * np.cos(ang), .075 - t * (.95 + .07 * (q % 2)), rad * np.sin(ang)], 1)
        w = .040 * (1 - t) ** .55 * (.35 + .65 * sm(0, .15, t)) + .004
        sides = np.stack([np.cos(ang + 1.57 + 2.6 * t), np.zeros(n), np.sin(ang + 1.57 + 2.6 * t)], 1)
        cols = np.stack([np.ones(n), sm(0, .7, t) * .75 + .25, .25 + .75 * t, .12 * (1 - t)], 1)
        ribbon(m, path, w, sides, cols, .024 * np.sin(t * math.pi) ** .5, q * 2.1)
    # fine marginal tentacles
    for q in range(16):
        a = TAU * (q + .5) / 16
        n = 11
        t = np.linspace(0, 1, n)
        ln = 1.10 + .35 * ((q * 7) % 5) / 4
        rad = .236 - .06 * sm(0, .3, t) + .05 * t * ((q % 3) - 1) + .014 * np.sin(t * 11 + q * 2.3) * t
        path = np.stack([rad * np.cos(a + .1 * np.sin(t * 6 + q)), -.048 - ln * t, rad * np.sin(a + .1 * np.sin(t * 6 + q))], 1)
        r = .0050 * (1 - t) + .0012
        cols = np.stack([np.ones(n), .28 + .72 * sm(0, .6, t), .25 + .75 * t, np.where(t > .92, .5, 0)], 1)
        strand(m, path, r, cols)
    return finish(m, "jelly_a", double=True)


def jelly_b():
    m = Mesh()
    segs = 44
    N = 22
    prof = [(0, .105), (.030, .102), (.060, .091), (.086, .070), (.102, .044), (.108, .025), (.122, .020), (.150, .022), (.172, .004), (.190, -.020), (.200, -.046)]
    def rfn(k, i, a, r, y):
        ridge = 1 if i % 2 == 0 else 0
        if k in (6, 7):
            y += .012 * ridge; r += .006 * ridge      # pedalia bumps
        if k >= 9:
            y += -.022 * ridge * (k - 8) + .004; r *= 1 - .05 * (1 - ridge) * (k - 8)
        return r, y
    def col(k, i, a):
        ao_ = .45 if k == 5 else (.75 if k in (4, 6) else 1.0)
        glow = 1.0 if (k == 6 and i % 2 == 0) else (.8 if (k == 10 and i % 2 == 0) else (.25 if k == 5 else 0))
        t = k / 10
        return [ao_, .25 * t ** 2, .28 * t, glow]
    revolve(m, prof, segs, col, rfn)
    # the gut, a dim red-lit pouch under the dome
    gp = [(0, .078), (.040, .066), (.062, .035), (.052, .006), (.024, -.018), (.014, -.060), (.022, -.100)]
    revolve(m, gp, 12, lambda k, i, a: [.6, .05 * k / 6, .1 + .05 * k, .35 if k in (1, 2) and i % 2 == 0 else 0])
    # crown of stiff tentacles, curving out and down
    for q in range(N - 1):
        a = TAU * (q + .5) / N
        n = 9
        t = np.linspace(0, 1, n)
        ln = .27 + .07 * ((q * 5) % 4) / 3
        up = (q % 2)
        rad = .165 + ln * (.62 * np.sin(t * 1.9))
        y = -.012 + (.085 if up else .03) * np.sin(t * 2.4) - ln * (.55 if up else 1.05) * t ** 1.8
        sw = a + .12 * np.sin(t * 4 + q)
        path = np.stack([rad * np.cos(sw), y, rad * np.sin(sw)], 1)
        r = .0055 * (1 - t) + .0011
        cols = np.stack([np.ones(n), .25 + .75 * sm(0, .6, t), .28 + .72 * t, np.where(t > .93, .6, 0)], 1)
        strand(m, path, r, cols)
    # one enormous trailing tentacle
    n = 40
    t = np.linspace(0, 1, n)
    a = TAU * (N - .5) / N
    rad = .165 + .12 * np.sin(t * 2.2) + .045 * np.sin(t * 13) * t
    path = np.stack([rad * np.cos(a + .5 * t), -.012 - 1.25 * t ** 1.15, rad * np.sin(a + .5 * t) + .1 * t * t], 1)
    r = .011 * (1 - t) + .0015
    cols = np.stack([np.ones(n), .25 + .75 * sm(0, .5, t), .28 + .72 * t, np.where((np.arange(n) % 6 == 5), .7, 0)], 1)
    strand(m, path, r, cols, sides=4)
    return finish(m, "jelly_b", double=True)


if __name__ == "__main__":
    a = jelly_a(); b = jelly_b()
    write_glb(OUT + "/jelly.glb", [a, b])
    views = [(0, 8), (30, -30), (40, 30)]
    kw = dict(size=(520, 640), fog=0, dark=(.30, .12, .28), pale=(.7, .5, .65))
    ims = [render([d], az, el, **kw) for d in (a, b) for az, el in views]
    ims += [render([a], 20, 5, target=(0, 0, 0), dist=1.0, **kw), render([b], 20, 12, target=(0, 0, 0), dist=.85, **kw), render([b], 20, -55, target=(0, 0, 0), dist=.95, **kw)]
    sheet(ims, PREVIEW + "/jelly.png", cols=3)
