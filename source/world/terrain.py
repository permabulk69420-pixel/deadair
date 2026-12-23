"""Terrain: 3D density (height grid + sideways strata displacement) -> marching cubes per chunk -> QEM.
Chunk borders are locked marching-cubes vertices computed from the same samples, so any LOD mix is watertight.
  python3 terrain.py            build missing chunks into cache/, then assemble
  python3 terrain.py --force    rebuild all"""
import os, sys, json, math
import numpy as np
from numba import njit
from skimage.measure import marching_cubes
from common import *
from common import _h
import layout as L
from simplify import simplify, compact

CH = 40.0
NX, NZ = 10, 15
CELL = 40.0 / 44.0

@njit(cache=True)
def _sm(a, b, x):
    t = min(max((x - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)

@njit(cache=True)
def _bil(A, x, z):
    u = (x - (L.X0 - L.PAD)) / L.RES; v = (L.Z0 + L.PAD - z) / L.RES
    u = min(max(u, 0.0), A.shape[1] - 1.001); v = min(max(v, 0.0), A.shape[0] - 1.001)
    i = int(u); j = int(v); fu = u - i; fv = v - j
    return (A[j, i] * (1 - fu) + A[j, i + 1] * fu) * (1 - fv) + (A[j + 1, i] * (1 - fu) + A[j + 1, i + 1] * fu) * fv

@njit(cache=True)
def density(P, H, G, W, R):
    """negative = water, positive = rock"""
    out = np.empty(P.shape[0])
    for n in range(P.shape[0]):
        x = P[n, 0]; y = P[n, 1]; z = P[n, 2]
        h = _bil(H, x, z); g = _bil(G, x, z); w = _bil(W, x, z); r = _bil(R, x, z)
        f = (h - y) / math.sqrt(1 + g * g)
        if abs(f) < 7.0 and (w > 0.001 or r > 0.05):
            # strata: tilted, warped beds, each proud or recessed
            wy = y + 0.07 * x + 0.035 * z + 1.6 * vnoise1(x * 0.07, y * 0.03, z * 0.07, 5)
            t = wy / 1.9 + 0.35 * vnoise1(wy * 0.21, 3.3, 0.5, 6)
            k = math.floor(t); ft = t - k
            a = vnoise1(k * 7.31, 0.5, 0.5, 9); b = vnoise1((k + 1) * 7.31, 0.5, 0.5, 9)
            bed = a + (b - a) * _sm(0.82, 1.0, ft) - 0.5 * _sm(0.12, 0.0, ft) 
            # vertical joints: columns of blocks
            jx = x + 2.0 * vnoise1(x * 0.11, y * 0.11, z * 0.11, 7)
            jz = z + 2.0 * vnoise1(x * 0.11, y * 0.11, z * 0.11, 8)
            j1 = abs(vnoise1(jx * 0.23, y * 0.035, jz * 0.23, 21))
            joint = -_sm(0.13, 0.0, j1)
            blk = vnoise1(jx * 0.3, k * 3.7, jz * 0.3, 22)
            det = vnoise1(x * 0.55, y * 0.8, z * 0.55, 23) * 0.6 + vnoise1(x * 1.3, y * 1.7, z * 1.3, 24) * 0.3
            disp = w * (1.35 * bed + 0.65 * joint + 0.3 * blk) + max(w, 0.45 * r) * det * 0.6
            f += disp
        pd = math.hypot(x + 11.0, z + 99.5)
        if pd < 7.0 and abs(f) < 4.0:
            f += (vnoise1(x * 1.1, y * 1.1, z * 1.1, 31) * 0.45 - abs(vnoise1(x * 0.6, y * 1.6, z * 0.6, 32)) * 0.5 + 0.15) * _sm(7.0, 3.0, pd)
        out[n] = f
    return out

from common import vnoise1

@njit(cache=True)
def beds(P):
    out = np.empty(P.shape[0])
    for n in range(P.shape[0]):
        x = P[n, 0]; y = P[n, 1]; z = P[n, 2]
        wy = y + 0.07 * x + 0.035 * z + 1.6 * vnoise1(x * 0.07, y * 0.03, z * 0.07, 5)
        t = wy / 1.9 + 0.35 * vnoise1(wy * 0.21, 3.3, 0.5, 6)
        k = math.floor(t); ft = t - k
        a = vnoise1(k * 7.31, 0.5, 0.5, 9); b = vnoise1((k + 1) * 7.31, 0.5, 0.5, 9)
        out[n] = a + (b - a) * _sm(0.82, 1.0, ft) - 0.5 * _sm(0.12, 0.0, ft)
    return out

def fields():
    g = L.grid()
    return g['H'].astype(np.float64), g['G'].astype(np.float64), g['W'].astype(np.float64), g['R'].astype(np.float64)

def dens(P, F):
    return density(np.ascontiguousarray(P, np.float64), *F)

def bounds(ix, iz):
    x0 = -200 + ix * CH; z1 = 60 - iz * CH          # z1 = near edge
    return x0, x0 + CH, max(z1 - CH, -520.0), z1

def mc_chunk(ix, iz, F, cell=CELL):
    x0, x1, z0, z1 = bounds(ix, iz)
    i0 = round((x0 + 200) / cell); i1 = round((x1 + 200) / cell)
    k0 = round((z0 + 520) / cell); k1 = round((z1 + 520) / cell)
    xs = -200 + np.arange(i0, i1 + 1) * cell; zs = -520 + np.arange(k0, k1 + 1) * cell
    px, pz = np.meshgrid(np.arange(x0 - 1, x1 + 1.01, 0.5), np.arange(z0 - 1, z1 + 1.01, 0.5))
    hh = L.height(px, pz)
    j0 = math.floor((hh.min() - 5) / cell); j1 = math.ceil((hh.max() + 5) / cell)
    ys = np.arange(j0, j1 + 1) * cell
    X, Y, Z = np.meshgrid(xs, ys, zs, indexing='ij')
    V = dens(np.stack([X.ravel(), Y.ravel(), Z.ravel()], 1), F).reshape(X.shape)
    V[:, 0, :] = np.maximum(V[:, 0, :], 0.01); V[:, -1, :] = np.minimum(V[:, -1, :], -0.01)
    v, f, _, _ = marching_cubes(V.astype(np.float32), 0.0, allow_degenerate=False)
    # snap to lattice exactly so neighbouring chunks agree bit for bit
    idx = v.astype(np.float64) + (i0, j0, k0)
    idx = np.round(idx * 4096) / 4096
    P = np.stack([-200 + idx[:, 0] * cell, idx[:, 1] * cell, -520 + idx[:, 2] * cell], 1)
    # weld
    q = np.round(P * 2000).astype(np.int64)
    _, first, inv = np.unique(q, axis=0, return_index=True, return_inverse=True)
    P = P[first]; f = inv.ravel()[f]
    P, f = compact(P, f)
    # orientation: normal must point into the water
    c = P[f].mean(1); fn = norm(np.cross(P[f[:, 1]] - P[f[:, 0]], P[f[:, 2]] - P[f[:, 0]]))
    probe = dens(c + fn * 0.15, F) - dens(c - fn * 0.15, F)
    if np.median(probe) > 0:
        f = f[:, ::-1]
    return P, f

def drop_small(P, f, border):
    """remove floating bits that don't reach the chunk border and are small."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]]])
    A = coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(len(P), len(P)))
    _, lab = connected_components(A, directed=False)
    n = np.bincount(lab)
    onb = np.bincount(lab, weights=border.astype(float)) > 0
    keep = onb | (n > 0.3 * n.max())
    return compact(P, f[keep[lab[f[:, 0]]]])

def border_mask(P, ix, iz):
    x0, x1, z0, z1 = bounds(ix, iz)
    e = 1e-3
    return (np.abs(P[:, 0] - x0) < e) | (np.abs(P[:, 0] - x1) < e) | (np.abs(P[:, 2] - z0) < e) | (np.abs(P[:, 2] - z1) < e)

def gradient_normals(P, F, eps=0.45):
    g = np.stack([dens(P + d, F) - dens(P - d, F) for d in np.eye(3) * eps], 1)
    return -norm(g)

def attributes(P, N, F):
    n = len(P)
    occ = np.zeros(n); wsum = 0
    for t, w in ((0.5, 0.9), (1.3, 1.0), (3.0, 0.9), (7.0, 0.55)):
        s = -dens(P + N * t, F)           # distance to surface out in the water (approx)
        occ += w * np.clip(1 - s / t, 0, 1); wsum += w
    ao = np.clip(1 - 1.25 * occ / wsum, 0, 1)
    ao = 0.12 + 0.88 * ao ** 0.9
    r = L.sample('R', P[:, 0], P[:, 2]); liv = L.sample('L', P[:, 0], P[:, 2])
    up = N[:, 1]
    jitter = fbm3(P[:, 0], P[:, 1], P[:, 2], 1 / 2.7, 3, 0.55, 80)
    rock = np.clip(np.maximum(r + 0.5 * jitter * (r > 0.05), smooth(0.86, 0.62, up + 0.08 * jitter)), 0, 1)
    # sand settles on flat ledges
    wall = L.sample('W', P[:, 0], P[:, 2])
    rock = np.where((up > 0.9 + 0.05 * jitter) & (wall > 0.1), rock * 0.35, rock)
    sand = 1 - rock
    living = np.clip(liv * (0.55 + 0.45 * smooth(-0.1, 0.6, up)) + 0.25 * jitter * liv, 0, 1) * smooth(0.15, 0.55, rock + 0.3 * liv)
    for (cx, cz, hd, hl) in ((L.STERN[0], L.STERN[1], L.STERN[2], 23.0), (L.BOWP[0], L.BOWP[1], L.BOWP[2], 19.0)):
        a = math.radians(hd); fx, fz = math.sin(a), -math.cos(a)
        dd = L.seg_dist(P[:, 0], P[:, 2], cx - fx * hl, cz - fz * hl, cx + fx * hl, cz + fz * hl)[0]
        k = 1 - smooth(5.0, 8.5, dd)
        ao = ao * (1 - 0.72 * k); sand = sand * (1 - 0.85 * k)
    # recessed beds read darker, proud ones paler: keeps the strata legible after decimation
    bed = beds(np.ascontiguousarray(P, np.float64))
    ao = np.clip(ao * (1 + wall * np.clip(0.55 * bed - 0.08, -0.34, 0.12)), 0.08, 1)
    C = np.stack([ao, sand, living, np.ones(n)], 1)
    return C

def chunk(ix, iz, F, force=False):
    path = os.path.join(CACHE, f'chunk_{ix}_{iz}.npz')
    if os.path.exists(path) and not force:
        return
    P, f = mc_chunk(ix, iz, F)
    P, f = drop_small(P, f, border_mask(P, ix, iz))
    fa = np.linalg.norm(np.cross(P[f[:, 1]] - P[f[:, 0]], P[f[:, 2]] - P[f[:, 0]]), axis=1).sum() / 2
    rough = L.sample('R', P[:, 0], P[:, 2]).mean()
    target = int(np.clip(fa * (0.9 + 1.0 * rough), 1900, 5200))
    x0, x1, z0, z1 = bounds(ix, iz)
    if ix in (0, NX - 1):
        target = int(target * 0.7)
    lock = border_mask(P, ix, iz)
    P0, f0 = simplify(P, f, target, lock)
    lock0 = border_mask(P0, ix, iz)
    P1, f1 = simplify(P0, f0, int(len(f0) * 0.2), lock0)
    out = {}
    for k, (p, t) in enumerate(((P0, f0), (P1, f1))):
        N = gradient_normals(p, F)
        # where the gradient disagrees badly with the faces (thin features) use the faces
        vn = vertex_normals(p, t)
        bad = ((N * vn).sum(1) < 0.3) & ~border_mask(p, ix, iz)
        N[bad] = vn[bad]
        out.update({f'P{k}': p, f'F{k}': t, f'N{k}': N, f'C{k}': attributes(p, N, F)})
    np.savez_compressed(path, **out)
    print('chunk', ix, iz, len(f), '->', len(f0), len(f1), flush=True)

def assemble():
    g = GLB()
    stats = []
    for iz in range(NZ):
        for ix in range(NX):
            d = np.load(os.path.join(CACHE, f'chunk_{ix}_{iz}.npz'))
            for k, suf in ((0, ''), (1, '_lod1')):
                P, f, N, C = d[f'P{k}'], d[f'F{k}'], d[f'N{k}'], d[f'C{k}']
                vi, f2, uv = box_uv(P, f, N, 4.0)
                g.add(f'terrain_{ix}_{iz}{suf}', [dict(mat='rock', P=P[vi], N=N[vi], UV=uv, C=C[vi], F=f2)])
                stats.append(len(f))
    g.save(os.path.join(OUT, 'terrain.glb'))
    print('terrain.glb', os.path.getsize(os.path.join(OUT, 'terrain.glb')) / 1e6, 'MB, tris', sum(stats[0::2]), sum(stats[1::2]), 'max', max(stats[0::2]))

@njit(cache=True)
def _raster(V, F, H, x0, z0):
    for t in range(F.shape[0]):
        a = V[F[t, 0]]; b = V[F[t, 1]]; c = V[F[t, 2]]
        ax = a[0] - x0; az = z0 - a[2]; bx = b[0] - x0; bz = z0 - b[2]; cx = c[0] - x0; cz = z0 - c[2]
        d = (bz - cz) * (ax - cx) + (cx - bx) * (az - cz)
        if abs(d) < 1e-9:
            continue
        for j in range(max(int(math.ceil(min(az, bz, cz) - 1e-6)), 0), min(int(math.floor(max(az, bz, cz) + 1e-6)), H.shape[0] - 1) + 1):
            for i in range(max(int(math.ceil(min(ax, bx, cx) - 1e-6)), 0), min(int(math.floor(max(ax, bx, cx) + 1e-6)), H.shape[1] - 1) + 1):
                l0 = ((bz - cz) * (i - cx) + (cx - bx) * (j - cz)) / d
                l1 = ((cz - az) * (i - cx) + (ax - cx) * (j - cz)) / d
                l2 = 1 - l0 - l1
                if l0 >= -1e-6 and l1 >= -1e-6 and l2 >= -1e-6:
                    y = l0 * a[1] + l1 * b[1] + l2 * c[1]
                    if y > H[j, i]:
                        H[j, i] = y

def heightfile():
    H = np.full((581, 401), -1e9)
    for iz in range(NZ):
        for ix in range(NX):
            d = np.load(os.path.join(CACHE, f'chunk_{ix}_{iz}.npz'))
            _raster(d['P0'], d['F0'], H, -200.0, 60.0)
    holes = H < -1e8
    if holes.any():
        x, z = np.meshgrid(np.arange(-200, 201), np.arange(60, -521, -1))
        H[holes] = L.height(x[holes], z[holes])
    H.astype('<f4').tofile(os.path.join(OUT, 'height.bin'))
    json.dump({'origin': [-200.0, 60.0], 'size': [401, 581], 'cell': 1.0, 'x_step': 1.0, 'z_step': -1.0, 'format': 'float32le',
               'index': 'h[iz*401+ix], x = -200+ix, z = 60-iz; bilinear'}, open(os.path.join(OUT, 'height.json'), 'w'), indent=1)
    print('height.bin holes', int(holes.sum()), 'range', H.min(), H.max())

def main(force=False, only=None):
    F = fields()
    for iz in range(NZ):
        for ix in range(NX):
            if only is None or (ix, iz) in only:
                chunk(ix, iz, F, force)
    assemble(); heightfile()

if __name__ == '__main__':
    main('--force' in sys.argv)
