"""Kelp, sea grass, corals, sponges, animals."""
import math
import numpy as np
from common import *
from meshlib import *

def bez(p0, p1, p2, n):
    t = np.linspace(0, 1, n)[:, None]
    return (1 - t) ** 2 * np.array(p0) + 2 * t * (1 - t) * np.array(p1) + t ** 2 * np.array(p2)

def ribbon(m, mat, path, side, width, u0, u1, C, cup=0.0, twist=0.0):
    """strip with 3 columns (cupped), UV across [u0,u1], v 0..1."""
    n = len(path)
    T = norm(np.gradient(path, axis=0))
    w = np.broadcast_to(np.asarray(width, float), (n,))
    cols = 3 if cup else 2
    P = []; N = []
    for i in range(n):
        s = np.array(side, float); s = norm(s - T[i] * (s @ T[i]))
        nn = np.cross(T[i], s)
        a = twist * i / n
        s2 = s * math.cos(a) + nn * math.sin(a); nn = np.cross(T[i], s2)
        for k in range(cols):
            x = k / (cols - 1) - 0.5
            P.append(path[i] + s2 * x * w[i] + nn * cup * w[i] * (abs(x) * 2 - 0.5)); N.append(nn)
    P = np.array(P); N = np.array(N)
    UV = np.stack([np.tile(np.linspace(u0, u1, cols), n), np.repeat(1 - np.linspace(0.005, 0.995, n), cols)], 1)
    F = quads_grid(cols, n)
    Cc = np.asarray(C, float)
    if Cc.ndim == 1:
        Cc = np.tile(Cc, (len(P), 1))
    else:
        Cc = np.repeat(Cc, cols, 0)
    m.add(mat, P, F, UV, Cc, N)
    if mat != 'plant':      # only 'plant' is drawn double-sided
        m.add(mat, P, F[:, ::-1], UV, Cc, -N)

def kelp(seed, height=30.0, lod=0):
    """Giant kelp: a few stipes twining upward, blades with gas bladders. B = height 0..1."""
    m = Model(seed); rng = np.random.default_rng(seed); m.tile = 1.0
    nst = 3 if not lod else 3
    for s in range(nst):
        h = height * (1.0 if s == 0 else rng.uniform(0.55, 0.93))
        ph = rng.uniform(0, 6.28); base = np.array((math.cos(ph), 0, math.sin(ph))) * rng.uniform(0.1, 0.6)
        n = 16 if not lod else 8
        t = np.linspace(0, 1, n)
        lean = rng.uniform(-1, 1, 2) * 1.6
        path = np.stack([base[0] + lean[0] * t ** 2 + 0.35 * np.sin(t * 9 + ph) * t,
                         t * h - 0.3, base[2] + lean[1] * t ** 2 + 0.35 * np.cos(t * 7 + ph) * t], 1)
        sides = 4 if not lod else 3
        T = norm(np.gradient(path, axis=0))
        rings = []
        for i in range(n):
            x = norm(np.cross(T[i], (0, 0, 1))); y = np.cross(T[i], x)
            a = np.arange(sides + 1) / sides * 2 * math.pi
            r = 0.07 * (1 - 0.55 * t[i])
            rings.append(path[i] + r * (np.outer(np.cos(a), x) + np.outer(np.sin(a), y)))
        P = np.concatenate(rings)
        UV = np.stack([np.tile(np.linspace(0.77, 0.98, sides + 1), n), np.repeat(t * h / 2.0, sides + 1)], 1)
        C = np.zeros((len(P), 4)); C[:, 0] = 0.8; C[:, 2] = np.repeat(t * h / height, sides + 1)
        N = np.concatenate([norm(rings[i] - path[i]) for i in range(n)])
        m.add('plant', P, quads_grid(sides + 1, n)[:, ::-1], UV, C, N)
        step = 1.0 if not lod else 2.6
        y = rng.uniform(1.0, 2.0); k = 0
        while y < h - 0.5:
            i = y / h
            p = np.array([np.interp(y - 0.0, path[:, 1], path[:, c]) for c in range(3)])
            p[1] = y
            a = ph + k * 2.4
            out = np.array((math.cos(a), 0, math.sin(a)))
            L = rng.uniform(1.7, 3.0) * (0.75 + 0.45 * i) * (1.0 if not lod else 1.3)
            W = rng.uniform(0.42, 0.66) * (1.0 if not lod else 1.8)
            stem = p + out * 0.22 + (0, 0.1, 0)
            tip = p + out * L * 0.8 + np.array((0.25, L * rng.uniform(0.05, 0.6), 0.1))
            mid = p + out * L * 0.6 + (0, L * 0.55, 0)
            bp = bez(stem, mid, tip, 5 if not lod else 3)
            C = np.zeros((len(bp), 4)); C[:, 0] = 0.55 + 0.45 * np.linspace(0, 1, len(bp)); C[:, 2] = np.clip(bp[:, 1] / height, 0, 1)
            ribbon(m, 'plant', bp, np.cross(out, (0, 1, 0)), W, 0.0, 0.5, C, cup=0.16 if not lod and k % 2 == 0 else 0.0, twist=rng.uniform(-1.2, 1.2))
            if not lod:
                c = p + out * 0.17 + (0, 0.07, 0)
                V = np.array(((0.11, 0, 0), (-0.11, 0, 0), (0, 0.17, 0), (0, -0.17, 0), (0, 0, 0.11), (0, 0, -0.11))) + c
                F = np.array(((0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)))
                Cb = np.zeros((6, 4)); Cb[:, 0] = 1; Cb[:, 2] = y / height
                m.add('plant', V, F, np.tile((0.87, 0.5), (6, 1)) + (V - c)[:, :2] * 0.3, Cb, norm(V - c))
            y += step * rng.uniform(0.7, 1.3); k += 1
    # holdfast
    for k in range(7 if not lod else 3):
        a = k / 7 * 6.28 + rng.random()
        path = bez((0, 0.6, 0), (math.cos(a) * 0.5, 0.5, math.sin(a) * 0.5), (math.cos(a) * 1.0, -0.2, math.sin(a) * 1.0), 4)
        C = np.zeros((4, 4)); C[:, 0] = 0.6
        ribbon(m, 'plant', path, (math.sin(a), 0, -math.cos(a)), 0.14, 0.8, 0.95, C)
    return m

def seagrass(lod=0, seed=5):
    m = Model(seed); rng = np.random.default_rng(seed)
    n = 22 if not lod else 8
    for k in range(n):
        a = rng.uniform(0, 6.28); r = 0.55 * math.sqrt(rng.random())
        base = np.array((math.cos(a) * r, -0.05, math.sin(a) * r))
        h = rng.uniform(0.4, 1.05)
        lean = np.array((math.cos(a), 0, math.sin(a))) * rng.uniform(0.05, 0.4) + (0.12, 0, 0.05)
        path = bez(base, base + (0, h * 0.7, 0), base + lean + (0, h, 0), 4 if not lod else 3)
        t = np.linspace(0, 1, len(path))
        C = np.zeros((len(path), 4)); C[:, 0] = 0.65 + 0.35 * t; C[:, 2] = t
        bi = rng.integers(3)
        b = rng.uniform(0, 6.28)
        ribbon(m, 'plant', path, (math.cos(b), 0, math.sin(b)), 0.075 if not lod else 0.17, 0.5 + bi / 12, 0.5 + (bi + 1) / 12, C)
    return m

def table_coral(lod=0, seed=21, mat='coral_teal'):
    m = Model(seed); m.tile = 0.8; rng = np.random.default_rng(seed)
    def disc(cx, cz, y, R, tilt):
        ns = 28 if not lod else 10
        rings = np.array((0.05, 0.35, 0.65, 0.88, 1.0)) if not lod else np.array((0.05, 0.6, 1.0))
        lob = 1 + 0.16 * fbm3(np.cos(np.arange(ns) / ns * 6.28) * 2 + seed, np.sin(np.arange(ns) / ns * 6.28) * 2, y, 1.0, 3)
        top = []; bot = []
        for rr in rings:
            a = np.arange(ns) / ns * 6.283
            x = np.cos(a) * R * rr * lob; z = np.sin(a) * R * rr * lob
            yy = y + tilt[0] * x + tilt[1] * z + 0.16 * R * rr ** 2 + 0.035 * R * fbm3(x * 5, z * 5, seed, 1.0, 3)
            top.append(np.stack([cx + x, yy, cz + z], 1))
            bot.append(np.stack([cx + x, yy - 0.09 * R * (1.15 - rr) - 0.02, cz + z], 1))
        nr = len(rings)
        P = np.concatenate(top + bot[::-1])
        F = quads_grid(ns, nr * 2, closed_u=True)
        C = np.zeros((len(P), 4)); C[:, 0] = 1; C[:, 2] = rng.random()
        C[nr * ns:, 0] = 0.4
        C[:ns, 0] = 0.7
        fn = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
        if fn[:ns * 2, 1].sum() < 0:
            F = F[:, ::-1]
        m.add(mat, P, F, None, C, smooth=50)
        if not lod:      # branchlets on the top
            for k in range(int(70 * R)):
                a = rng.uniform(0, 6.28); rr = math.sqrt(rng.random()) * 0.96
                x = math.cos(a) * R * rr; z = math.sin(a) * R * rr
                yy = y + tilt[0] * x + tilt[1] * z + 0.16 * R * rr ** 2
                p = np.array((cx + x, yy - 0.01, cz + z))
                r = 0.03; h = rng.uniform(0.05, 0.11)
                V = np.array(((r, 0, 0), (-r / 2, 0, r * 0.87), (-r / 2, 0, -r * 0.87), (x * 0.03, h, z * 0.03))) + p
                Fc = np.array(((0, 2, 3), (2, 1, 3), (1, 0, 3)))
                Cc = np.array(((0.7, 0, 0.5, 0),) * 3 + ((1, 1, 0.5, 0),))
                m.add(mat, V, Fc, None, Cc, smooth=20)
    def stem(x, z, y, r):
        path = bez((x * 0.2, -0.2, z * 0.2), (x * 0.4, y * 0.6, z * 0.4), (x, y - 0.03, z), 5 if not lod else 3)
        m.tube(mat, path, np.linspace(r * 1.8, r, len(path)), 7 if not lod else 4, False, ao=0.55)
    stem(0.1, 0.05, 0.85, 0.11); disc(0.15, 0.05, 0.85, 1.25, (0.06, -0.03))
    stem(-0.7, 0.45, 0.45, 0.08); disc(-0.85, 0.55, 0.45, 0.65, (-0.12, 0.08))
    return m

def branch_rec(m, mat, p, d, r, L, depth, rng, lod, curl=0.55):
    q = p + d * L
    mid = (p + q) / 2 + rng.standard_normal(3) * L * 0.09
    path = bez(p, mid, q, 3 if not lod else 2)
    r2 = r * 0.72
    tipg = 1.0 if depth == 0 else 0.0
    m.tube(mat, path, np.linspace(r, r2 if depth else r * 0.45, len(path)), 4 if not lod else 3, depth == 0 and not lod, ao=0.55 + 0.45 * (depth < 2), g=tipg, b=0.5)
    if depth > 0:
        for k in range(2 if rng.random() < 0.72 else 3):
            nd = norm(d + norm(rng.standard_normal(3)) * curl + np.array((0, 0.45, 0)))
            branch_rec(m, mat, q, nd, r2, L * rng.uniform(0.72, 0.95), depth - 1, rng, lod, curl)

def staghorn(lod=0, seed=22, mat='coral_yellow'):
    m = Model(seed); m.tile = 0.5; rng = np.random.default_rng(seed)
    for k in range(5 if not lod else 4):
        a = k / 5 * 6.28 + rng.random() * 0.5
        d = norm(np.array((math.cos(a) * 0.7, 1.0, math.sin(a) * 0.7)))
        branch_rec(m, mat, np.array((math.cos(a) * 0.15, -0.1, math.sin(a) * 0.15)), d, 0.085, 0.46, 2 if not lod else 1, rng, lod)
    return m

def brain(lod=0, seed=23, mat='coral'):
    m = Model(seed); m.tile = 0.9
    V, F = icosphere(4 if not lod else 3)
    x, y, z = V.T
    wx = x + 0.35 * fbm3(x, y, z, 2.0, 2, 0.5, seed); wz = z + 0.35 * fbm3(x, y, z, 2.0, 2, 0.5, seed + 1); wy = y + 0.35 * fbm3(x, y, z, 2.0, 2, 0.5, seed + 2)
    g = fbm3(wx, wy, wz, 4.6, 1, 0.5, seed + 3)
    groove = np.exp(-(g / 0.14) ** 2)
    r = 1 - 0.085 * groove + 0.08 * fbm3(x, y, z, 1.3, 3, 0.5, seed + 4)
    P = V * r[:, None] * np.array((0.95, 0.72, 0.9)) + (0, 0.42, 0)
    low = P[:, 1] < -0.08
    P[low, 1] = -0.08 - 0.03 * (-0.08 - P[low, 1])
    C = np.zeros((len(P), 4)); C[:, 0] = (1 - 0.6 * groove) * np.clip(0.45 + P[:, 1] * 1.3, 0.35, 1); C[:, 2] = 0.5
    keep = simplify(P, F, 1400 if not lod else 260)
    from scipy.spatial import cKDTree
    _, i = cKDTree(P).query(keep[0])
    m.add(mat, keep[0], keep[1], None, C[i], smooth=75)
    return m

def fan(lod=0, seed=24, mat='coral_violet'):
    """gorgonian: a flat lattice of branches in the XY plane."""
    m = Model(seed); m.tile = 0.5; rng = np.random.default_rng(seed)
    tips = []
    def rec(p, a, r, L, depth):
        d = np.array((math.sin(a), math.cos(a), 0))
        q = p + d * L + np.array((0, 0, rng.normal(0, 0.03)))
        ribbon_path = np.array((p, (p + q) / 2 + rng.standard_normal(3) * (0.03, 0.03, 0.02), q))
        if depth > (1 if lod else 0):
            m.tube(mat, ribbon_path, np.linspace(r, r * 0.7, 3), 4 if not lod else 3, False, ao=0.6 + 0.4 * (depth < 3), b=0.5)
        else:
            C = np.zeros((3, 4)); C[:, 0] = 1; C[:, 1] = 1; C[:, 2] = 0.5
            ribbon(m, mat, ribbon_path, (math.cos(a), -math.sin(a), 0), r * 2.2, 0, 0.3, C)
        if depth > 0:
            for k, s in enumerate((-1, 1)):
                rec(q, np.clip(a + s * rng.uniform(0.25, 0.6), -1.55, 1.55), r * 0.74, L * rng.uniform(0.76, 0.92), depth - 1)
            if rng.random() < 0.7:
                rec((p + q) / 2, np.clip(a + rng.choice((-1, 1)) * 0.95, -1.7, 1.7), r * 0.5, L * 0.6, max(depth - 2, 0))
    for a in (-0.55, 0.05, 0.6):
        rec(np.array((0, 0.12, 0)), a, 0.042, 0.44, 4 if not lod else 3)
    m.tube(mat, [(0, -0.15, 0), (0, 0.15, 0)], (0.09, 0.055), 7 if not lod else 4, False, ao=0.5)
    return m

def lathe(m, mat, profile, sides, wob=0.0, ribs=0.0, nribs=0, seed=0, bend=(0, 0), origin=(0, 0, 0), ao=None, a_emit=None, g=None):
    """profile: list of (r, y). Surface of revolution, optional ribs/wobble."""
    pr = np.asarray(profile, float)
    n = len(pr)
    a = np.arange(sides + 1) / sides * 2 * math.pi
    rings = []
    ymax = pr[:, 1].max()
    for r, y in pr:
        rr = r * (1 + ribs * np.abs(np.sin(a * nribs / 2)) + wob * fbm3(np.cos(a) * 1.7, y * 3, np.sin(a) * 1.7, 1.0, 3, 0.5, seed))
        t = y / (ymax + 1e-9)
        rings.append(np.stack([rr * np.cos(a) + bend[0] * t * t, np.full_like(a, y), rr * np.sin(a) + bend[1] * t * t], 1))
    P = np.concatenate(rings) + np.asarray(origin, float)
    L = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(pr, axis=0).T))])
    circ = max(1, round(2 * math.pi * pr[:, 0].max() / m.tile))
    UV = np.stack([np.tile(a / 6.2832 * circ, n), np.repeat(L / m.tile, sides + 1)], 1)
    F = quads_grid(sides + 1, n)[:, ::-1]
    C = np.zeros((len(P), 4)); C[:, 0] = np.repeat(np.ones(n) if ao is None else ao, sides + 1)
    C[:, 1] = np.repeat(np.zeros(n) if g is None else g, sides + 1)
    C[:, 2] = m.rng.random()
    C[:, 3] = np.repeat(np.zeros(n) if a_emit is None else a_emit, sides + 1)
    N = vertex_normals(P, F)
    N = N.reshape(n, sides + 1, 3); s = N[:, 0] + N[:, sides]; N[:, 0] = s; N[:, sides] = s; N = N.reshape(-1, 3)
    m.add(mat, P, F, UV, C, norm(N))

def tube_sponge(lod=0, seed=25, mat='coral_yellow'):
    m = Model(seed); m.tile = 0.6; rng = np.random.default_rng(seed)
    specs = [(0, 0, 1.25, 0.17), (0.3, 0.12, 0.9, 0.14), (-0.22, 0.25, 0.75, 0.12), (-0.28, -0.18, 1.0, 0.15), (0.15, -0.3, 0.55, 0.11), (0.45, -0.15, 0.4, 0.09)]
    for x, z, h, r in specs:
        prof = [(r * 0.7, -0.1), (r * 0.8, h * 0.2), (r * 0.95, h * 0.5), (r * 0.9, h * 0.75), (r * 1.2, h), (r * 1.05, h + 0.02), (r * 0.75, h - 0.02), (r * 0.6, h * 0.75), (0.02, h * 0.55)]
        lathe(m, mat, prof if not lod else [prof[0], prof[2], prof[4], prof[6], prof[8]], 12 if not lod else 6, 0.14, 0.05 if not lod else 0, 12, seed,
              bend=(x * 0.55, z * 0.55), origin=(x * 0.7, 0, z * 0.7),
              ao=[0.45, 0.7, 0.9, 1, 1, 1, 0.5, 0.25, 0.15] if not lod else [0.45, 0.9, 1, 0.5, 0.15])
    return m

def barrel_sponge(lod=0, seed=26, mat='coral'):
    m = Model(seed); m.tile = 0.9
    prof = [(0.42, -0.15), (0.55, 0.08), (0.7, 0.35), (0.76, 0.65), (0.7, 0.95), (0.6, 1.2), (0.56, 1.3), (0.46, 1.31), (0.38, 1.15), (0.3, 0.8), (0.02, 0.6)]
    ao = [0.4, 0.65, 0.9, 1, 1, 1, 1, 0.8, 0.4, 0.2, 0.12]
    if lod:
        prof = prof[::2] + [prof[-1]] if len(prof) % 2 == 0 else prof[::2]; ao = ao[::2]
    lathe(m, mat, prof, 36 if not lod else 12, 0.14, 0.13 if not lod else 0.05, 18 if not lod else 6, seed, ao=ao)
    return m

def pillar_coral(lod=0, seed=27, mat='coral_pink'):
    m = Model(seed); m.tile = 0.6; rng = np.random.default_rng(seed)
    for k in range(9):
        a = k * 2.4; r = 0.11 * math.sqrt(k) * 1.6
        h = 1.3 - r * 0.9 + rng.uniform(-0.2, 0.2); rad = rng.uniform(0.09, 0.14)
        x = math.cos(a) * r; z = math.sin(a) * r
        prof = [(rad * 1.3, -0.1), (rad, h * 0.3), (rad * 1.05, h * 0.65), (rad * 0.95, h * 0.9), (rad * 0.7, h), (0.01, h + rad * 0.35)]
        if lod:
            prof = [prof[0], prof[2], prof[4], prof[5]]
        lathe(m, mat, prof, 10 if not lod else 5, 0.25, origin=(x, 0, z), bend=(x * 0.3, z * 0.3), seed=seed + k,
              ao=np.clip(np.linspace(0.45, 1.3, len(prof)), 0, 1), g=np.linspace(0, 0.8, len(prof)))
    return m

def plate_coral(lod=0, seed=28, mat='coral_pink'):
    """lettuce / foliose coral: whorl of ruffled leaves."""
    m = Model(seed); m.tile = 0.6; rng = np.random.default_rng(seed)
    nu, nv = (12, 5) if not lod else (6, 3)
    for k in range(9):
        a0 = k * 2.4; R = rng.uniform(0.45, 0.85) * (1.0 - k * 0.035); lift = 0.2 + k * 0.09
        u = np.linspace(-1.1, 1.1, nu); v = np.linspace(0.05, 1, nv)
        U, V = np.meshgrid(u, v)
        A = a0 + U * 0.95
        r = V * R * (1 - 0.18 * U ** 2)
        ruf = 0.07 * np.sin(U * 9 + k) * V ** 2 + 0.04 * np.sin(U * 17 + 2 * k) * V ** 3
        P = np.stack([np.cos(A) * r, lift * (0.3 + V * 0.2) + (V ** 2) * R * 0.45 + ruf - 0.05, np.sin(A) * r], -1).reshape(-1, 3)
        C = np.zeros((len(P), 4)); C[:, 0] = np.clip(0.35 + 0.75 * V.ravel(), 0, 1); C[:, 1] = smooth(0.8, 1.0, V.ravel()); C[:, 2] = 0.5
        F = quads_grid(nu, nv)
        fn = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
        if fn[:, 1].sum() < 0:
            F = F[:, ::-1]
        N = vertex_normals(P, F)
        m.add(mat, P, F, None, C, N)
        m.add(mat, P - N * 0.025, F[:, ::-1], None, C * (0.5, 1, 1, 1), -N)
    return m

def whip(lod=0, seed=29, mat='coral'):
    """sea whips: a bunch of long knobbly rods."""
    m = Model(seed); m.tile = 0.4; rng = np.random.default_rng(seed)
    for k in range(16 if not lod else 7):
        a = rng.uniform(0, 6.28); h = rng.uniform(0.8, 1.9); s = rng.uniform(0.15, 0.6)
        base = np.array((math.cos(a) * 0.12, -0.1, math.sin(a) * 0.12))
        path = bez(base, base + (math.cos(a) * s * 0.3, h * 0.65, math.sin(a) * s * 0.3), base + (math.cos(a) * s + 0.15, h, math.sin(a) * s), 8 if not lod else 3)
        r = 0.028 * (1 + 0.25 * (np.arange(len(path)) % 2))
        m.tube(mat, path, r, 5 if not lod else 3, not lod, ao=0.8, b=rng.random())
    return m

def anemone(lod=0, seed=30, mat='coral_pink'):
    m = Model(seed); m.tile = 0.4; rng = np.random.default_rng(seed)
    lathe(m, 'coral', [(0.26, -0.08), (0.2, 0.08), (0.18, 0.2), (0.27, 0.3), (0.22, 0.33), (0.02, 0.3)], 14 if not lod else 7, 0.08, ao=[0.4, 0.6, 0.7, 0.9, 0.7, 0.4])
    n = 58 if not lod else 18
    for k in range(n):
        a = k * 2.399; rr = 0.25 * math.sqrt((k + 0.5) / n)
        base = np.array((math.cos(a) * rr, 0.3, math.sin(a) * rr))
        out = np.array((math.cos(a), 0, math.sin(a)))
        L = rng.uniform(0.18, 0.3)
        mid = base + out * L * (0.25 + rr * 2) + (0, L * 0.8, 0)
        tip = base + out * L * (0.45 + rr * 3) + (0, L * (1.0 - rr * 2.4), 0) + rng.standard_normal(3) * 0.035
        path = bez(base, mid, tip, 4 if not lod else 3)
        t = np.linspace(0, 1, len(path))
        rad = np.linspace(0.017, 0.012, len(path)) * (1 if not lod else 1.7)
        sides = 4 if not lod else 3
        T = norm(np.gradient(path, axis=0))
        rings = []
        for i in range(len(path)):
            x = norm(np.cross(T[i], (0.3, 0, 1))); y = np.cross(T[i], x)
            an = np.arange(sides + 1) / sides * 6.283
            rings.append(path[i] + rad[i] * (np.outer(np.cos(an), x) + np.outer(np.sin(an), y)))
        P = np.concatenate(rings + [path[-1:] + T[-1] * 0.015])
        F = quads_grid(sides + 1, len(path))[:, ::-1]
        last = (len(path) - 1) * (sides + 1)
        F = np.concatenate([F, [[last + i, last + i + 1, len(P) - 1] for i in range(sides)]])
        if np.sum(np.cross(P[F[0, 1]] - P[F[0, 0]], P[F[0, 2]] - P[F[0, 0]]) * (P[F[0, 0]] - path[0])) < 0:
            F = F[:, ::-1]
        C = np.zeros((len(P), 4)); C[:, 2] = 0.5
        tt = np.concatenate([np.repeat(t, sides + 1), [1]])
        C[:, 0] = 0.45 + 0.55 * tt; C[:, 1] = tt; C[:, 3] = 0.35 * smooth(0.7, 1.0, tt)
        m.add(mat, P, F, None, C, smooth=80)
    return m

def urchin(lod=0, seed=31):
    m = Model(seed); m.tile = 0.2; rng = np.random.default_rng(seed)
    c = np.array((0, 0.13, 0))
    V, F = icosphere(3 if not lod else 1)
    ridge = np.abs(np.sin(np.arctan2(V[:, 2], V[:, 0]) * 5)) ** 8 * (1 - np.abs(V[:, 1]))
    C = np.zeros((len(V), 4)); C[:, 0] = 0.7; C[:, 2] = 0.5; C[:, 3] = 0.3 + 0.7 * ridge
    m.add('coral_violet', V * (0.072, 0.058, 0.072) + c, F, None, C, smooth=80)
    n = 130 if not lod else 34
    for k in range(n):
        y = 1 - 2 * (k + 0.5) / n
        if y < -0.65:
            continue
        a = k * 2.399; r = math.sqrt(1 - y * y)
        d = norm(np.array((r * math.cos(a), y, r * math.sin(a))) + rng.standard_normal(3) * 0.12)
        L = rng.uniform(0.07, 0.15) * (1 if k % 3 else 0.5)
        L = min(L, 0.15)
        x = norm(np.cross(d, (0.3, 1, 0.1))); z = np.cross(d, x)
        rad = 0.0055 if not lod else 0.009
        base = c + d * 0.055
        Vs = np.array([base + x * rad, base + (-x * 0.5 + z * 0.87) * rad, base + (-x * 0.5 - z * 0.87) * rad, c + d * (0.065 + L)])
        Fs = np.array(((0, 1, 3), (1, 2, 3), (2, 0, 3)))
        if np.dot(np.cross(Vs[1] - Vs[0], Vs[3] - Vs[0]), Vs[0] - base) < 0:
            Fs = Fs[:, ::-1]
        Cs = np.array(((0.8, 0, 0.5, 0.5),) * 3 + ((1, 1, 0.5, 0.9),))
        m.add('coral_violet', Vs, Fs, None, Cs, smooth=70)
    return m

def starfish(lod=0, seed=32, mat='coral'):
    m = Model(seed); m.tile = 0.3
    na, nr = (60, 8) if not lod else (20, 4)
    a = np.arange(na) / na * 6.2832
    arm = (np.cos(a * 5) * 0.5 + 0.5) ** 2.2
    R = 0.07 + 0.23 * arm
    P = [np.array((0, 0.065, 0))[None]]
    Cs = [np.array(((1, 0, 0.5, 0),))]
    for j in range(1, nr + 1):
        t = j / nr
        rr = R * t
        bend = 0.12 * t * t * np.sin(a * 2.5 + 1)
        x = np.cos(a + bend) * rr; z = np.sin(a + bend) * rr
        y = 0.065 * np.sqrt(np.clip(1 - t ** 2, 0, 1)) * (0.45 + 0.55 * arm ** 0.3) + 0.004 + 0.009 * (((np.arange(na) + j) % 2) == 0) * (t < 0.95)
        P.append(np.stack([x, y, z], 1))
        C = np.zeros((na, 4)); C[:, 0] = 1 - 0.5 * t ** 3; C[:, 2] = 0.5; C[:, 1] = 0.6 * (((np.arange(na) + j) % 3) == 0)
        Cs.append(C)
    P = np.concatenate(P); C = np.concatenate(Cs)
    F = [[0, 1 + (i + 1) % na, 1 + i] for i in range(na)]
    F = np.array(F)
    G = quads_grid(na, nr, closed_u=True) + 1
    G = G[:, ::-1]
    F = np.concatenate([F, G])
    m.add(mat, P, F, None, C, smooth=80)
    return m

def glass_sponge(lod=0, seed=33):
    """deep-water lattice vases, faintly glowing."""
    m = Model(seed); m.tile = 0.4; rng = np.random.default_rng(seed)
    for x, z, h, r, tilt in ((0, 0, 1.3, 0.24, (0.05, 0)), (0.42, 0.15, 0.85, 0.17, (0.3, 0.1)), (-0.3, -0.25, 0.6, 0.13, (-0.2, -0.15))):
        prof = lambda t: r * (0.35 + 0.65 * math.sin(min(t * 1.25, 1.0) * 1.571)) * (1 + 0.15 * t * t)
        def pt(t, a):
            rr = prof(t)
            return np.array((x + tilt[0] * t * t * h + rr * math.cos(a), t * h, z + tilt[1] * t * t * h + rr * math.sin(a)))
        ns = 9 if not lod else 6
        for dr in (-1, 1):
            for k in range(ns):
                path = np.array([pt(t, k / ns * 6.283 + dr * t * 3.0) for t in np.linspace(0, 1, 9 if not lod else 5)])
                m.tube('sponge', path, 0.0085 if not lod else 0.016, 3, False, ao=0.95, a=0.45, b=0.5)
        for t in (np.linspace(0.12, 1.0, 7) if not lod else (0.5, 1.0)):
            path = np.array([pt(t, a) for a in np.linspace(0, 6.283, (ns * 2 if t == 1 else ns) + 1)])
            m.tube('sponge', path, (0.022 if t == 1 else 0.008) if not lod else 0.02, 4 if not lod else 3, False, ao=1, a=0.9 if t == 1 else 0.45, b=0.5)
        lathe(m, 'sponge', [(prof(t) * 0.82, t * h) for t in (0.0, 0.3, 0.6, 0.85)], ns, bend=(tilt[0] * 0.72 * h, tilt[1] * 0.72 * h), origin=(x, 0, z),
              ao=[0.3, 0.4, 0.45, 0.5], a_emit=[0.5, 0.25, 0.1, 0.05])
    m.tube('sponge', [(0, -0.2, 0), (0, 0.12, 0)], (0.14, 0.09), 8, False, ao=0.5)
    return m

def sea_pen(lod=0, seed=34):
    m = Model(seed); m.tile = 0.4; rng = np.random.default_rng(seed)
    for x, z, h, lean in ((0, 0, 1.15, 0.22), (0.4, -0.22, 0.75, -0.15), (-0.32, 0.3, 0.55, 0.12)):
        path = bez((x, -0.15, z), (x, h * 0.7, z), (x + lean, h, z + lean * 0.4), 9 if not lod else 4)
        t = np.linspace(0, 1, len(path))
        m.tube('coral', path, 0.028 * (1 - 0.6 * t) + 0.006, 5 if not lod else 3, False, ao=0.8, a=0.15, b=0.5)
        n = 13 if not lod else 5
        for k in range(n):
            s = 0.28 + 0.72 * k / n
            p = np.array([np.interp(s, t, path[:, c]) for c in range(3)])
            L = 0.24 * math.sin((s - 0.2) / 0.85 * math.pi) + 0.04
            for side in (-1, 1):
                d = np.array((side, 0.55, 0.0))
                q = bez(p, p + d * L * 0.6, p + d * L + (0, L * 0.35, 0.03), 4 if not lod else 2)
                w = np.linspace(0.05, 0.012, len(q)) * (1 if not lod else 2.2)
                C = np.zeros((len(q), 4)); C[:, 0] = 1; C[:, 2] = 0.5; C[:, 3] = np.linspace(0.15, 1.0, len(q))
                ribbon(m, 'coral_teal', q, (0, -0.55 * side, 1), w, 0.1, 0.4, C)
        m.blob('coral_teal', (0.025, 0.04, 0.025), path[-1], sub=1, a=1.0, b=0.5)
    return m

# name: (builder, kwargs)
LIFE = {
    'kelp_a': (lambda l: kelp(101, 30, l)), 'kelp_b': (lambda l: kelp(102, 27, l)), 'kelp_c': (lambda l: kelp(103, 22, l)), 'kelp_d': (lambda l: kelp(104, 15, l)),
    'seagrass': seagrass, 'coral_table': table_coral, 'coral_staghorn': staghorn, 'coral_staghorn_blue': lambda l: staghorn(l, 41, 'coral_violet'),
    'coral_brain': brain, 'coral_fan': fan, 'coral_fan_red': lambda l: fan(l, 44, 'coral'), 'coral_tube': tube_sponge, 'coral_pillar': pillar_coral,
    'coral_plate': plate_coral, 'coral_whip': whip, 'barrel_sponge': barrel_sponge, 'anemone': anemone, 'urchin': urchin, 'starfish': starfish,
    'glass_sponge': glass_sponge, 'sea_pen': sea_pen,
}
