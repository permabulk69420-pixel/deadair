"""four school fish, 1 unit long, nose +Z (the tail at -0.5), eye near z .36. Fins are single sheets (two-sided)."""
import math
import numpy as np
from lib import *

TAU = 2 * math.pi


def body(m, z, top, bot, wid, sides=8, squash=1.0):
    """z list nose(+) to tail(-)"""
    rings = []
    ang = np.arange(sides) / sides * TAU
    for zz, t, b, w in zip(z, top, bot, wid):
        ring = []
        for a in ang:
            c, s = math.cos(a), math.sin(a)
            x = w * np.sign(s) * abs(s) ** squash
            y = (t + b) / 2 + (t - b) / 2 * c
            ring.append([x, y, zz])
        rings.append(np.array(ring))
    v, tr = loft(rings, cap0=True, cap1=True)
    col = np.tile([1.0, 0, 0, 0], (len(v), 1))
    col[:, 1] = sm(-.12, -.42, v[:, 2]) * .55
    m.add(v, tr, col, orient="vol")


def fin(m, pts, g, ao_=1.0, mirror=False):
    """flat polygon fan from pts[0]; pts in (x,y,z)"""
    for sg in ((1, -1) if mirror else (1,)):
        p = np.array(pts, float); p[:, 0] *= sg
        tr = [(0, i, i + 1) for i in range(1, len(p) - 1)]
        col = np.zeros((len(p), 4)); col[:, 0] = ao_; col[:, 1] = g
        m.add(p, np.array(tr), col)


def vfin(m, zy, g):
    fin(m, [(0, y, z) for z, y in zy], g)


def strip(m, base, tip, g0, g1):
    """fin along the midline: base and tip polylines of (z,y) with equal length"""
    n = len(base)
    p = np.array([(0, y, z) for z, y in base] + [(0, y, z) for z, y in tip], float)
    tr = []
    for i in range(n - 1):
        tr += [(i, i + 1, n + i), (i + 1, n + i + 1, n + i)]
    col = np.zeros((2 * n, 4)); col[:, 0] = 1; col[:n, 1] = g0; col[n:, 1] = g1
    m.add(p, np.array(tr), col)


def fish_a():
    m = Mesh()
    body(m, [.5, .465, .41, .33, .22, .09, -.05, -.18, -.29, -.37, -.40],
         [.000, .030, .058, .078, .093, .097, .086, .064, .040, .024, .022],
         [-.022, -.042, -.060, -.077, -.090, -.093, -.080, -.057, -.034, -.022, -.021],
         [.006, .022, .037, .048, .054, .055, .048, .035, .020, .010, .006])
    for s in (1, -1):
        strip(m, [(-.38, .019 * s), (-.40, .004 * s), (-.40, -.002 * s)], [(-.53 + .03 * (s < 0), .125 * s), (-.46, .045 * s), (-.43, 0)], .65, 1.0)
    vfin(m, [(.08, .092), (-.02, .165), (-.055, .12), (-.09, .080)], [.1, .8, .7, .1])
    vfin(m, [(-.21, -.050), (-.25, -.085), (-.31, -.034)], [.2, .8, .2])
    fin(m, [(.045, -.020, .24), (.090, -.050, .15), (.055, -.040, .13), (.043, -.033, .21)], [.1, 1, .9, .2], mirror=True)
    fin(m, [(.022, -.085, .03), (.048, -.125, -.04), (.018, -.085, -.04)], [.1, .9, .2], mirror=True)
    return finish(m, "fish_a", double=True)


def fish_b():
    m = Mesh()
    body(m, [.5, .455, .40, .33, .23, .10, -.05, -.18, -.27, -.32, -.36],
         [-.012, .008, .050, .140, .235, .290, .262, .170, .075, .048, .050],
         [-.040, -.050, -.078, -.135, -.215, -.270, -.250, -.165, -.072, -.046, -.048],
         [.006, .016, .027, .043, .056, .058, .047, .032, .018, .012, .008])
    strip(m, [(.23, .212), (.10, .266), (-.05, .240), (-.18, .150), (-.27, .060)],
          [(.19, .335), (.02, .440), (-.20, .500), (-.36, .270), (-.33, .090)], .1, .85)
    strip(m, [(.08, -.244), (-.05, -.228), (-.18, -.144), (-.27, -.058)],
          [(-.02, -.390), (-.21, -.440), (-.34, -.250), (-.33, -.090)], .1, .85)
    for s in (1, -1):
        strip(m, [(-.355, .048 * s), (-.36, 0)], [(-.50, .150 * s), (-.475, 0)], .6, 1.0)
    fin(m, [(.055, -.02, .20), (.105, .015, .09), (.110, -.055, .08), (.062, -.075, .17)], [.1, 1, 1, .2], mirror=True)
    fin(m, [(.018, -.250, .14), (.040, -.385, .03), (.012, -.262, .07)], [.1, 1, .3], mirror=True)
    return finish(m, "fish_b", double=True)


def fish_c():
    m = Mesh()
    body(m, [.5, .482, .445, .395, .30, .17, .02, -.13, -.25, -.34, -.39],
         [.018, .062, .112, .150, .175, .178, .160, .122, .082, .064, .066],
         [-.040, -.080, -.102, -.122, -.148, -.160, -.145, -.108, -.072, -.060, -.062],
         [.022, .045, .060, .073, .087, .090, .078, .056, .034, .022, .014], squash=.85)
    strip(m, [(.27, .170), (.13, .176), (-.02, .154), (-.14, .118), (-.26, .078)],
          [(.23, .228), (.07, .236), (-.09, .218), (-.22, .185), (-.31, .105)], .1, .75)
    strip(m, [(-.04, -.138), (-.14, -.104), (-.26, -.070)], [(-.10, -.205), (-.23, -.170), (-.31, -.095)], .1, .75)
    strip(m, [(-.385, .064), (-.39, .022), (-.39, -.022), (-.385, -.060)],
          [(-.53, .128), (-.485, .045), (-.485, -.045), (-.53, -.122)], .6, 1.0)
    fin(m, [(.083, -.02, .22), (.150, .02, .11), (.165, -.055, .07), (.145, -.105, .11), (.085, -.080, .19)], [.1, .9, 1, .9, .2], mirror=True)
    fin(m, [(.035, -.148, .17), (.065, -.215, .05), (.028, -.155, .08)], [.1, .9, .3], mirror=True)
    return finish(m, "fish_c", double=True)


def fish_d():
    m = Mesh()
    z = [.5, .485, .45, .39, .29, .16, .00, -.17, -.32, -.40]
    top = [.010, .050, .083, .106, .116, .105, .077, .048, .025, .030]
    bot = [-.034, -.060, -.084, -.102, -.108, -.096, -.070, -.040, -.022, -.026]
    wid = [.014, .034, .050, .062, .064, .052, .035, .022, .011, .006]
    body(m, z, top, bot, wid)
    for s in (1, -1):
        strip(m, [(-.39, .026 * s), (-.41, 0)], [(-.52, .130 * s), (-.45, 0)], .65, 1.0)
    vfin(m, [(.09, .094), (.00, .190), (-.085, .070)], [.1, .9, .1])
    vfin(m, [(-.20, .042), (-.245, .068), (-.25, .034)], [.2, .5, .2])
    vfin(m, [(-.08, -.055), (-.17, -.120), (-.24, -.028)], [.1, .8, .1])
    fin(m, [(.058, -.035, .20), (.115, -.090, .07), (.072, -.070, .12)], [.1, 1, .5], mirror=True)
    za = z[::-1]
    for sg in (1, -1):
        # big eye
        w = float(np.interp(.385, za, wid[::-1]))
        c = np.array([sg * w * .90, .028, .385])
        v, t = dome(c, [sg, .08, .18], .042, .020, sides=6, sink=.35)
        col = np.tile([.25, 0, 0, 0], (len(v), 1)); col[:6, 0] = .9; col[-1, 0] = .1
        m.add(v, t, col)
        # photophores: a row along the belly and a few up the flank
        spots = [(zz, .80) for zz in (.34, .26, .18, .10, .02, -.07, -.15, -.23, -.30)] + [(.20, .35), (-.27, .15)]
        for zz, low in spots:
            t_, b_, w_ = (float(np.interp(zz, za, a[::-1])) for a in (top, bot, wid))
            a = math.acos(-low)
            p = np.array([sg * w_ * math.sin(a) * 1.0, (t_ + b_) / 2 + (t_ - b_) / 2 * math.cos(a), zz])
            n = np.array([sg * math.sin(a) / max(w_, .01), math.cos(a) / max((t_ - b_) / 2, .01), 0]); n /= np.linalg.norm(n)
            u = np.array([0, 0, 1.0]); side = np.cross(n, u)
            r = .0125
            q = np.array([p + n * .004 + u * r, p + n * .004 + side * r, p + n * .004 - u * r, p + n * .004 - side * r])
            tr = np.array([(0, 1, 2), (0, 2, 3)])
            if np.cross(q[1] - q[0], q[2] - q[0]) @ n < 0: tr = tr[:, [0, 2, 1]]
            m.add(q, tr, [1, 0, 0, 1])
    return finish(m, "fish_d", double=True)


if __name__ == "__main__":
    ims = []
    for f in (fish_a, fish_b, fish_c, fish_d):
        d = f()
        assert len(d["t"]) <= 260, len(d["t"])
        write_glb(f"{OUT}/{d['name']}.glb", [d])
        kw = dict(size=(520, 360), fog=0, dark=(.12, .20, .30), pale=(.7, .75, .8), target=(0, 0, 0), dist=1.6)
        ims += [render([d], 90, 0, **kw), render([d], 140, 15, **kw), render([d], 180, 5, **kw), render([d], 60, -30, **kw)]
    sheet(ims, PREVIEW + "/fish.png", cols=4)
