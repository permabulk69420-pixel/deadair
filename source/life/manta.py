import math
import numpy as np
from lib import *

XS = [0, .09, .17, .24, .29, .34, .39, .45, .52, .60, .69, .79, .89, .99, 1.09, 1.21, 1.35, 1.50, 1.65, 1.78, 1.88, 1.96, 2.0]
le_f = pchip([(0,-.74),(.26,-.78),(.36,-.80),(.55,-.73),(.85,-.57),(1.2,-.36),(1.55,-.10),(1.82,.15),(1.95,.32),(2,.43)])
te_f = pchip([(0,.86),(.18,.80),(.4,.66),(.7,.47),(1.0,.35),(1.3,.31),(1.6,.34),(1.85,.40),(2,.47)])
th_f = pchip([(0,.40),(.18,.39),(.36,.29),(.55,.17),(.8,.10),(1.2,.06),(1.6,.035),(2,.008)])
US = np.array([0, .012, .04, .09, .14, .19, .24, .30, .37, .45, .54, .64, .74, .83, .91, 1.0])
ylift = lambda a: .20 * (a / 2) ** 2.2
TOPK, BOTK = .72, .36


def surf_y(x, z, side):
    a = abs(x); le = float(le_f(a)); te = float(te_f(a))
    u = min(max((z - le) / (te - le), 0), 1)
    return ylift(a) + side * float(th_f(a)) * (TOPK if side > 0 else BOTK) * float(airfoil(u))


def build():
    m = Mesh()
    rings = []; cols = []
    xs = [-x for x in XS[1:]][::-1] + XS
    for x in xs:
        a = abs(x); le = float(le_f(a)); te = float(te_f(a)); th = float(th_f(a))
        pts, info = wing_ring(np.array([x, ylift(a), le]), np.array([x, ylift(a), te]), np.array([0, 1.0, 0]), th * TOPK, th * BOTK, US)
        u = info[:, 0]; side = info[:, 1]
        col = np.zeros((len(pts), 4)); col[:, 0] = 1
        # the wide mouth: push the front lip back into the head
        mw = 1 - sm(.24, .33, a)
        inset = mw * np.where(u < .001, .10, 0)
        pts[:, 2] += inset
        pts[:, 1] += mw * np.where((u > .001) & (u < .05), side * .018, 0)
        col[:, 0] = 1 - .88 * mw * (u < .001) - .3 * mw * ((u > .001) & (u < .02))
        col[:, 1] = sm(.32, 1.7, a)
        nz = noise(pts, 3.0) * .6 + noise(pts, 9.0) * .4
        # white shoulder patches on the back, white belly with dark tips, edges and a few spots
        z = pts[:, 2]; x_ = np.abs(pts[:, 0])
        zz = z - (-.42 + .28 * x_)
        patch = (1 - sm(.10, .19, np.abs(zz) + (nz - .5) * .08)) * sm(.13, .24, x_) * (1 - sm(.80, 1.12, x_ + (nz - .5) * .3))
        belly = (1 - sm(1.35, 1.75, x_ + (nz - .5) * .5)) * (1 - sm(.80, .97, u + (nz - .5) * .18))
        spots = sm(.68, .78, noise(pts + 4, 8.0)) * sm(.45, .7, u) * (1 - sm(.6, .9, x_))
        col[:, 2] = np.where(side > 0, patch * .95 + .6 * (u < .001) * (1 - mw), np.clip(belly - spots, 0, 1))
        col[u < .001, 2] *= 1 - mw
        rings.append(pts); cols.append(col)
    v, t = loft(rings)
    m.add(v, t, np.vstack(cols + [cols[0].mean(0)[None], cols[-1].mean(0)[None]]), orient="vol")

    for sg in (1, -1):
        # cephalic fins: flat paddles carried forward and curled down
        path = spline([0, .3, .6, .85, 1], [[.31,.0,-.68],[.345,-.015,-.90],[.335,-.07,-1.08],[.295,-.135,-1.17],[.265,-.165,-1.19]])(np.linspace(0, 1, 9))
        path[:, 0] *= sg
        hh = np.array([.080,.085,.078,.068,.058,.050,.042,.030,.012])
        ww = np.array([.060,.048,.032,.026,.023,.021,.019,.014,.006])
        v, t = tube(path, hh, ww, 10, up=(0, 1, 0))
        tt = np.linspace(0, 1, 9)
        pr = np.stack([np.ones(9), .45 * sm(.2, 1, tt), .25 * (1 - tt), np.zeros(9)], 1)
        m.add(v, t, ringcol(9, 10, pr), orient="vol")
        # eyes on the sides of the head
        c = np.array([sg * .415, ylift(.41) + .012, -.690])
        v, t = dome(c, [sg * 1.0, .15, -.45], .052, .038, sides=10, sink=.6)
        col = np.tile([.25, 0, 0, 0], (len(v), 1)); col[-1, 0] = .05; col[:10, 0] = .9
        m.add(v, t, col)
        # five gill slits underneath
        for i in range(5):
            z0 = -.46 + i * .105
            xa, xb = .16 + .006 * i, .43 - .028 * i
            pts = []
            for k in range(6):
                f = k / 5
                x = sg * (xa + (xb - xa) * f); z = z0 + .055 * f * f
                w = .017 * math.sin(math.pi * (.1 + .8 * f))
                for dz, off in ((-w, .003), (0, .008), (w, .003)):
                    pts.append([x, surf_y(x, z + dz, -1) - off, z + dz])
            pts = np.array(pts); tr = []
            for k in range(5):
                for j in range(2):
                    q = k * 3 + j
                    tr += [(q, q + 3, q + 1), (q + 1, q + 3, q + 4)]
            tr = np.array(tr)
            fn = np.cross(pts[tr][:, 1] - pts[tr][:, 0], pts[tr][:, 2] - pts[tr][:, 0])
            if fn[:, 1].sum() > 0: tr = tr[:, [0, 2, 1]]
            col = np.tile([.12, 0, .1, 0], (len(pts), 1)); col[0::3] = [.8, 0, .9, 0]; col[2::3] = [.8, 0, .9, 0]
            m.add(pts, tr, col)
    # pelvic lobes
    for sg in (1, -1):
        path = spline([0, .5, 1], [[.07,-.02,.70],[.115,-.035,.90],[.125,-.045,1.00]])(np.linspace(0, 1, 5))
        path[:, 0] *= sg
        v, t = tube(path, [.012,.014,.012,.008,.002], [.07,.07,.058,.038,.006], 8, up=(0, 1, 0))
        pr = np.stack([np.ones(5), np.linspace(0, .3, 5), np.full(5, .3), np.zeros(5)], 1)
        m.add(v, t, ringcol(5, 8, pr), orient="vol")
    # tail and its little fin
    tt = np.linspace(0, 1, 16)
    path = spline([0, .15, .5, 1], [[0,.02,.74],[0,.015,1.05],[0,0,1.65],[0,-.01,2.55]])(tt)
    r = pchip([(0,.075),(.1,.043),(.25,.025),(.6,.014),(1,.003)])(tt)
    v, t = tube(path, r, r * 1.1, 7, up=(0, 1, 0))
    pr = np.stack([np.ones(16), sm(0, .8, tt), np.zeros(16), np.zeros(16)], 1)
    m.add(v, t, ringcol(16, 7, pr), orient="vol")
    rings = []
    for y, le, te, th in ((.03, .86, 1.10, .016), (.09, .94, 1.12, .010), (.13, 1.04, 1.12, .004), (.145, 1.10, 1.125, .001)):
        rings.append(wing_ring(np.array([0, y, le]), np.array([0, y - .005, te]), [1.0, 0, 0], th, us=np.array([0, .2, .55, 1.0]))[0])
    v, t = loft(rings)
    m.add(v, t, [1, .1, 0, 0], orient="vol")
    return finish(m, "manta", ao_dist=.22)


if __name__ == "__main__":
    d = build()
    write_glb(OUT + "/manta.glb", [d])
    preview([d], PREVIEW + "/manta.png", views=[(90, 6), (0, -89.9), (0, 89.9), (35, 30), (150, -35), (0, -4)])
