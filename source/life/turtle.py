import math
import numpy as np
from lib import *

SCALE = .965
hw_f = pchip([(-.36,.085),(-.32,.19),(-.24,.275),(-.14,.33),(0,.352),(.13,.335),(.24,.285),(.34,.21),(.43,.12),(.50,.012)])
rim_f = pchip([(-.36,.035),(-.2,.0),(.1,-.012),(.35,0),(.5,.012)])
dome_f = pchip([(-.36,.045),(-.28,.115),(-.14,.175),(0,.195),(.14,.180),(.28,.135),(.40,.075),(.50,.012)])
Z0, Z1 = -.36, .50


def top_y(v, z):
    v = np.clip(v, -1, 1)
    d = (1 - np.abs(v) ** 2.3) ** .75
    return rim_f(z) + dome_f(z) * d * .93 + .012 * (1 - np.abs(v)) ** .5


def pos(v, z, lift=0.0):
    return np.array([v * float(hw_f(z)), float(top_y(v, z)) + lift, z])


def scutes():
    polys = []
    vz = [Z0, -.205, -.045, .115, .270, Z1]
    narrow = .17; wide = .33
    mids = [(vz[i] + vz[i + 1]) / 2 for i in range(5)]
    mids[0] = -.275; mids[4] = .365
    for i in range(5):
        a, b, mid = vz[i], vz[i + 1], mids[i]
        w0 = narrow if i > 0 else .26
        w1 = narrow if i < 4 else .30
        polys.append([(-w0, a), (w0, a), (wide, mid), (w1, b), (-w1, b), (-wide, mid)])
    M = .80
    cz = [Z0, -.20, -.03, .13, Z1]       # outer ends of the costal seams
    for sg in (1, -1):
        inner = [(.26, Z0), (wide, mids[0]), (narrow, vz[1]), (wide, mids[1]), (narrow, vz[2]), (wide, mids[2]), (narrow, vz[3]), (wide, mids[3]), (narrow, vz[4]), (wide, mids[4]), (.30, Z1)]
        groups = [inner[0:4], inner[3:6], inner[5:8], inner[7:11]]
        for i, g in enumerate(groups):
            p = list(g) + [(M, cz[i + 1]), (M, cz[i])]
            polys.append([(sg * x, z) for x, z in p])
        n = 11
        zs = np.linspace(Z0, Z1, n + 1)
        for i in range(n):
            polys.append([(sg * M, zs[i]), (sg * 1.0, zs[i]), (sg * 1.0, zs[i + 1]), (sg * M, zs[i + 1])])
        polys.append([(sg * .30, Z1), (sg * M, Z1), (sg * M, Z1)])
    # pieces at the two ends between the inner scutes
    return [p for p in polys if len(set(p)) >= 3]


def subdivide(polys):
    corners = sorted({(round(x, 5), round(z, 5)) for p in polys for x, z in p})
    out = []
    for p in polys:
        ring = []
        for k in range(len(p)):
            a = np.array(p[k], float); b = np.array(p[(k + 1) % len(p)], float)
            d = b - a; L2 = d @ d
            if L2 < 1e-9: continue
            on = [0.0, 1.0]
            for c in corners:
                c = np.array(c); f = (c - a) @ d / L2
                if 1e-3 < f < 1 - 1e-3 and np.linalg.norm(a + d * f - c) < 1e-4:
                    on.append(float(f))
            on = sorted(on)
            for f0, f1 in zip(on[:-1], on[1:]):
                s0, s1 = a + d * f0, a + d * f1
                length = math.hypot((s1[0] - s0[0]) * .32, s1[1] - s0[1])
                n = max(1, int(math.ceil(length / .075 - .15)))
                for i in range(n):
                    ring.append(s0 + (s1 - s0) * i / n)
        out.append(ring)
    return out


def carapace(m):
    for k, ring in enumerate(subdivide(scutes())):
        ring = np.array(ring); n = len(ring)
        c = ring.mean(0)
        area = np.sum(ring[:, 0] * np.roll(ring[:, 1], -1) - np.roll(ring[:, 0], -1) * ring[:, 1])
        if area < 0: ring = ring[::-1]
        big = np.ptp(ring[:, 0]) * np.ptp(ring[:, 1]) > .03
        levels = [(1.0, -.0035, .42), (.86, .0045, .95), (.48, .0065, 1.0)] if big else [(1.0, -.0030, .45), (.72, .0038, 1.0)]
        verts = []; cols = []
        for s, lift, ao_ in levels:
            for q in ring:
                p = c + (q - c) * s
                verts.append(pos(p[0], p[1], lift)); cols.append([ao_, 0, 1, 0])
        verts.append(pos(c[0], c[1], levels[-1][1] + .002)); cols.append([1, 0, 1, 0])
        tr = []
        for l in range(len(levels) - 1):
            for i in range(n):
                a, b = l * n + i, l * n + (i + 1) % n
                tr += [(a, b, a + n), (b, b + n, a + n)]
        top = len(levels) * n
        for i in range(n):
            a, b = (len(levels) - 1) * n + i, (len(levels) - 1) * n + (i + 1) % n
            tr.append((a, b, top))
        verts = np.array(verts); tr = np.array(tr)
        fn = np.cross(verts[tr][:, 1] - verts[tr][:, 0], verts[tr][:, 2] - verts[tr][:, 0])
        if fn[:, 1].sum() < 0: tr = tr[:, [0, 2, 1]]
        m.add(verts, tr, np.array(cols))


def plastron(m):
    zs = np.linspace(Z0, Z1, 15); vs = np.array([-1, -.93, -.78, -.52, -.18, .18, .52, .78, .93, 1])
    verts = []; cols = []
    for z in zs:
        for v in vs:
            d = (1 - abs(v) ** 2.4) ** .5
            y = float(rim_f(z)) - .085 * d * float(sm(Z0 - .05, -.2, z)) * float(1 - sm(.2, Z1 + .02, z))
            # rim vertices are tucked slightly under the marginals so there is no gap
            verts.append([v * float(hw_f(z)) * .995, y - .002, z]); cols.append([.85, 0, .85, 0])
    tr = []
    n = len(vs)
    for i in range(len(zs) - 1):
        for j in range(n - 1):
            a = i * n + j
            tr += [(a, a + 1, a + n), (a + 1, a + n + 1, a + n)]
    verts = np.array(verts); tr = np.array(tr)
    fn = np.cross(verts[tr][:, 1] - verts[tr][:, 0], verts[tr][:, 2] - verts[tr][:, 0])
    if fn[:, 1].sum() > 0: tr = tr[:, [0, 2, 1]]
    m.add(verts, tr, np.array(cols))


def head(m):
    zs = [-.605, -.597, -.580, -.556, -.526, -.492, -.458, -.425, -.392, -.355, -.31, -.25]
    top = [.010, .032, .052, .070, .083, .089, .082, .069, .062, .062, .066, .05]
    bot = [-.010, -.026, -.036, -.046, -.052, -.055, -.053, -.050, -.052, -.058, -.065, -.05]
    wd = [.006, .026, .043, .058, .070, .076, .068, .060, .060, .068, .085, .08]
    sides = 16
    ang = np.arange(sides) / sides * 2 * math.pi   # 0 = +x
    rings = []; pr = []
    for z, t, b, w in zip(zs, top, bot, wd):
        cy = .018
        ring = []
        for a in ang:
            c, s = math.cos(a), math.sin(a)
            x = w * np.sign(c) * abs(c) ** .9
            y = cy + (t if s >= 0 else -b) * np.sign(s) * abs(s) ** .9
            ring.append([x, y, z])
        ring = np.array(ring)
        # the beak line: a crease just below the middle
        if z < -.49:
            for i in (0, 8):
                ring[i, 1] = cy - .012 + .01 * sm(-.56, -.49, z); ring[i, 0] *= .9
        rings.append(ring)
    v, t = loft(rings)
    col = np.tile([1.0, 0, 0, 0], (len(v), 1))
    for k, z in enumerate(zs):
        if z < -.49:
            col[k * sides + 0, 0] = col[k * sides + 8, 0] = .4
        col[k * sides:(k + 1) * sides, 1] = .25 * float(1 - sm(-.55, -.34, z))
    m.add(v, t, col, orient="vol")
    for sg in (1, -1):
        c = np.array([sg * .0615, .046, -.524])
        v, t = dome(c, [sg * 1.0, .28, -.30], .024, .017, sides=10, sink=.5)
        col = np.tile([.3, .2, 0, 0], (len(v), 1)); col[:10, 0] = .9; col[-1, 0] = .04; col[10:20, 0] = .12
        m.add(v, t, col)
        # nostrils
        v, t = dome(np.array([sg * .012, .040, -.583]), [sg * .3, .5, -1], .006, .002, sides=5)
        m.add(v, t, [.15, .25, 0, 0])


def limbs(m):
    US = np.array([0, .05, .18, .42, .70, 1.0])
    def col(lo, hi):
        def f(t, pts, info):
            c = np.zeros((len(pts), 4))
            c[:, 0] = .75 + .25 * sm(0, .2, t); c[:, 1] = sm(lo, hi, t)
            return c
        return f
    for sg in (1, -1):
        paddle(m, [[.17,-.012,-.245],[.30,-.018,-.265],[.45,-.035,-.215],[.57,-.052,-.105],[.645,-.062,.015],[.69,-.068,.105]],
               [0,.2,.45,.68,.85,1], [.095,.145,.170,.130,.080,.010], .032,
               [0,.08,.17,.28,.39,.50,.61,.71,.80,.88,.94,1.0], US, col(.05, .7), mirror=sg)
        paddle(m, [[.12,-.030,.33],[.23,-.038,.42],[.31,-.045,.53],[.335,-.048,.625]],
               [0,.35,.7,1], [.085,.125,.135,.02], .022,
               [0,.15,.32,.5,.66,.80,.92,1.0], US, col(.05, .75), mirror=sg, aft_dir=(-.55, 0, .25) if False else (-.8, 0, .6))
    tt = np.linspace(0, 1, 6)
    path = spline([0, 1], [[0,-.025,.42],[0,-.035,.565]])(tt)
    r = np.linspace(.035, .003, 6)
    v, t = tube(path, r * .8, r, 8, up=(0, 1, 0))
    m.add(v, t, ringcol(6, 8, np.stack([np.full(6, .8), .3 * tt, 0 * tt, 0 * tt], 1)), orient="vol")


def build():
    m = Mesh()
    carapace(m); plastron(m); head(m); limbs(m)
    d = finish(m, "turtle", ao_dist=.09)
    d["v"] = d["v"] * SCALE
    return d


if __name__ == "__main__":
    d = build()
    write_glb(OUT + "/turtle.glb", [d])
    preview([d], PREVIEW + "/turtle.png", views=[(90, 4), (0, -89.9), (0, 89.9), (35, 30), (145, -35), (25, 4)], fog=0.0)
