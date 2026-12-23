"""Whale fall, buoy, containers, debris."""
import math
import numpy as np
from common import *
from meshlib import *
from life import bez, lathe, ribbon

def whale(lod=0, seed=61):
    """20 m skeleton, head toward -Z, lying on the floor (origin mid-body on the ground)."""
    m = Model(seed); m.tile = 0.9; rng = np.random.default_rng(seed)
    sd = 8 if not lod else 4
    def spine(t):       # t 0 (neck) .. 1 (tail tip)
        z = -4.2 + 14.6 * t
        x = 0.9 * math.sin(t * 3.3) + 1.6 * max(t - 0.55, 0) ** 1.5 * 2
        y = 0.45 + 1.25 * math.sin(min(t / 0.45, 1) * 1.571) * (1 - smooth(0.35, 0.8, t))
        return np.array((x, y, z))
    nv = 46
    t = 0.0
    for i in range(nv):
        k = i / (nv - 1)
        size = 0.36 * (1 - 0.72 * smooth(0.45, 1.0, k)) * (0.8 + 0.2 * smooth(0, 0.15, k))
        p = spine(k); d = norm(spine(min(k + 0.01, 1)) - spine(max(k - 0.01, 0)))
        if i > 40:
            p = p + rng.standard_normal(3) * (0.07, 0.02, 0.05)
        p[1] = max(p[1], size * 0.7)
        R = frame(d)
        hl = 0.13 * (1 - 0.45 * k)
        prof = np.array([(0.02, -hl), (size * 0.9, -hl), (size, -hl * 0.6), (size * 0.72, 0), (size, hl * 0.6), (size * 0.9, hl), (0.02, hl)])
        sub = Model(i); sub.tile = 0.9
        lathe(sub, 'bone', prof if not lod else prof[[0, 1, 3, 5, 6]], 10 if not lod else 5, 0.08, seed=i)
        m.extend(sub, R, p)
        if k < 0.75:      # processes
            up = R[:, 2] if abs(R[1, 2]) > 0.7 else np.array((0, 1.0, 0))
            L = size * (2.4 if 0.1 < k < 0.6 else 1.4)
            m.tube('bone', bez(p + (0, size * 0.6, 0), p + (0, size + L * 0.6, 0.03), p + (0, size + L, 0.22), 4 if not lod else 3),
                   np.linspace(size * 0.28, size * 0.09, 4 if not lod else 3), sd // 2 + 1, not lod, ao=0.9)
            for s in (-1, 1):
                m.tube('bone', [p + (s * size * 0.6, 0.02, 0), p + (s * size * 2.0, -0.05, 0.06)], (size * 0.22, size * 0.1), 4 if not lod else 3, not lod, ao=0.85)
    for i in range(13):    # ribs: arching cage, the far end collapsing
        k = 0.05 + i * 0.033
        p = spine(k)
        span = 2.3 * math.sin((i + 2.2) / 17 * math.pi)
        for s in (-1, 1):
            broken = rng.random() < 0.18
            fall = smooth(8, 12, i) + (0.55 if (s > 0 and i in (3, 4, 9)) else 0)
            fall = min(fall, 1)
            p0 = p + (s * 0.3, 0.05, 0)
            stand = [p0, p0 + (s * span * 0.95, 0.75, 0.15), p0 + (s * span * 1.25, -0.9, 0.35), p0 + (s * span * 0.75, -p0[1] - 0.05, 0.6)]
            flat = [np.array((p[0] + s * 0.6, 0.12, p[2])), np.array((p[0] + s * (0.6 + span * 0.6), 0.18, p[2] + 0.25)),
                    np.array((p[0] + s * (0.6 + span * 1.2), 0.12, p[2] + 0.8)), np.array((p[0] + s * (0.5 + span * 1.45), 0.0, p[2] + 1.7))]
            c = [a * (1 - fall) + b * fall for a, b in zip(stand, flat)]
            tt = np.linspace(0, 1, 11 if not lod else 5)[:, None]
            path = (1 - tt) ** 3 * c[0] + 3 * (1 - tt) ** 2 * tt * c[1] + 3 * (1 - tt) * tt ** 2 * c[2] + tt ** 3 * c[3]
            if broken:
                path = path[:int(len(path) * 0.6)]
            path[:, 1] = np.maximum(path[:, 1], 0.06)
            rad = np.linspace(0.14, 0.055, len(path)) * (0.85 + 0.3 * math.sin((i + 2) / 17 * math.pi))
            m.tube('bone', path, rad, sd, True, ao=0.95)
    # skull: long flat rostrum, braincase, two bowed jaw bones
    def loft(sections, sides, name='bone'):
        rings = []
        for (z, w, h, y, pw) in sections:
            a = np.arange(sides + 1) / sides * 6.283
            cx = np.sign(np.cos(a)) * np.abs(np.cos(a)) ** pw * w
            cy = np.sign(np.sin(a)) * np.abs(np.sin(a)) ** pw * h
            cy = np.where(cy < 0, cy * 0.45, cy)
            rings.append(np.stack([cx + 0.0, cy + y, np.full_like(a, z)], 1))
        P = np.concatenate(rings)
        F = quads_grid(sides + 1, len(sections))
        N = vertex_normals(P, F)
        if (N[:, 1][np.argmax(P[:, 1])]) < 0:
            F = F[:, ::-1]
        C = np.zeros((len(P), 4)); C[:, 0] = np.clip(0.45 + P[:, 1] * 0.45, 0.4, 1); C[:, 2] = 0.4
        m.add(name, P, F, None, C, smooth=55)
    ns = 18 if not lod else 8
    for s in (-1, 1):      # paired rostrum bones with a gap between them
        sec = [(-9.6, 0.02, 0.02, 0.2, 1), (-9.3, 0.07, 0.07, 0.24, 0.8), (-8.0, 0.16, 0.11, 0.34, 0.6), (-6.6, 0.3, 0.16, 0.5, 0.6), (-5.5, 0.55, 0.26, 0.7, 0.7)]
        n0 = len(m.parts)
        loft(sec, ns)
        p = m.parts[-1]
        p['P'] = p['P'] + np.stack([s * np.interp(p['P'][:, 2], [-9.6, -5.5], [0.06, 0.42]), np.zeros(len(p['P'])), np.zeros(len(p['P']))], 1)
    loft([(-5.8, 0.75, 0.3, 0.72, 0.6), (-5.3, 1.25, 0.45, 0.82, 0.55), (-4.95, 0.8, 0.75, 1.0, 0.7), (-4.5, 0.75, 0.7, 0.95, 0.8), (-4.15, 0.4, 0.42, 0.75, 1), (-4.05, 0.02, 0.02, 0.7, 1)], ns)
    for s in (-1, 1):
        m.tube('bone', bez((s * 0.95, 0.62, -4.7), (s * 2.3, 0.05, -7.4), (s * 0.12, 0.14, -9.8), 16 if not lod else 7),
               np.interp(np.linspace(0, 1, 16 if not lod else 7), [0, 0.1, 0.55, 1], [0.13, 0.24, 0.17, 0.07]), sd, True, ao=0.8)
        # eye arch
        m.tube('bone', bez((s * 0.6, 1.05, -5.1), (s * 1.6, 0.9, -5.2), (s * 1.3, 0.45, -4.6), 7), 0.11, sd, True, ao=0.8)
        # shoulder blade + flipper
        base = np.array((s * 2.1, 0.12, -3.2))
        m.blob('bone', (0.75, 0.1, 0.55), base + (s * 0.1, 0.05, 0), rot(1, s * 25), sub=2 if not lod else 1, ao=0.8)
        m.tube('bone', [base + (s * 0.3, 0.1, 0.4), base + (s * 1.1, 0.1, 0.9)], (0.2, 0.14), sd, True, ao=0.8)
        for f in range(4):
            q = base + (s * 1.25, 0.08, 0.85 + f * 0.1)
            d = norm(np.array((s * 1.0, 0, 0.25 + f * 0.32)))
            for j in range(4 - (f == 3)):
                L = 0.34 - 0.045 * j
                m.tube('bone', [q, q + d * L * 0.82], (0.075 - j * 0.01, 0.06 - j * 0.01), 5 if not lod else 3, not lod, ao=0.75)
                q = q + d * L
    m.bake_ao(0.6, rays=14, dist=1.2)
    return m

def buoy(lod=0, seed=62):
    """origin = bottom of the float; line runs 40 m down (into the floor), lamp on top."""
    m = Model(seed); m.tile = 0.6
    s = 14 if not lod else 7
    lathe(m, 'paint_yellow', [(0.04, 0.0), (0.2, 0.04), (0.3, 0.2), (0.3, 0.42), (0.2, 0.58), (0.1, 0.62)], s)
    for y in (0.21, 0.4):
        lathe(m, 'rust', [(0.3, y - 0.03), (0.325, y - 0.02), (0.325, y + 0.02), (0.3, y + 0.03)], s)
    lathe(m, 'sponge', [(0.1, 0.62), (0.13, 0.68), (0.13, 0.84), (0.09, 0.92), (0.005, 0.94)], s, a_emit=[0.2, 1, 1, 1, 1])
    for k in range(4):
        a = k * math.pi / 2 + 0.4
        x, z = math.cos(a), math.sin(a)
        m.tube('rust', [(x * 0.19, 0.57, z * 0.19), (x * 0.19, 0.9, z * 0.19), (x * 0.08, 1.02, z * 0.08), (0, 1.04, 0)], 0.014, 4 if not lod else 3, False)
    m.tube('rust', [(0, 0.05, 0), (0, -10, 0), (0, -25, 0), (0, -40, 0)], 0.022, 5 if not lod else 3, False, ao=0.8)
    return m

def buoy_weight(lod=0, seed=63):
    m = Model(seed); m.tile = 0.8
    m.box('rust', (0.8, 0.4, 0.8), (0, 0.18, 0), rot(1, 20), bev=0.07)
    m.box('rust', (0.45, 0.22, 0.45), (0, 0.45, 0), rot(1, 45), bev=0.05)
    path = [(0.12 * math.cos(a), 0.62 + 0.12 * math.sin(a), 0) for a in np.linspace(0, 6.283, 9 if not lod else 5)]
    m.tube('rust', path, 0.025, 5 if not lod else 3, False)
    m.bake_ao(0.5, rays=10)
    return m

# ---- containers: 6.06 x 2.59 x 2.44, long axis X ----
CL, CH_, CW = 6.06, 2.59, 2.44

def corr_panel(m, mat, origin, eu, ev, n, lu, lv, waves, depth, lod, hole=None, nv=6, deform=None):
    """corrugated sheet: origin corner, unit eu (along the corrugation pitch), ev (along the ribs), outward n."""
    if lod:
        us = np.linspace(0, 1, 5); off = np.zeros(5)
    else:
        us = []; off = []
        for i in range(waves):
            for du, o in ((0.0, 0), (0.22, 0), (0.36, -1), (0.72, -1), (0.86, 0)):
                us.append((i + du) / waves); off.append(o)
        us.append(1.0); off.append(0)
        us = np.array(us); off = np.array(off, float)
    nv = 3 if lod else nv
    vs = np.linspace(0, 1, nv)
    origin, eu, ev, n = [np.asarray(a, float) for a in (origin, eu, ev, n)]
    P = origin + eu * (us[None, :, None] * lu) + ev * (vs[:, None, None] * lv) + n * (off[None, :, None] * depth)
    P = P.reshape(-1, 3)
    F = quads_grid(len(us), nv)
    if np.dot(np.cross(eu, ev), n) < 0:
        F = F[:, ::-1]
    if hole is not None:
        U, V = np.meshgrid(us, vs)
        uv = np.stack([U.ravel(), V.ravel()], 1)
        F = F[~hole(uv[F].mean(1))]
    if deform is not None:
        P = deform(P)
    C = np.zeros((len(P), 4)); C[:, 0] = np.tile(0.82 + 0.18 * (off == 0), nv); C[:, 2] = m.rng.random()
    C[:, 1] = np.clip(0.8 - (P[:, 1] / 1.2), 0, 0.8)
    m.add(mat, P, F, None, C, smooth=25)
    Ni = vertex_normals(P, F[:, ::-1])
    Ci = C.copy(); Ci[:, 0] *= 0.3
    m.add('rust', P + Ni * 0.02, F[:, ::-1], None, Ci, smooth=25)

def container(mat, kind, lod=0, seed=70):
    m = Model(seed); m.tile = 1.2
    rng = np.random.default_rng(seed)
    def deform(P):
        Q = P.copy()
        if kind == 'crushed':
            x, y, z = Q.T
            k = np.exp(-((x - 0.8) / 1.9) ** 2)
            Q[:, 1] = y * (1 - 0.55 * k * (y / CH_)) - 0.18 * k * (y / CH_) * np.sin(x * 5 + z * 3)
            Q[:, 2] = z * (1 + 0.16 * k * np.sin(y / CH_ * 3.14)) + 0.3 * (y / CH_) * k
            Q[:, 0] = x + 0.22 * (y / CH_) * (x / CL)
            Q += 0.07 * np.stack([fbm3(x, y, z, 1.6, 2, 0.5, s) for s in (1, 2, 3)], 1) * (0.4 + k)[:, None]
        elif kind == 'burst':
            x, y, z = Q.T
            bulge = np.exp(-((x - 1.4) / 1.3) ** 2 - ((y - 1.3) / 0.9) ** 2)
            Q[:, 2] = z + np.sign(z) * 0.55 * bulge * (np.abs(z) > 1.0) * (1 + 0.5 * fbm3(x, y, z, 2.5, 2, 0.5, 5))
            Q[:, 1] = y - 0.25 * bulge * (y > 2.3)
        return Q
    L2, W2 = CL / 2, CW / 2
    hole = None
    if kind == 'burst':
        def hole(uv):
            u = uv[:, 0] * CL - L2; v = uv[:, 1] * CH_
            return ((u - 1.4) / 0.95) ** 2 + ((v - 1.25) / 0.75) ** 2 + 0.35 * fbm2(u, v, 2.5, 3, 0.5, 6) < 1
    for s in (-1, 1):
        corr_panel(m, mat, (-L2, 0.12, s * W2), (1, 0, 0), (0, 1, 0), (0, 0, s), CL, CH_ - 0.24, 20, 0.055, lod, hole if s > 0 else None, 9 if kind != 'closed' else 3, deform)
    corr_panel(m, mat, (-L2, CH_ - 0.03, -W2), (1, 0, 0), (0, 0, 1), (0, 1, 0), CL, CW, 20, 0.04, lod, None, 7 if kind != 'closed' else 2, deform)
    corr_panel(m, mat, (-L2, 0.12, -W2), (0, 0, 1), (0, 1, 0), (-1, 0, 0), CW, CH_ - 0.24, 8, 0.05, lod, None, 5, deform)
    m.box('rust', (CL - 0.1, 0.06, CW - 0.1), (0, 0.14, 0))
    def beam(a, b, w):
        a = np.array(a, float); b = np.array(b, float)
        path = deform(a + (b - a) * np.linspace(0, 1, 9 if kind != 'closed' and not lod else 2)[:, None])
        for p, q in zip(path[:-1], path[1:]):
            d = q - p; l = np.linalg.norm(d)
            m.box(mat, (w, l + w * 0.5, w), (p + q) / 2, frame(d), g=0.2)
    for y in (0.08, CH_ - 0.08):
        for z in (-W2, W2):
            beam((-L2, y, z), (L2, y, z), 0.16)
        for x in (-L2, L2):
            beam((x, y, -W2), (x, y, W2), 0.16)
    for x in (-L2, L2):
        for z in (-W2, W2):
            beam((x, 0, z), (x, CH_, z), 0.17)
    # doors at +x
    for s in (-1, 1):
        door = Model(seed + s); door.tile = 1.2
        door.box(mat, (0.05, CH_ - 0.24, W2 - 0.06), (0, 0, -s * (W2 - 0.06) / 2), g=0.15)
        for dz in (0.3, 0.85):
            door.tube('rust', [(0.06, -CH_ / 2 + 0.15, -s * dz), (0.06, CH_ / 2 - 0.15, -s * dz)], 0.022, 5 if not lod else 3, False)
            if not lod:
                for yy in (-0.95, 0.0, 0.95):
                    door.box('rust', (0.06, 0.07, 0.1), (0.05, yy, -s * dz))
        ang = 0
        if kind == 'burst':
            ang = 105 if s > 0 else 62
        if kind == 'crushed' and s < 0:
            ang = 14
        m.extend(door, rot(1, s * ang), deform(np.array([(L2 - 0.03, CH_ / 2, s * (W2 - 0.04))]))[0])
    if kind == 'burst':
        for k in range(9):
            m.box(rng.choice(['wood', 'wood', 'paint_white']), rng.uniform(0.35, 0.8, 3), (L2 - 0.6 + rng.uniform(-0.5, 2.6), 0.3, rng.uniform(-1.1, 1.1)),
                  rot(1, rng.uniform(0, 90)) @ rot(0, rng.uniform(-35, 35)), bev=0.03)
    m.bake_ao(0.55, rays=12, dist=1.0)
    return m

# ---- debris ----
def crate(lod=0, seed=81):
    m = Model(seed); m.tile = 0.8
    def one(c, s, R):
        sub = Model(seed); sub.tile = 0.8
        sub.box('wood', (s * 0.92, s * 0.92, s * 0.92), (0, 0, 0), ao=0.55)
        e = s / 2 - 0.04
        for ax in range(3):
            for a in (-1, 1):
                for b in (-1, 1):
                    size = [0.09, 0.09, 0.09]; size[ax] = s
                    p = [0, 0, 0]; p[(ax + 1) % 3] = a * e; p[(ax + 2) % 3] = b * e
                    sub.box('wood', size, p, bev=0.012)
        if not lod:
            for f in (-1, 1):
                sub.box('wood', (0.09, s * 1.2, 0.03), (0, 0, f * s / 2), rot(2, 45 * f))
                sub.box('wood', (0.03, s * 1.2, 0.09), (f * s / 2, 0, 0), rot(0, 45 * f))
        m.extend(sub, R, c)
    one((0, 0.52, 0), 1.1, rot(1, 12) @ rot(2, 3))
    one((1.05, 0.3, 0.5), 0.75, rot(1, -30) @ rot(0, 22))
    one((0.15, 1.38, 0.1), 0.62, rot(1, 40))
    m.bake_ao(0.5, rays=10)
    return m

def drums(lod=0, seed=82):
    m = Model(seed); m.tile = 0.8
    prof = [(0.01, 0.0), (0.29, 0.0), (0.31, 0.03), (0.29, 0.07), (0.29, 0.3), (0.31, 0.32), (0.29, 0.34), (0.29, 0.6), (0.31, 0.62), (0.29, 0.64), (0.29, 0.86), (0.31, 0.9), (0.29, 0.92), (0.01, 0.89)]
    if lod:
        prof = [prof[i] for i in (0, 1, 4, 10, 12, 13)]
    for i, (c, R, mat) in enumerate((((0, 0, 0), np.eye(3), 'paint_blue'), ((0.68, 0, 0.12), rot(2, 4), 'rust'), ((-0.2, 0.29, 0.95), rot(0, 90) @ rot(1, 30), 'paint_red'),
                                      ((0.9, 0.22, -0.8), rot(2, 74) @ rot(1, 70), 'rust'))):
        sub = Model(seed + i); sub.tile = 0.8
        lathe(sub, mat, prof, 14 if not lod else 7, 0.015 if i < 2 else 0.12, seed=seed + i, g=np.linspace(0.6, 0.1, len(prof)))
        P = sub.parts[0]['P']
        m.extend(sub, R, np.array(c, float) - (R @ (0, 0.45, 0) - np.array((0, 0.45, 0)) if i > 1 else 0))
    lift = m.verts()[:, 1].min()
    for p in m.parts:
        p['P'][:, 1] -= lift + 0.04
    m.bake_ao(0.5, rays=10)
    return m

def cable_reel(lod=0, seed=83):
    m = Model(seed); m.tile = 0.8
    sub = Model(seed); sub.tile = 0.8
    s = 18 if not lod else 9
    for y in (0.0, 1.0):
        lathe(sub, 'wood', [(0.06, y), (0.92, y), (0.95, y + 0.03), (0.95, y + 0.09), (0.92, y + 0.12), (0.06, y + 0.12)], s)
    lathe(sub, 'rust', [(0.56, 0.12), (0.6, 0.2), (0.58, 0.55), (0.6, 0.9), (0.56, 1.0)], s, 0.04, 0.07, 10)
    if not lod:
        a = np.linspace(0, 6 * 6.283, 200)
        sub.tube('rust', np.stack([np.cos(a) * 0.63, 0.18 + a / a[-1] * 0.76, np.sin(a) * 0.63], 1), 0.045, 5, True)
    R = rot(1, 25) @ rot(2, 90) @ rot(0, 7)
    m.extend(sub, R, np.array((0.56, 0.9, 0)))
    m.tube('rust', bez((0.2, 0.3, 0.55), (0.6, -0.15, 1.6), (2.2, 0.05, 1.3), 10), 0.045, 6 if not lod else 3, True)
    m.bake_ao(0.5, rays=10)
    return m

def railing(lod=0, seed=84):
    m = Model(seed); m.tile = 0.6
    def bend(p):
        x, y, z = p
        return np.array((x, y - 0.25 * y * smooth(0.5, 2.2, x) - 0.02, z + y * 0.8 * smooth(0.2, 2.2, x)))
    for x in np.linspace(-2.2, 2.2, 5):
        m.tube('paint_white', [bend((x, y, 0)) for y in np.linspace(-0.1, 1.1, 4)], 0.04, 6 if not lod else 3, True, g=0.5)
    for y in (0.4, 0.75, 1.1):
        xs = np.linspace(-2.4, 2.4 if y > 0.5 else 1.3, 14 if not lod else 6)
        m.tube('paint_white' if y > 1 else 'rust', [bend((x, y, 0)) for x in xs], 0.032 if y < 1 else 0.05, 6 if not lod else 3, True, g=0.4)
    m.box('rust', (3.0, 0.06, 0.5), (-0.7, 0.0, 0.1), rot(2, 2))
    m.bake_ao(0.4, rays=8)
    return m

def hatch_door(lod=0, seed=85):
    """watertight door torn off, lying tilted."""
    m = Model(seed); m.tile = 0.8
    sub = Model(seed); sub.tile = 0.8
    sub.box('paint_white', (1.0, 0.09, 1.9), (0, 0, 0), bev=0.04, g=0.5)
    for x, z, w, d in ((0, 0.83, 0.82, 0.07), (0, -0.83, 0.82, 0.07), (0.38, 0, 0.07, 1.7), (-0.38, 0, 0.07, 1.7)):
        sub.box('rust', (w, 0.05, d), (x, 0.06, z), bev=0.015)
    for dz in (0.0,):
        sub.tube('rust', [(0.2 * math.cos(a), 0.17, dz + 0.2 * math.sin(a)) for a in np.linspace(0, 6.283, 17 if not lod else 7)], 0.025, 6 if not lod else 3, False)
        for k in range(4):
            a = k * 1.571 + 0.4
            sub.tube('rust', [(0, 0.17, dz), (0.2 * math.cos(a), 0.17, dz + 0.2 * math.sin(a))], 0.018, 4, False)
        sub.tube('rust', [(0, 0.05, dz), (0, 0.18, dz)], 0.05, 7 if not lod else 4, True)
    for z in (-0.6, 0.6):
        sub.box('rust', (0.14, 0.1, 0.18), (-0.54, 0.02, z), bev=0.02)
    m.extend(sub, rot(1, 15) @ rot(2, 14) @ rot(0, -6), (0, 0.18, 0))
    m.bake_ao(0.4, rays=8)
    return m

def anchor_chain(lod=0, seed=86):
    m = Model(seed); m.tile = 0.6
    rng = np.random.default_rng(seed)
    def link(c, d, roll):
        R = frame(d)
        a = np.linspace(0, 6.283, 13 if not lod else 7)
        loc = np.stack([0.14 * np.cos(a), 0.24 * np.sin(a), np.zeros_like(a)], 1) @ rot(1, roll).T
        m.tube('rust', loc @ R.T + c, 0.055, 5 if not lod else 3, False)
    n = 24
    for i in range(n):
        t = i / n
        def pt(t):
            return np.array((-3.5 + 6.5 * t, 0.07 + 0.25 * max(0, math.sin(t * 9)) * (t < 0.4), 1.1 * math.sin(t * 7.5)))
        link(pt(t) , norm(pt(t + 0.02) - pt(t)), 90 * (i % 2) + rng.uniform(-12, 12))
    # anchor at the end
    base = np.array((3.4, 0.15, 1.0))
    R = rot(1, -35) @ rot(2, -80)
    sub = Model(seed); sub.tile = 0.8
    sub.tube('rust', [(0, -0.2, 0), (0, 1.9, 0)], 0.13, 8 if not lod else 4, True)
    sub.tube('rust', bez((-0.9, 0.55, 0), (0, -0.65, 0), (0.9, 0.55, 0), 9 if not lod else 5), 0.14, 8 if not lod else 4, True)
    for s in (-1, 1):
        sub.blob('rust', (0.22, 0.3, 0.09), (s * 0.92, 0.6, 0), rot(2, -s * 30), sub=1)
    sub.tube('rust', [(-0.55, 1.65, 0), (0.55, 1.65, 0)], 0.075, 6 if not lod else 3, True)
    m.extend(sub, R, base)
    m.bake_ao(0.45, rays=8)
    return m

THINGS = {
    'whale': whale, 'buoy': buoy, 'buoy_weight': buoy_weight,
    'container_closed': lambda l: container('paint_red', 'closed', l, 70),
    'container_burst': lambda l: container('paint_blue', 'burst', l, 71),
    'container_crushed': lambda l: container('paint_green', 'crushed', l, 72),
    'debris_crates': crate, 'debris_drums': drums, 'debris_cable_reel': cable_reel, 'debris_railing': railing,
    'debris_door': hatch_door, 'debris_anchor_chain': anchor_chain,
}
