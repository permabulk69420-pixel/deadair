"""Humpback, 14 m. Nose -Z. s = 0 snout tip .. 1 fluke notch."""
import sys, math
import numpy as np
from lib import *

L = 14.0
Z = lambda s: -7.0 + L * np.asarray(s, float)
S = lambda z: (np.asarray(z, float) + 7.0) / L
TAU = 2 * math.pi

top_f = pchip([(0,-.16),(.006,-.02),(.02,.10),(.05,.24),(.10,.40),(.15,.56),(.20,.80),(.25,.93),(.31,1.08),(.40,1.22),(.48,1.22),
               (.56,1.09),(.64,.91),(.70,.74),(.76,.57),(.83,.43),(.89,.31),(.93,.19),(.962,.075),(1,.03)])
bot_f = pchip([(0,-.28),(.006,-.43),(.02,-.62),(.05,-.83),(.10,-1.09),(.17,-1.37),(.25,-1.60),(.32,-1.69),(.40,-1.60),(.48,-1.35),
               (.56,-1.08),(.64,-.83),(.72,-.62),(.80,-.46),(.87,-.33),(.93,-.18),(.962,-.07),(1,-.03)])
wid_f = pchip([(0,.06),(.006,.24),(.018,.43),(.04,.60),(.08,.78),(.13,.95),(.20,1.14),(.28,1.30),(.36,1.36),(.45,1.25),(.54,1.03),
               (.62,.78),(.70,.54),(.78,.34),(.86,.19),(.92,.12),(.962,.065),(1,.03)])
# height of the widest line: follows the mouth on the head
yc_f = pchip([(0,-.22),(.015,-.20),(.05,-.14),(.09,-.11),(.13,-.14),(.17,-.24),(.20,-.38),(.225,-.55),(.245,-.66),(.29,-.55),
              (.36,-.32),(.46,-.14),(.60,-.02),(.75,0),(1,0)])
nup_f = pchip([(0,2.1),(.1,1.85),(.25,2.0),(.45,2.15),(.62,2.0),(.76,1.6),(.9,1.55),(1,1.9)])
ndn_f = pchip([(0,2.2),(.1,2.35),(.35,2.25),(.6,2.05),(.78,1.65),(.9,1.55),(1,1.9)])

MOUTH_END = .238
KNUCKLES = [(.722,.075),(.752,.065),(.781,.055),(.808,.045),(.834,.038),(.859,.030),(.883,.022)]
DPHI = math.radians(6.6)
GROOVES = np.arange(-11, 12) * DPHI


def base_point(s, th):
    """surface without details. th: 0 top, +-pi bottom, +-pi/2 the widest line (mouth on the head)"""
    s = np.asarray(s, float) * np.ones_like(np.asarray(th, float))
    th = np.asarray(th, float)
    w = wid_f(s); yc = yc_f(s); t = top_f(s); b = bot_f(s)
    cs, sn = np.cos(th), np.sin(th)
    up = cs >= 0
    n = np.where(up, nup_f(s), ndn_f(s))
    x = w * np.sign(sn) * np.abs(sn) ** (2 / n)
    y = yc + np.where(up, (t - yc), -(b - yc)) * np.sign(cs) * np.abs(cs) ** (2 / n)
    return np.stack([x, y, Z(s)], -1)


def mouth_weight(s):
    return sm(.001, .02, s) * (1 - sm(MOUTH_END - .008, MOUTH_END + .012, s))


def pleat_env(s, phi):
    end = .53 - .09 * (np.abs(phi) / math.radians(75)) ** 2
    return sm(.012, .05, s) * (1 - sm(end - .09, end, s)) * (1 - sm(math.radians(73), math.radians(82), np.abs(phi)))


def whale_point(s, th, detail=True):
    """returns position, groove amount (0..1)"""
    s = np.asarray(s, float) * np.ones_like(np.asarray(th, float))
    th = np.asarray(th, float)
    p = base_point(s, th)
    # outward direction in the cross-section
    e = 1e-3
    tg = base_point(s, th + e) - base_point(s, th - e)
    out = np.stack([tg[..., 1], -tg[..., 0], np.zeros_like(s)], -1)
    out /= np.linalg.norm(out, axis=-1, keepdims=True) + 1e-12
    # flip so it points away from the axis
    axis = np.stack([np.zeros_like(s), (top_f(s) + bot_f(s)) / 2, p[..., 2]], -1)
    out *= np.sign(np.sum(out * (p - axis), -1, keepdims=True) + 1e-9)
    disp = np.zeros_like(s)
    phi = np.angle(np.exp(1j * (th - math.pi)))          # 0 = keel line
    groove = np.zeros_like(s)
    if detail:
        a = np.abs(th)
        # lips: upper jaw tucks inside the lower
        mw = mouth_weight(s)
        d = np.degrees(a) - 90
        lip = np.where(d <= 0, -0.085 * np.exp(-((d + 1) / 9.0) ** 2), 0.035 * np.exp(-((d - 9) / 9.0) ** 2))
        lip = np.where(np.abs(d) < .5, -0.11, lip)
        disp += lip * mw * sm(.0, .035, s)
        # pleats
        k = np.round(phi / DPHI)
        frac = phi / DPHI - k
        inz = np.abs(phi) < math.radians(74)
        env = pleat_env(s, phi) * inz
        g = np.where(np.abs(frac) < .12, 1.0, 0.0)
        ridge = np.where((np.abs(frac) > .2), 1.0, 0.0)
        depth = 0.095 * np.clip(wid_f(s) / 1.0, .45, 1.0)
        disp += env * (-depth * g + 0.014 * ridge)
        groove = g * env
    p = p + out * disp[..., None]
    # midline features (y only)
    top_w = np.maximum(np.cos(th), 0)
    y = p[..., 1]
    for ks, h in KNUCKLES:
        y = y + h * np.exp(-((s - ks) / .0075) ** 2) * top_w ** 6
    y = y + 0.13 * np.exp(-((s - .192) / .020) ** 2) * top_w ** 8          # splash guard
    y = y - 0.05 * np.exp(-((s - .217) / .008) ** 2) * top_w ** 20          # blowholes
    y = y + 0.05 * sm(.01, .05, s) * (1 - sm(.14, .19, s)) * top_w ** 40    # rostrum ridge
    y = y + 0.06 * np.exp(-((s - .645) / .030) ** 2) * top_w ** 6          # hump under the dorsal fin
    p = np.stack([p[..., 0], y, p[..., 2]], -1)
    # brow over the eye
    bw = np.exp(-((s - .250) / .016) ** 2 - ((np.abs(th) - math.radians(78)) / .17) ** 2)
    p = p + out * (0.07 * bw)[..., None]
    return p, groove


def ring_thetas(s):
    """ring angles for station s, as sorted th in (-pi, pi]"""
    if s <= .535:
        # pleated belly (phi around the keel) + back
        phis = []
        for g in GROOVES:
            phis += [g - .3 * DPHI, g, g + .3 * DPHI]
        phis = [p for p in phis if abs(p) < math.radians(74.5)]
        th_low = [math.pi + p for p in phis]                     # around pi
        lo_edge = math.degrees(math.pi - max(phis))              # where pleats stop on +x side
        half = [0, 12, 26, 41, 56, 70, 80, 86, 90, 93, 97.5]
        half = [h for h in half if h < lo_edge - 3]
        ups = [math.radians(h) for h in half] + [-math.radians(h) for h in half[1:]]
        th = th_low + ups
    else:
        n = 40 if s < .72 else (32 if s < .9 else 24)
        th = [TAU * i / n for i in range(n)]
    th = np.sort(np.mod(np.array(th), TAU))
    return th


def build_body(mesh, stations):
    rings = []; params = []; cols = []
    for s in stations:
        th = ring_thetas(s)
        p, g = whale_point(np.full(len(th), s), th)
        rings.append(p); params.append(th / TAU)
        c = np.zeros((len(th), 4)); c[:, 0] = 1 - .5 * g
        d = np.abs(np.degrees(np.angle(np.exp(1j * th)))) - 90
        c[:, 0] *= 1 - .65 * (np.abs(d) < 2) * mouth_weight(s) - .25 * (np.abs(d + 4) < 4) * mouth_weight(s)
        cols.append(c)
    v, t = loft(rings, params, cap0=True, cap1=True)
    col = np.vstack(cols + [cols[0].mean(0)[None], cols[-1].mean(0)[None]])
    # body paint
    pos = v
    s = S(pos[:, 2]); x, y = pos[:, 0], pos[:, 1]
    b = bot_f(s); tp = top_f(s)
    rel = (y - b) / np.maximum(tp - b, .05)            # 0 keel .. 1 back
    nz = noise(pos, 1.3) * .65 + noise(pos, 3.7) * .35
    limit = pchip([(0,.16),(.1,.24),(.3,.30),(.5,.34),(.65,.27),(.8,.16),(1,.10)])(s)
    pale = 1 - sm(limit - .10, limit + .08, rel + (nz - .5) * .45)
    # dark chin mottling, pale blotches and healed scars
    pale *= 1 - .55 * sm(.56, .70, noise(pos + 7.3, 2.1)) * (1 - sm(.1, .3, s))
    scars = sm(.73, .82, noise(pos * [1, 1.6, .55] + 3.1, 2.6)) * (sm(.6, .9, s) + .25) * .32
    lines = (1 - sm(.03, .09, np.abs(noise(pos * [1, 3.2, .35] + 11.0, 1.7) - .5))) * sm(.62, .75, noise(pos + 21, .7)) * .4
    belly = 1 - sm(.0, .25, rel)
    pale *= 1 - .45 * sm(.54, .70, noise(pos * [1.5, 1, .6] + 31, 1.4)) * belly - .2 * sm(.5, .75, noise(pos + 17, 3.0)) * belly
    col[:, 2] = np.clip(pale + scars + lines, 0, 1)
    mesh.add(v, t, col, orient="vol")


def airfoil(u):
    return 5 * (0.2969 * np.sqrt(u) - 0.126 * u - 0.3516 * u**2 + 0.2843 * u**3 - 0.1015 * u**4)


U = np.array([0, .035, .12, .28, .48, .70, .88, 1.0])


def wing_ring(le, te, nrm, thick, us=U):
    """closed airfoil section; returns points and (u, side) per point; trailing edge stays slightly open"""
    top = [(u, 1) for u in us]
    bot = [(u, -1) for u in us[1:]][::-1]
    info = top + bot
    pts = np.array([le + (te - le) * u + nrm * side * (thick * airfoil(u) + (.004 if u == 1 else 0)) for u, side in info])
    return pts, np.array(info, float)


flip_path = [pchip(list(zip([0,.18,.42,.68,.86,1.0], v))) for v in (
    [.92, 1.62, 2.66, 3.66, 4.20, 4.55],          # x
    [-.80, -1.14, -1.53, -1.86, -2.03, -2.13],    # y
    [-2.80, -2.50, -1.80, -.83, -.03, .68])]      # z
flip_chord = pchip([(0,.92),(.08,.80),(.2,.91),(.33,1.02),(.5,.91),(.65,.80),(.78,.64),(.88,.47),(.95,.30),(1,.07)])
KNOBS = [(.13,.050),(.23,.075),(.335,.125),(.44,.070),(.535,.085),(.63,.115),(.72,.070),(.80,.065),(.875,.050),(.935,.035)]


def build_flipper(mesh, side):
    ts = [0, .07]
    k = [t for t, _ in KNOBS]
    edges = [.07] + k + [1.0]
    for i, t in enumerate(k):
        prev = edges[i]; nxt = edges[i + 2]
        ts += [(prev + t) / 2, t - (t - prev) * .2, t, t + (nxt - t) * .2]
    ts += [(k[-1] + 1) / 2, 1.0]
    ts = sorted(set(np.round(ts, 4)))
    rings = []; cols = []
    for t in ts:
        P = np.array([f(t) for f in flip_path])
        d = np.array([f(min(t + .01, 1)) - f(max(t - .01, 0)) for f in flip_path]); d /= np.linalg.norm(d)
        aft = np.array([0, 0, 1.0]); aft -= d * (aft @ d); aft /= np.linalg.norm(aft)
        nrm = np.cross(aft, d); nrm /= np.linalg.norm(nrm)
        if nrm[1] < 0: nrm = -nrm
        c = float(flip_chord(t))
        knob = 0.0; kk = 0.0
        for kt, kh in KNOBS:
            w = max(0.0, 1 - ((t - kt) / .032) ** 2)
            knob += kh * w ** .7; kk = max(kk, w)
        te_w = .018 * math.sin(t * 55) * sm(.2, .4, t)
        le = P - aft * (c * .45 + knob)
        te = P + aft * (c * .55 + float(te_w))
        thick = c * .15 * (1 - .5 * t) + .03 * kk * (1 - t) + .05 * (1 - sm(0, .2, t))
        pts, info = wing_ring(le, te, nrm, thick)
        if t > .01:
            pts[info[:, 0] == 0] += nrm * .0
        m = pts.copy(); m[:, 0] *= side
        rings.append(m)
        col = np.zeros((len(pts), 4)); col[:, 0] = 1
        col[:, 1] = sm(.06, .65, t)
        nz = noise(m, 2.4)
        under = info[:, 1] < 0
        lead = info[:, 0] < .1
        pale = np.where(under, .97 - .35 * sm(.62, .75, nz), 0.06 + .75 * sm(.60, .80, noise(m + 5, 1.6) + .25 * t))
        pale = np.where(lead, .65 + .3 * kk, pale)
        col[:, 2] = pale * sm(.02, .16, t)
        cols.append(col)
    v, t = loft(rings)
    col = np.vstack(cols + [cols[0].mean(0)[None], cols[-1].mean(0)[None]])
    mesh.add(v, t, col, orient="vol")


fl_le = pchip([(0,5.62),(.12,5.66),(.3,5.83),(.5,6.08),(.7,6.38),(.85,6.68),(.95,6.98),(1,7.24)])
fl_te = pchip([(0,6.80),(.035,6.88),(.09,7.01),(.2,7.10),(.4,7.07),(.6,7.05),(.78,7.10),(.9,7.19),(1,7.31)])
HALF = 2.35


def build_flukes(mesh):
    half = [0, .022, .045, .075, .11, .155]
    half += list(np.linspace(.2, .92, 18)) + [.955, .98, 1.0]
    ts = [-t for t in half[1:]][::-1] + half
    rings = []; cols = []
    us = np.array([0, .04, .13, .3, .5, .68, .83, .93, 1.0])
    for t in ts:
        a = abs(t)
        le = float(fl_le(a)); te = float(fl_te(a))
        # ragged, serrated trailing edge
        ser = .026 * math.sin(t * 71 + 2.2 * math.sin(t * 17)) * sm(.13, .22, a) * (1 - sm(.86, .95, a))
        ser += .025 * math.sin(t * 23 + 1.7) * sm(.15, .3, a) * (1 - sm(.85, .95, a))
        te += ser
        x = t * HALF
        y = .22 * a ** 2.2
        thick = .125 * (1 - a) ** 1.8 + .022 * (1 - a * .6)
        if a > .99: thick = .006
        pts, info = wing_ring(np.array([x, y, le]), np.array([x, y, te]), np.array([0, 1.0, 0]), thick, us)
        rings.append(pts)
        col = np.zeros((len(pts), 4)); col[:, 0] = 1
        u = info[:, 0]
        col[:, 1] = np.clip(sm(.03, .7, a) * .85 + .45 * sm(.2, 1.0, u) * sm(.02, .25, a), 0, 1)
        under = info[:, 1] < 0
        nz = noise(pts, 2.2) * .7 + noise(pts, 6.0) * .3
        patch = sm(.0, .08, a) * sm(.08, .2, a + (nz - .5) * .25) * (1 - sm(.70, .88, u + (nz - .5) * .5)) * (1 - sm(.84, .97, a)) * sm(.02, .1, u)
        pale = np.where(under, patch * (1 - .7 * sm(.60, .72, noise(pts + 9, 1.8))) + .25 * sm(.7, .8, nz), 0.0)
        col[:, 2] = pale
        cols.append(col)
    v, t = loft(rings)
    col = np.vstack(cols + [cols[0].mean(0)[None], cols[-1].mean(0)[None]])
    mesh.add(v, t, col, orient="vol")


def build_dorsal(mesh):
    rings = []; cols = []
    base = float(top_f(.655)) + .06
    z0 = float(Z(.615))
    #         height  leading  trailing
    for t, h, le, te in ((0,-.16,0.00,1.62),(.2,-.02,.30,1.48),(.4,.08,.52,1.36),(.6,.17,.70,1.29),(.78,.245,.86,1.27),(.9,.29,1.00,1.29),(1.0,.31,1.16,1.31)):
        y = base + h
        th = .13 * (1 - t) + .012
        us = np.array([0, .06, .2, .42, .68, .88, 1.0])
        pts, info = wing_ring(np.array([0, y, z0 + le]), np.array([0, y - .05 * t - .24 * (1 - t) ** 1.5, z0 + te]), np.array([1.0, 0, 0]), th, us)
        rings.append(pts)
        col = np.zeros((len(pts), 4)); col[:, 0] = 1; col[:, 1] = sm(.1, 1, t) * .5
        col[:, 2] = .4 * sm(.62, .75, noise(pts + 2, 4.0))
        cols.append(col)
    v, t = loft(rings)
    col = np.vstack(cols + [cols[0].mean(0)[None], cols[-1].mean(0)[None]])
    mesh.add(v, t, col, orient="vol")


def surf(s, th):
    """point and outward normal on the detailed head surface (no pleats)"""
    f = lambda s_, t_: whale_point(np.array(s_), np.array(t_))[0]
    p = f(s, th)
    ds = f(s + .002, th) - f(s - .002, th)
    dt = f(s, th + .02) - f(s, th - .02)
    n = np.cross(dt, ds); n /= np.linalg.norm(n)
    axis = np.array([0, (float(top_f(s)) + float(bot_f(s))) / 2, p[2]])
    if n @ (p - axis) < 0: n = -n
    return p, n


def build_head_bits(mesh):
    d = math.radians
    bumps = [(s, 0, .072) for s in (.028, .055, .086, .118, .150)]
    for sg in (1, -1):
        bumps += [(s, sg * d(38), r) for s, r in ((.022,.062),(.047,.070),(.080,.062),(.118,.066),(.158,.055))]
        bumps += [(s, sg * d(70), r) for s, r in ((.018,.055),(.040,.060),(.068,.052),(.098,.056),(.134,.050))]
        bumps += [(s, sg * d(105), r) for s, r in ((.030,.072),(.060,.082),(.093,.072),(.127,.076),(.163,.062),(.198,.055))]
        bumps += [(s, sg * d(128), r) for s, r in ((.020,.070),(.046,.055))]
    # the chin plate
    bumps += [(.012, math.pi, .12), (.022, d(163), .09), (.022, d(-163), .09), (.030, math.pi, .08)]
    for s, th, r in bumps:
        p, n = surf(s, th)
        v, t = dome(p, n, r, r * .62, sides=6)
        col = np.tile([.95, 0, 0, 0], (len(v), 1))
        col[:, 2] = .3 if (noise(p[None], 9)[0] > .62 or abs(th) > d(118)) else .03
        mesh.add(v, t, col)
    for sg in (1, -1):
        p, n = surf(.2505, sg * d(88))
        n = n + np.array([0, -.25, 0]); n /= np.linalg.norm(n)
        # lid ring then eyeball
        a = np.cross(n, [0, 1, 0]); a /= np.linalg.norm(a); b = np.cross(a, n)
        ang = np.arange(12) / 12 * TAU
        ring = lambda ra, rb, h: p + np.outer(np.cos(ang) * ra, a) + np.outer(np.sin(ang) * rb, b) + n * h
        rings = [ring(.23, .16, -.035), ring(.165, .11, .040), ring(.115, .072, .048), ring(.090, .058, .030),
                 ring(.070, .050, .055), ring(.035, .028, .072)]
        v, t = loft(rings, cap0=False, cap1=True)
        fn = np.cross(v[t][:, 1] - v[t][:, 0], v[t][:, 2] - v[t][:, 0])
        if np.sum(fn @ n) < 0: t = t[:, [0, 2, 1]]
        col = np.zeros((len(v), 4))
        col[:, 0] = np.concatenate([np.repeat([.95, .8, .65, .12, .05, .05], 12), [.05]])
        col[:, 2] = np.concatenate([np.repeat([.0, .22, .30, 0, 0, 0], 12), [0]])
        mesh.add(v, t, col)


def stations():
    s = [0.0015, .006, .014, .025, .038, .052, .068]
    s += list(np.arange(.087, .20, .0215))
    s += [.200, .212, .222, .230, .238, .246, .256, .268]
    s += list(np.arange(.290, .530, .0255)) + [.535]
    s += list(np.arange(.555, .70, .021))
    for ks, _ in KNUCKLES:
        s += [ks - .013, ks - .005, ks, ks + .005]
    s += [.897, .915, .935, .951, .964]
    s = sorted(x for x in s if x <= .9645)
    out = [s[0]]
    for x in s[1:]:
        if x - out[-1] > .0035: out.append(x)
    return out


def build():
    m = Mesh()
    build_body(m, stations())
    build_flipper(m, 1); build_flipper(m, -1)
    build_flukes(m)
    build_dorsal(m)
    build_head_bits(m)
    return finish(m, "whale", ao_dist=0.55, rays=24)


if __name__ == "__main__":
    d = build()
    write_glb(OUT + "/whale.glb", [d])
    tag = sys.argv[1] if len(sys.argv) > 1 else "r1"
    kw = dict(size=(800, 500))
    views = [render([d], 90, 0, **kw), render([d], 0, -89.9, rot=(-1, 0, 0), **kw), render([d], 45, -28, **kw),
             render([d], 40, 18, **kw), render([d], 120, -35, **kw), render([d], 8, -8, **kw)]
    sheet(views, f"{PREVIEW}/whale_{tag}.png")
    extra = [render([d], 0, -89.9, rot=(-1, 0, 0), mode="b", **kw), render([d], 90, 0, mode="b", **kw),
             render([d], 90, 0, mode="clay", target=(0, -.1, -4.2), dist=9, **kw), render([d], 0, -89.9, rot=(-1, 0, 0), target=(0, 0, 5.8), dist=9, **kw),
             render([d], 90, 8, target=(0, .4, 3.8), dist=10, **kw), render([d], 30, -55, mode="g", **kw)]
    sheet(extra, f"{PREVIEW}/whale_{tag}b.png")
