"""moray: head and neck, 1 m, nose -Z, mouth slightly open"""
import math
import numpy as np
from lib import *

TAU = 2 * math.pi
ctr_y = pchip([(0,.052),(.15,.045),(.4,.028),(.6,.0),(1,-.055)])
top = pchip([(0,.010),(.02,.030),(.08,.044),(.15,.060),(.24,.090),(.34,.128),(.44,.134),(.55,.112),(.7,.100),(1,.094)])
bot = pchip([(0,.004),(.02,.010),(.1,.013),(.22,.016),(.28,.022),(.34,.060),(.44,.098),(.58,.096),(.75,.092),(1,.090)])
wid = pchip([(0,.008),(.02,.024),(.08,.033),(.16,.047),(.25,.068),(.36,.078),(.48,.072),(.62,.065),(.8,.064),(1,.062)])
Z = lambda s: -.5 + s
HINGE_S = .31
OPEN = math.radians(17)


def body_pt(s, a):
    """a: 0 = top, pi = bottom"""
    c, sn = math.cos(a), math.sin(a)
    w = float(wid(s)); n = 2.3 if c > 0 else (3.5 if s < .28 else 2.2)
    x = w * np.sign(sn) * abs(sn) ** (2 / 2.2)
    h = float(top(s)) if c >= 0 else float(bot(s))
    y = float(ctr_y(s)) + h * np.sign(c) * abs(c) ** (2 / n)
    return np.array([x, y, Z(s)])


def build():
    m = Mesh()
    stations = [.0, .008, .022, .045, .075, .11, .15, .19, .23, .27, .31, .33, .36, .40, .45, .50, .56, .65, .74, .86, 1.0]
    sides = 20
    rings = []; cols = []
    for s in stations:
        ring = []; col = []
        for i in range(sides):
            a = TAU * i / sides
            p = body_pt(s, a)
            roof = math.cos(a) < -.2 and s < .3
            c = [1, 0, .15, 0]
            if roof:
                c = [float(.55 - .45 * sm(.08, .3, s)), 0, .7, 0]
                p[1] += .010 * (1 - abs(math.sin(a))) * float(sm(0, .1, s))
            else:
                c[2] = float(.8 * sm(.55, .95, -math.cos(a)))
            # jowl crease and throat folds
            if .34 < s < .7 and math.cos(a) < -.3 and i % 2:
                p[1] += .006; c[0] *= .65
            ring.append(p); col.append(c)
        rings.append(np.array(ring)); cols.append(np.array(col, float))
    v, t = loft(rings, cap0=True, cap1=True)
    m.add(v, t, np.vstack(cols + [cols[0].mean(0)[None], cols[-1].mean(0)[None]]), orient="vol")

    # lower jaw, hinged under the eye and dropped
    hz = Z(HINGE_S); hy = float(ctr_y(HINGE_S)) - .006
    def swing(p):
        dz, dy = p[2] - hz, p[1] - hy
        ca, sa = math.cos(OPEN), math.sin(OPEN)
        # rotate so that points ahead of the hinge (dz<0) go down
        return np.array([p[0], hy + dy * ca + dz * sa, hz + dz * ca - dy * sa])
    js = [.028, .036, .052, .08, .12, .17, .22, .27, .31, .35, .39]
    jw = [.006, .017, .026, .034, .043, .054, .064, .070, .070, .056, .030]
    jt = [.001, .002, .002, .002, .002, .003, .004, .006, .006, .0, -.01]
    jb = [.008, .018, .027, .032, .037, .043, .052, .062, .072, .072, .055]
    rings = []; cols = []
    for s, w, tp, b in zip(js, jw, jt, jb):
        ring = []; col = []
        cy = float(ctr_y(min(s, HINGE_S))) - .006
        for i in range(sides):
            a = TAU * i / sides
            c_, sn = math.cos(a), math.sin(a)
            x = w * np.sign(sn) * abs(sn) ** .9
            y = cy + (tp if c_ >= 0 else b) * np.sign(c_) * abs(c_) ** (.4 if c_ >= 0 else .9)
            p = np.array([x, y, Z(s)])
            inside = c_ > .3
            if inside and abs(sn) < .75:
                p[1] -= .012
            ring.append(swing(p))
            k = float(sm(.08, .3, s))
            col.append([(.6 - .45 * k) if inside else 1.0, float(1 - sm(.05, .33, s)) * .8, .7, 0])
        rings.append(np.array(ring)); cols.append(np.array(col, float))
    v, t = loft(rings)
    m.add(v, t, np.vstack(cols + [cols[0].mean(0)[None], cols[-1].mean(0)[None]]), orient="vol")

    def cone(base, tip, r, ao_):
        d = tip - base
        path = np.array([base - d * .2, base + d * .5, tip])
        v, t = tube(path, [r, r * .6, .0002], [r, r * .6, .0002], 4, cap0=False, cap1=False)
        m.add(v, t, [ao_, 0, 1, 0], orient="vol")
    for sg in (1, -1):
        # a few needle teeth
        for k, s in enumerate((.035, .065, .10, .14, .185)):
            x = sg * float(wid(s)) * .80
            base = np.array([x, float(ctr_y(s)) - float(bot(s)) * .55, Z(s)])
            cone(base, base + [-sg * .002, -.024 + .002 * k, .006], .0035, .85)
            x = sg * float(np.interp(s + .012, js, jw)) * .74
            b0 = np.array([x, float(ctr_y(s)) - .010, Z(s + .012)])
            cone(swing(b0), swing(b0 + [-sg * .002, .021 - .002 * k, .005]), .0032, .75)
        # eye: raised lid ring and dark ball
        s = .135; a = sg * math.radians(56)
        p = body_pt(s, a)
        n = np.array([sg * .85, .48, -.22]); n /= np.linalg.norm(n)
        ax = np.cross(n, [0, 1, 0]); ax /= np.linalg.norm(ax); bx = np.cross(ax, n)
        ang = np.arange(10) / 10 * TAU
        ring = lambda r, h: p + np.outer(np.cos(ang) * r, ax) + np.outer(np.sin(ang) * r, bx) + n * h
        v, t = loft([ring(.028, -.012), ring(.019, .005), ring(.0145, .005), ring(.013, .010), ring(.0055, .0155)], cap0=False, cap1=True)
        col = np.zeros((len(v), 4)); col[:, 0] = np.concatenate([np.repeat([1, 1, .25, .55, .02], 10), [.02]])
        col[:, 2] = np.concatenate([np.repeat([.15, .3, 0, .6, 0], 10), [0]])
        m.add(v, t, col, orient="vol")
        # tubular nostril at the snout tip
        b0 = body_pt(.028, sg * math.radians(38))
        path = np.array([b0 + [-sg * .002, -.004, .004], b0 + [sg * .006, .010, -.008], b0 + [sg * .009, .016, -.020]])
        v, t = tube(path, [.0065, .0048, .0042], [.0065, .0048, .0042], 6, cap0=False, cap1=False)
        v2 = np.vstack([v])
        m.add(v2, t, [1, .2, .1, 0])
        # small round gill opening
        s = .50
        p = body_pt(s, sg * math.radians(100))
        v, t = dome(p, [sg, -.15, 0], .017, .005, sides=7, sink=.4)
        col = np.tile([.8, 0, .2, 0], (len(v), 1)); col[-1] = [.05, 0, 0, 0]; col[7:14, 0] = .4
        m.add(v, t, col)
    # the long low dorsal fin, starting behind the head
    ss = [.33, .38, .44, .50, .57, .64, .72, .81, .90, 1.0]
    verts = []; col = []
    for k, s in enumerate(ss):
        base = float(ctr_y(s)) + float(top(s))
        h = .052 * float(sm(.33, .52, s)) + .002
        for j, (f, w) in enumerate(((-.25, .016), (.45, .0055), (1.0, .0004))):
            verts.append([w, base + h * f - .004, Z(s)]); verts.append([-w, base + h * f - .004, Z(s)])
            col += [[.8 + .2 * f if f > 0 else .8, max(f, 0) * float(sm(.33, .48, s)), .1, 0]] * 2
    tr = []
    for k in range(len(ss) - 1):
        b = k * 6
        for j in range(2):
            for side, flip in ((0, False), (1, True)):
                q = [b + j * 2 + side, b + 6 + j * 2 + side, b + 6 + (j + 1) * 2 + side, b + (j + 1) * 2 + side]
                tri = [(q[0], q[1], q[2]), (q[0], q[2], q[3])]
                tr += [t_[::-1] for t_ in tri] if flip else tri
    verts = np.array(verts); tr = np.array(tr)
    p = verts[tr]; fn = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    if np.sum(fn[:, 0] * np.sign(p[:, :, 0].sum(1))) < 0: tr = tr[:, [0, 2, 1]]
    m.add(verts, tr, np.array(col, float))
    return finish(m, "eel", ao_dist=.06)


if __name__ == "__main__":
    d = build()
    write_glb(OUT + "/eel.glb", [d])
    kw = dict(fog=0, dark=(.16, .17, .05), pale=(.55, .5, .25))
    preview([d], PREVIEW + "/eel.png", views=[(90, 3), (0, -89.9), (0, 4), (40, 20), (55, -20), (130, 25)], **kw)
