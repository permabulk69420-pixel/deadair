"""Parts builder for props and wreck. A Model is a list of parts grouped by material.
Vertex colour: R = AO, G = growth/wear, B = random per part (kelp: height 0..1), A = emissive."""
import math
import numpy as np
from skimage.measure import marching_cubes
from common import *
from simplify import simplify, compact

def rot(ax, deg):
    a = math.radians(deg); c, s = math.cos(a), math.sin(a); m = np.eye(3)
    i, j = {0: (1, 2), 1: (2, 0), 2: (0, 1)}[ax]
    m[i, i] = c; m[j, j] = c; m[i, j] = -s; m[j, i] = s
    return m

def frame(d, up=(0, 1, 0)):
    """3x3 whose +Y is d."""
    y = norm(np.asarray(d, float)); u = np.array((0, 0, 1.0)) if abs(y[2]) < 0.9 else np.array((1.0, 0, 0))
    x = norm(np.cross(y, u)); z = np.cross(x, y)
    return np.stack([x, y, z], 1)

def tri_area(V, F):
    return np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1) / 2

def quads_grid(nu, nv, closed_u=False):
    """faces for a (nv rows) x (nu cols) vertex grid, index = j*nu+i."""
    iu = np.arange(nu if closed_u else nu - 1); iv = np.arange(nv - 1)
    I, J = np.meshgrid(iu, iv)
    a = J * nu + I; b = J * nu + (I + 1) % nu; c = (J + 1) * nu + (I + 1) % nu; d = (J + 1) * nu + I
    return np.concatenate([np.stack([a, b, c], -1).reshape(-1, 3), np.stack([a, c, d], -1).reshape(-1, 3)])

class Model:
    def __init__(self, seed=1):
        self.parts = []
        self.rng = np.random.default_rng(seed)
        self.tile = 1.0

    def add(self, mat, P, F, UV=None, C=None, N=None, smooth=50.0, ao=1.0, g=0.0, b=None, a=0.0, tile=None, flip=False):
        P = np.asarray(P, float); F = np.asarray(F, np.int64)
        if flip:
            F = F[:, ::-1]
        keep = tri_area(P, F) > 1e-9
        F = F[keep]
        n = len(P)
        if C is None:
            C = np.zeros((n, 4))
            C[:, 0] = ao; C[:, 1] = g; C[:, 2] = self.rng.random() if b is None else b; C[:, 3] = a
        C = np.array(C, float)
        if N is None:
            # split by smoothing angle
            fn = norm(np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]))
            vn = vertex_normals(P, F)
            d = (vn[F] * fn[:, None, :]).sum(-1)
            hard = d < math.cos(math.radians(smooth))
            if hard.any():
                Pn = [P]; Cn = [C]; Nn = [vn]; Un = [UV] if UV is not None else None
                F2 = F.copy(); cur = n
                for k in range(3):
                    idx = np.nonzero(hard[:, k])[0]
                    src = F[idx, k]
                    Pn.append(P[src]); Cn.append(C[src]); Nn.append(fn[idx])
                    if Un:
                        Un.append(UV[src])
                    F2[idx, k] = cur + np.arange(len(idx)); cur += len(idx)
                P = np.concatenate(Pn); C = np.concatenate(Cn); N = np.concatenate(Nn); F = F2
                if Un:
                    UV = np.concatenate(Un)
            else:
                N = vn
        if UV is None:
            vi, F, UV = box_uv(P, F, N, tile or self.tile)
            P, N, C = P[vi], N[vi], C[vi]
        used, inv = np.unique(F, return_inverse=True)
        self.parts.append(dict(mat=mat, P=P[used], N=N[used], UV=np.asarray(UV)[used], C=C[used], F=inv.reshape(-1, 3)))

    def extend(self, other, R=np.eye(3), t=(0, 0, 0), s=1.0):
        for p in other.parts:
            q = dict(p)
            q['P'] = (p['P'] * s) @ R.T + np.asarray(t, float)
            q['N'] = p['N'] @ R.T
            q['C'] = p['C'].copy()
            self.parts.append(q)

    def merged(self):
        by = {}
        for p in self.parts:
            by.setdefault(p['mat'], []).append(p)
        out = []
        for mat, ps in by.items():
            off = 0; F = []
            for p in ps:
                F.append(p['F'] + off); off += len(p['P'])
            out.append(dict(mat=mat, F=np.concatenate(F), **{k: np.concatenate([p[k] for p in ps]) for k in ('P', 'N', 'UV', 'C')}))
        return out

    def tris(self):
        return sum(len(p['F']) for p in self.parts)

    def verts(self):
        return np.concatenate([p['P'] for p in self.parts])

    def bake_ao(self, strength=0.75, rays=20, dist=None, floor=True):
        """cheap voxel AO over the whole model, multiplied into R."""
        V = self.verts(); ext = V.max(0) - V.min(0)
        vox = max(ext.max() / 110, 0.02)
        lo = V.min(0) - vox * 6
        dims = np.ceil((ext + vox * 12) / vox).astype(int)
        occ = np.zeros(dims, bool)
        for p in self.parts:
            P, F = p['P'], p['F']
            area = tri_area(P, F)
            n = np.clip((area / (vox * vox) * 3).astype(int) + 1, 1, 3000)
            idx = np.repeat(np.arange(len(F)), n)
            r1 = np.sqrt(self.rng.random(len(idx))); r2 = self.rng.random(len(idx))
            Q = P[F[idx, 0]] * (1 - r1)[:, None] + P[F[idx, 1]] * (r1 * (1 - r2))[:, None] + P[F[idx, 2]] * (r1 * r2)[:, None]
            ijk = ((Q - lo) / vox).astype(int)
            occ[tuple(ijk.T)] = True
        dirs = self.rng.standard_normal((rays, 3)); dirs = norm(dirs)
        if dist is None:
            dist = max(ext.max() * 0.18, 0.3)
        steps = np.linspace(2.0 * vox, max(dist, 4 * vox), 6)
        for p in self.parts:
            P, N = p['P'], p['N']
            hits = np.zeros(len(P)); tot = np.zeros(len(P))
            for d in dirs:
                w = np.abs(N @ d)
                D = np.where((N @ d)[:, None] >= 0, d, -d)
                h = np.zeros(len(P))
                for si, st in enumerate(steps):
                    ijk = ((P + N * vox * 1.4 + D * st - lo) / vox).astype(int)
                    ijk = np.clip(ijk, 0, dims - 1)
                    h = np.maximum(h, occ[tuple(ijk.T)] * (1 - si / 7))
                    if floor:
                        h = np.maximum(h, ((P[:, 1] + D[:, 1] * st) < -0.05) * (1 - si / 7))
                hits += h * w; tot += w
            ao = 1 - strength * hits / (tot + 1e-9)
            p['C'][:, 0] *= np.clip(ao * 1.1, 0.1, 1)

    # -------- primitives
    def tube(self, mat, path, radius, sides=8, cap=True, uvscale=None, closed=False, **kw):
        path = np.asarray(path, float); n = len(path)
        r = np.broadcast_to(np.asarray(radius, float), (n,))
        T = np.gradient(path, axis=0); T = norm(T)
        x = frame(T[0])[:, 0]
        rings = []
        for i in range(n):
            x = x - T[i] * (x @ T[i]); x = norm(x); y = np.cross(T[i], x)
            a = np.arange(sides + 1) / sides * 2 * math.pi
            rings.append(path[i] + r[i] * (np.outer(np.cos(a), x) + np.outer(np.sin(a), y)))
        P = np.concatenate(rings)
        L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
        tile = self.tile
        circ = max(1, round(2 * math.pi * r.max() / tile))
        U = np.arange(sides + 1) / sides * circ
        UV = np.stack([np.tile(U, n), np.repeat(L / tile, sides + 1)], 1)
        N = np.concatenate([norm(rings[i] - path[i]) for i in range(n)])
        F = quads_grid(sides + 1, n)
        C = np.zeros((len(P), 4)); C[:, 0] = kw.get('ao', 1.0); C[:, 1] = kw.get('g', 0.0)
        C[:, 2] = self.rng.random() if kw.get('b') is None else kw['b']; C[:, 3] = kw.get('a', 0.0)
        # outward winding
        fn = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
        if np.sum(fn * N[F[:, 0]]) < 0:
            F = F[:, ::-1]
        self.add(mat, P, F, UV, C, N)
        if cap:
            for i, s in ((0, -1), (n - 1, 1)):
                if r[i] > 1e-3:
                    ring = rings[i][:sides]
                    Pc = np.concatenate([ring, [path[i] + T[i] * s * r[i] * 0.35]])
                    Fc = np.array([[k, (k + 1) % sides, sides] for k in range(sides)])
                    if np.dot(np.cross(Pc[1] - Pc[0], Pc[sides] - Pc[0]), T[i] * s) < 0:
                        Fc = Fc[:, ::-1]
                    Cc = np.repeat(C[:1], len(Pc), 0)
                    self.add(mat, Pc, Fc, None, Cc, tile=tile)

    def box(self, mat, size, t=(0, 0, 0), R=np.eye(3), bev=0.0, **kw):
        sx, sy, sz = np.asarray(size, float) / 2
        b = min(bev, sx * 0.45, sy * 0.45, sz * 0.45)
        from scipy.spatial import ConvexHull
        pts = []
        for x in (-1, 1):
            for y in (-1, 1):
                for z in (-1, 1):
                    if b > 0:
                        pts += [(x * sx, y * (sy - b), z * (sz - b)), (x * (sx - b), y * sy, z * (sz - b)), (x * (sx - b), y * (sy - b), z * sz)]
                    else:
                        pts.append((x * sx, y * sy, z * sz))
        P = np.array(pts)
        h = ConvexHull(P)
        F = h.simplices.copy()
        c = P.mean(0)
        fn = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
        bad = (fn * (P[F].mean(1) - c)).sum(1) < 0
        F[bad] = F[bad][:, ::-1]
        kw.setdefault('smooth', 30)
        self.add(mat, P @ R.T + np.asarray(t, float), F, **kw)

    def blob(self, mat, radii, t=(0, 0, 0), R=np.eye(3), sub=2, noise=0.0, freq=1.0, seed=3, **kw):
        V, F = icosphere(sub)
        if noise:
            V = V * (1 + noise * fbm3(V[:, 0] + seed, V[:, 1], V[:, 2], freq, 3)[:, None])
        kw.setdefault('smooth', 80)
        self.add(mat, (V * np.asarray(radii, float)) @ R.T + np.asarray(t, float), F, **kw)

def icosphere(sub):
    t = (1 + 5 ** 0.5) / 2
    V = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    F = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8),
         (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    V = [np.array(v, float) / np.linalg.norm(v) for v in V]
    for _ in range(sub):
        mid = {}; F2 = []
        def m(a, b):
            k = (min(a, b), max(a, b))
            if k not in mid:
                mid[k] = len(V); v = V[a] + V[b]; V.append(v / np.linalg.norm(v))
            return mid[k]
        for a, b, c in F:
            ab, bc, ca = m(a, b), m(b, c), m(c, a)
            F2 += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        F = F2
    return np.array(V), np.array(F)

def sdf_mesh(fn, lo, hi, cell, target):
    """fn(P)-> negative inside. Returns (V, F) outward."""
    xs, ys, zs = [np.arange(lo[k], hi[k] + cell, cell) for k in range(3)]
    X, Y, Z = np.meshgrid(xs, ys, zs, indexing='ij')
    D = fn(np.stack([X.ravel(), Y.ravel(), Z.ravel()], 1)).reshape(X.shape)
    for ax in range(3):
        s = [slice(None)] * 3
        for e in (0, -1):
            s[ax] = e; D[tuple(s)] = np.maximum(D[tuple(s)], cell)
    V, F, _, _ = marching_cubes(D.astype(np.float32), 0.0, spacing=(cell,) * 3, allow_degenerate=False)
    V = V.astype(float) + np.array((xs[0], ys[0], zs[0]))
    q = np.round(V * 2000).astype(np.int64)
    _, first, inv = np.unique(q, axis=0, return_index=True, return_inverse=True)
    V = V[first]; F = inv.ravel()[F]
    V, F = compact(V, F)
    fnn = norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]))
    c = V[F].mean(1)
    if np.median(fn(c + fnn * cell * 0.2) - fn(c - fnn * cell * 0.2)) < 0:
        F = F[:, ::-1]
    # keep the big pieces only
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]]])
    _, lab = connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(len(V), len(V))), directed=False)
    n = np.bincount(lab)
    V, F = compact(V, F[(n > 0.15 * n.max())[lab[F[:, 0]]]])
    return simplify(V, F, target)
