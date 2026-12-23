"""Boulders, stacks, arches: SDF -> marching cubes -> QEM."""
import math
import numpy as np
from common import *
from meshlib import *

def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)

def chunk_sdf(P, c, radii, seed, planes=14, R=np.eye(3)):
    """fractured block: ellipsoid cut by random planes."""
    rng = np.random.default_rng(seed)
    q = ((P - c) @ R) / radii
    m = min(radii)
    d = (np.linalg.norm(q, axis=1) - 1.0) * m
    for i in range(planes):
        n = norm(rng.standard_normal(3)); o = 0.62 + 0.3 * rng.random()
        d = -smin(-d, -((q @ n) - o) * m, 0.08 * m)
    return d

def rough(P, d, seed, amp, strata=0.14, scale=1.0):
    x, y, z = (P / scale).T
    d = d + amp * fbm3(x + seed * 3.1, y, z, 0.75, 4, 0.55, seed)
    d = d + amp * 0.5 * np.clip(fbm3(x, y * 2, z, 0.9, 3, 0.5, seed + 3, True) - 0.55, 0, 1) * 1.8
    wy = y + 0.12 * x + 0.5 * fbm3(x, y, z, 0.3, 2, 0.5, seed + 5)
    t = wy * 1.5 - np.floor(wy * 1.5)
    d = d + strata * (np.exp(-((t - 0.5) / 0.13) ** 2) - 0.25) * scale
    return d

def finish(m, V, F, seed, top_growth=1.0, mat='rock', sink=0.0):
    N = vertex_normals(V, F)
    g = np.clip((N[:, 1] - 0.15) * 1.4, 0, 1) * np.clip(fbm3(V[:, 0], V[:, 1], V[:, 2], 0.55, 4, 0.6, seed + 9) * 2.2 + 0.45, 0, 1) * top_growth
    C = np.zeros((len(V), 4)); C[:, 0] = 1; C[:, 1] = g; C[:, 2] = np.random.default_rng(seed).random()
    # crease AO from curvature
    lap = np.zeros_like(V); cnt = np.zeros(len(V))
    for i, j in ((0, 1), (1, 2), (2, 0)):
        np.add.at(lap, F[:, i], V[F[:, j]] - V[F[:, i]]); np.add.at(cnt, F[:, i], 1)
        np.add.at(lap, F[:, j], V[F[:, i]] - V[F[:, j]]); np.add.at(cnt, F[:, j], 1)
    cav = (lap * N).sum(1) / (cnt + 1e-9)
    el = np.sqrt(tri_area(V, F).mean() * 2.3)
    C[:, 0] = np.clip(1 - 1.7 * cav / el, 0.45, 1)
    m.add(mat, V, F, None, C, smooth=55, tile=2.5)

ROCKS = {
    'boulder_a': dict(seed=1, blobs=[((0, 0.9, 0), (1.7, 1.25, 1.4))], tris=800),
    'boulder_b': dict(seed=2, blobs=[((0, 0.7, 0), (2.2, 1.0, 1.5)), ((1.2, 0.5, 0.6), (1.0, 0.8, 1.0))], tris=900),
    'boulder_c': dict(seed=3, blobs=[((0, 1.6, 0), (2.4, 2.1, 2.2)), ((-1.8, 0.5, 0.8), (1.3, 1.0, 1.1)), ((1.9, 0.3, -0.9), (0.9, 0.7, 0.9))], tris=1400),
    'boulder_d': dict(seed=4, blobs=[((0, 0.35, 0), (0.85, 0.55, 0.7)), ((0.8, 0.2, 0.4), (0.45, 0.35, 0.45))], tris=360),
    'slab': dict(seed=5, blobs=[((0, 0.35, 0), (3.2, 0.6, 2.2)), ((0.5, 0.9, -0.2), (2.2, 0.42, 1.6))], tris=900),
    'stack_a': dict(seed=6, blobs=[((0, 1.0, 0), (2.6, 2.0, 2.4)), ((0.6, 3.0, 0.2), (1.7, 1.8, 1.5)), ((0.0, 4.8, -0.4), (1.35, 1.7, 1.3)),
                                   ((0.5, 6.5, 0), (1.9, 1.0, 1.7)), ((-1.3, 2.0, 0.8), (1.2, 2.0, 1.1))], tris=2000, strata=0.1, k=0.75),
    'stack_b': dict(seed=7, blobs=[((0, 1.2, 0), (2.2, 2.3, 1.9)), ((-0.6, 3.8, 0.3), (1.4, 2.4, 1.3)), ((-0.1, 6.0, 0.1), (1.15, 2.0, 1.0)),
                                   ((0.5, 8.0, -0.1), (0.85, 1.6, 0.8)), ((2.1, 1.0, 0.5), (1.1, 2.6, 0.9))], tris=2000, strata=0.1, k=0.7),
    'spire': dict(seed=8, blobs=[((0, 1.5, 0), (2.8, 2.8, 2.6)), ((0.4, 4.6, 0), (1.7, 3.3, 1.5)), ((0.1, 7.8, 0.3), (1.05, 3.0, 1.0)),
                                 ((0.8, 10.4, 0.1), (0.5, 1.9, 0.5)), ((-1.5, 3.0, -0.6), (0.9, 2.8, 0.8))], tris=1900, strata=0.09, k=0.8),
}

def rock(name, lod=0):
    cfg = ROCKS[name]; seed = cfg['seed']
    lo = np.min([np.array(c) - np.array(r) for c, r in cfg['blobs']], 0) - 0.7
    hi = np.max([np.array(c) + np.array(r) for c, r in cfg['blobs']], 0) + 0.7
    lo[1] = max(lo[1], -0.8)
    size = min(np.prod(hi - lo) ** (1 / 3), 8)
    def f(P):
        d = None
        for i, (c, r) in enumerate(cfg['blobs']):
            e = chunk_sdf(P, np.array(c), np.array(r), seed * 31 + i, R=rot(1, seed * 47 + i * 81) @ rot(2, (seed * 13 + i * 29) % 24 - 12))
            d = e if d is None else smin(d, e, cfg.get('k', 0.25))
        d = rough(P, d, seed, 0.09 * size ** 0.6, cfg.get('strata', 0.09), 0.5 if size < 2.5 else 1.0)
        return np.maximum(d, -(P[:, 1] + 0.5))
    V, F = sdf_mesh(f, lo, hi, size / 48, cfg['tris'])
    if lod:
        V, F = simplify(V, F, int(cfg['tris'] * 0.2))
    m = Model(seed); finish(m, V, F, seed)
    return m

# arches: path of control points (x, y, radius) in the XY plane; drive through along Z
ARCHES = {
    'arch_a': dict(seed=11, path=[(-9.0, -1.5, 3.6), (-8.0, 3.0, 2.3), (-6.8, 8.0, 1.7), (-3.0, 11.0, 1.4), (1.5, 11.6, 1.25), (5.0, 10.2, 1.5), (7.0, 6.5, 1.8), (7.8, 2.0, 2.2), (8.8, -1.5, 3.4)], tris=5200, depth=1.2),
    'arch_b': dict(seed=12, path=[(-10.0, -1.5, 4.2), (-9.0, 4.0, 3.0), (-7.6, 9.5, 2.3), (-4.0, 13.5, 1.8), (1.0, 14.5, 1.6), (6.0, 12.6, 2.0), (8.2, 8.0, 2.2), (8.3, 3.0, 2.4), (9.8, -1.5, 3.8)], tris=6200, depth=1.45),
}

def arch(name, lod=0):
    cfg = ARCHES[name]; seed = cfg['seed']
    pts = np.array(cfg['path'], float)
    t = np.linspace(0, len(pts) - 1, 60)
    path = np.stack([np.interp(t, np.arange(len(pts)), pts[:, k]) for k in range(3)], 1)
    dz = cfg['depth']
    def f(P):
        Q = P.copy(); Q[:, 2] = Q[:, 2] / dz + 0.9 * fbm3(P[:, 0], P[:, 1], P[:, 2], 0.16, 2, 0.5, seed)
        d = np.full(len(P), 1e9)
        for (x, y, r) in path:
            d = smin(d, np.sqrt((Q[:, 0] - x) ** 2 + (Q[:, 1] - y) ** 2 + Q[:, 2] ** 2) - r, 0.35)
        rng = np.random.default_rng(seed)
        for i in range(12):        # knobs and broken blocks on the limbs
            x, y, r = path[rng.integers(len(path))]
            off = norm(rng.standard_normal(3))
            if y < 9:
                off[0] = abs(off[0]) * np.sign(x)
            else:
                off[1] = abs(off[1])
            c = np.array((x, y, 0.0)) + off * r * 0.8 * np.array((1, 1, dz))
            d = smin(d, chunk_sdf(P, c, np.array((1.0, 0.8, 1.0)) * r * (0.45 + 0.3 * rng.random()), seed * 7 + i), 0.6)
        d = rough(P, d, seed, 0.55, 0.11, 1.0)
        return np.maximum(d, -(P[:, 1] + 1.5))
    V, F = sdf_mesh(f, (-15, -2.5, -7.5), (15, 18.5, 7.5), 0.3, cfg['tris'])
    if lod:
        V, F = simplify(V, F, int(cfg['tris'] * 0.2))
    m = Model(seed); finish(m, V, F, seed)
    return m, path
