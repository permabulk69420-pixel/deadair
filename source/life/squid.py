"""deep-water squid, 1.2 m. The pointed mantle leads (-Z); arms and tentacles trail to +Z."""
import math
import numpy as np
from lib import *

TAU = 2 * math.pi


def tubecol(m, path, ra, rb, sides, g, a=None, ao_=1.0, up=None):
    v, t = tube(path, ra, rb, sides, up=up)
    n = len(path)
    a = np.zeros(n) if a is None else a
    pr = np.stack([np.full(n, ao_), np.broadcast_to(g, n), np.zeros(n), a], 1)
    m.add(v, t, ringcol(n, sides, pr), orient="vol")


def photophore(m, p, n, r):
    v, t = dome(np.asarray(p, float), n, r, r * .7, sides=5, sink=.4)
    m.add(v, t, [1, 0, 0, 1])


def build():
    m = Mesh()
    zs = [-.62, -.60, -.56, -.50, -.43, -.36, -.29, -.22, -.17, -.135]
    r = [.004, .020, .042, .064, .082, .092, .095, .090, .083, .080]
    sides = 16
    path = np.array([[0, 0, z] for z in zs])
    v, t = tube(path, np.array(r) * .95, np.array(r), sides, up=(0, 1, 0), cap1=False)
    m.add(v, t, ringcol(len(zs), sides, np.tile([1.0, 0, 0, 0], (len(zs), 1)), caps=1), orient="vol")
    # the open lip of the mantle, tucking inward
    path = np.array([[0, 0, -.135], [0, 0, -.125], [0, 0, -.15]])
    v, t = tube(path, np.array([.080, .072, .060]) * .95, [.080, .072, .060], sides, up=(0, 1, 0), cap0=False, cap1=False)
    m.add(v, t, ringcol(3, sides, np.array([[1, 0, 0, 0], [.6, 0, 0, 0], [.15, 0, 0, 0]]), caps=0))
    # head
    zh = [-.17, -.13, -.09, -.05, -.01, .025, .055]
    ra = [.040, .050, .060, .062, .054, .044, .030]
    rb = [.045, .056, .070, .074, .062, .048, .032]
    tubecol(m, np.array([[0, 0, z] for z in zh]), ra, rb, 16, 0.0, up=(0, 1, 0))
    # funnel underneath
    tubecol(m, np.array([[0, -.072, -.155], [0, -.070, -.10], [0, -.058, -.065]]), [.026, .021, .012], [.033, .026, .016], 10, 0.0, up=(0, 1, 0), ao_=.7)
    for sg in (1, -1):
        # eyes
        c = np.array([sg * .066, .004, -.055])
        x = np.array([sg, .05, .08]); x /= np.linalg.norm(x)
        a = np.cross(x, [0, 1, 0]); a /= np.linalg.norm(a); b = np.cross(a, x)
        ang = np.arange(12) / 12 * TAU
        ring = lambda rr, h: c + np.outer(np.cos(ang) * rr, a) + np.outer(np.sin(ang) * rr, b) + x * h
        v, t = loft([ring(.052, -.015), ring(.043, .012), ring(.031, .014), ring(.027, .017), ring(.012, .026)], cap0=False)
        col = np.zeros((len(v), 4)); col[:, 0] = np.concatenate([np.repeat([1, 1, .5, .15, .05], 12), [.05]])
        m.add(v, t, col, orient="vol")
        for k in range(5):
            q = -1.9 + k * .95
            photophore(m, c + (math.cos(q) * a + math.sin(q) * b) * .040 + x * .0125, x, .0055)
        # tail fins: a broad diamond from the mantle tip
        span = [0, .12, .25, .40, .55, .70, .84, .94, 1.0]
        verts = []; col = []
        for k, s in enumerate(span):
            z = -.61 + .33 * s
            rm = float(np.interp(z, zs, r))
            w = .165 * math.sin(math.pi * s ** 1.15) ** .9 if 0 < s < 1 else 0
            for j, f in enumerate((0, .35, .68, 1.0)):
                x_ = sg * (rm * .75 + w * f + .001)
                y = .030 + .012 * f - .018 * f * f + .004 * math.sin(s * 9) * f
                zz = z + .030 * f * f
                th = .007 * (1 - f) + .0006
                verts += [[x_, y + th, zz], [x_, y - th, zz]]
                col += [[1, float(sm(0, .9, f)), 0, 0]] * 2
        tr = []
        for k in range(len(span) - 1):
            for j in range(3):
                for side in (0, 1):
                    q0 = k * 8 + j * 2 + side; q1 = q0 + 8; q2 = q1 + 2; q3 = q0 + 2
                    tri = [(q0, q1, q2), (q0, q2, q3)]
                    tr += tri if (side == 0) == (sg > 0) else [t_[::-1] for t_ in tri]
        verts = np.array(verts); tr = np.array(tr)
        p = verts[tr]; fn = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
        top = (tr[:, 0] % 2 == 0)
        if fn[top, 1].sum() < 0: tr = tr[:, [0, 2, 1]]
        m.add(verts, tr, np.array(col, float))
    # eight arms
    for q in range(8):
        a = TAU * (q + .5) / 8
        d = np.array([math.cos(a), math.sin(a), 0])
        ln = .30 + .07 * abs(math.sin(a)) + (.03 if math.sin(a) < 0 else 0)
        n = 9
        t = np.linspace(0, 1, n)
        rad = .026 + .060 * np.sin(t * 2.3) * t ** .5 - .014 * t + .022 * t ** 3
        path = np.stack([rad * d[0] + .012 * np.sin(t * 6 + q) * t, rad * d[1] + .012 * np.cos(t * 5 + q * 2) * t, .040 + ln * t], 1)
        rr = .019 * (1 - t) ** .9 + .0016
        glow = np.zeros(n); glow[-2:] = [.4, 1.0]
        tubecol(m, path, rr, rr * .8, 5, sm(0, .8, t), glow, up=tuple(d))
    # two long tentacles with clubs
    for sg in (1, -1):
        n = 18
        t = np.linspace(0, 1, n)
        path = np.stack([sg * (.015 + .085 * np.sin(t * 2.6) * t + .02 * t), -.012 - .05 * np.sin(t * 3.4) * t + .012 * np.sin(t * 9) * t, .040 + .54 * t], 1)
        club = np.where(t > .76, np.sin(np.clip((t - .76) / .24, 0, 1) * math.pi) ** .7, 0)
        rr = .0065 * (1 - .4 * t) + .001
        glow = np.zeros(n); glow[-1] = 1
        tubecol(m, path, rr + club * .004, rr + club * .022, 5, sm(0, .6, t), glow, up=(0, 1, 0))
    # photophores on the underside of the mantle
    for k, z in enumerate((-.50, -.42, -.34, -.26, -.19)):
        rm = float(np.interp(z, zs, r))
        for off in ((-.55, .55) if k % 2 == 0 else (-.95, 0, .95) if k == 1 else (0,)):
            n = np.array([math.sin(off), -math.cos(off), 0])
            photophore(m, n * rm * .95 + [0, 0, z], n, .0065)
    return finish(m, "squid", ao_dist=.05)


if __name__ == "__main__":
    d = build()
    write_glb(OUT + "/squid.glb", [d])
    preview([d], PREVIEW + "/squid.png", views=[(90, 3), (0, -89.9), (0, 89.9), (40, 22), (135, -30), (25, -8)],
            fog=0, dark=(.30, .06, .07), pale=(.7, .4, .4))
