"""Shared language of the made-by-nobody things: curved facets with knife edges, nested breaks,
and hair-thin lit seams that run in 3 : 5 : 8 and jog at right angles."""
import math
import numpy as np
from kit import T, norm

class Shard:
    """A curved spine carrying an n-sided section of circular arcs. P(s, u): s in [0,1] along, u in [0,n) around."""
    def __init__(self, spine, radius, twist=lambda s: 0.0, n=3, bulge=1.6, up=(0, 1.0, 0)):
        self.spine, self.radius, self.twist, self.n, self.bulge = spine, radius, twist, n, bulge
        self.up = np.asarray(up, float)

    def frame(self, s):
        o = np.asarray(self.spine(s), float)
        t = norm(np.asarray(self.spine(min(1, s + 1e-4)), float) - np.asarray(self.spine(max(0, s - 1e-4)), float))
        a = norm(np.cross(self.up, t)); c = np.cross(t, a)
        return o, a, c, t

    def section(self, s, u):
        n = self.n
        k = math.floor(u) % n; f = u - math.floor(u)
        r = self.radius(s); tw = self.twist(s)
        a0 = tw + 2 * math.pi * k / n; a1 = tw + 2 * math.pi * (k + 1) / n
        p = np.array((math.cos(a0), math.sin(a0))) * r; q = np.array((math.cos(a1), math.sin(a1))) * r
        mid = (p + q) / 2; half = np.linalg.norm(q - p) / 2
        if half < 1e-9:
            return mid
        out = norm(mid); R = half * self.bulge
        cen = mid - out * math.sqrt(max(R * R - half * half, 0))
        b0 = math.atan2(p[1] - cen[1], p[0] - cen[0]); b1 = math.atan2(q[1] - cen[1], q[0] - cen[0])
        d = (b1 - b0 + math.pi) % (2 * math.pi) - math.pi
        x = b0 + d * f
        return cen + R * np.array((math.cos(x), math.sin(x)))

    def P(self, s, u):
        o, a, c, t = self.frame(s)
        q = self.section(s, u)
        return o + a * q[0] + c * q[1]

    def outward(self, p, s):
        return p - np.asarray(self.spine(s), float)

def _quadgrid(b, mat, pts, hint, smooth, wear):
    """pts (nv,nu,3); hint(j,i) -> rough outward direction."""
    nv, nu, _ = pts.shape
    V = pts.reshape(-1, 3); F = []
    for j in range(nv - 1):
        for i in range(nu - 1):
            f = [j * nu + i, j * nu + i + 1, (j + 1) * nu + i + 1, (j + 1) * nu + i]
            p = V[f]
            nr = np.cross(p, np.roll(p, -1, axis=0)).sum(axis=0)
            if np.linalg.norm(nr) < 1e-12:
                continue
            if np.dot(nr, hint(j, i)) < 0:
                f = f[::-1]
            F.append(f)
    W = np.zeros((nv, nu))
    W[:, 0] = W[:, -1] = wear; W[0, :] = W[-1, :] = wear
    b.poly(mat, V, F, smooth=smooth, wear=W.ravel())

def skin(b, sh, ns, nu, mat='sub_alien', s0=0.0, s1=1.0, wear=0.35):
    for k in range(sh.n):
        us = k + np.linspace(0, 1, nu + 1) * (1 - 1e-9)
        ss = np.linspace(s0, s1, ns + 1)
        P = np.array([[sh.P(s, u) for u in us] for s in ss])
        _quadgrid(b, mat, P, lambda j, i, P=P, ss=ss: sh.outward(P[j, i], ss[j]), 50, wear)

def break_end(b, sh, s, nu, steps, mat='sub_alien', seam_w=0.0016, lit=(1, 3)):
    """End cap as nested layers: steps = [(scale, depth along the outward axis)], starting from (1, 0)."""
    o, a, c, t = sh.frame(s)
    out = t if s > 0.5 else -t
    us = np.concatenate([k + np.linspace(0, 1, nu + 1)[:-1] for k in range(sh.n)])
    ring = np.array([sh.section(s, u) for u in us])
    def place(scale, depth):
        return np.array([o + a * q[0] * scale + c * q[1] * scale + out * depth for q in ring])
    levels = [(1.0, 0.0)] + list(steps)
    loops = [place(*l) for l in levels]
    m = len(us)
    for i in range(len(loops) - 1):
        V = np.concatenate([loops[i], loops[i + 1]]); F = []
        for k in range(m):
            k1 = (k + 1) % m
            f = [k, k1, m + k1, m + k]
            p = V[f]; nr = np.cross(p, np.roll(p, -1, axis=0)).sum(axis=0)
            flat_step = abs(levels[i + 1][1] - levels[i][1]) < (levels[i][0] - levels[i + 1][0]) * 0.02
            want = out if abs(levels[i + 1][0] - levels[i][0]) > 1e-3 else -(p.mean(axis=0) - o - out * np.dot(p.mean(axis=0) - o, out))
            if np.dot(nr, want) < 0:
                f = f[::-1]
            F.append(f)
        b.poly(mat, V, F, smooth=25, wear=np.ones(2 * m) * 0.5)
    last = loops[-1]
    cen = o + out * levels[-1][1]
    V = np.vstack([last, cen]); F = []
    for k in range(m):
        f = [m, k, (k + 1) % m]
        if np.dot(np.cross(V[f[1]] - V[f[0]], V[f[2]] - V[f[0]]), out) < 0:
            f = f[::-1]
        F.append(f)
    b.poly(mat, V, F, smooth=25)
    for i in lit:
        if i < len(levels):
            sc, dp = levels[i]
            L = place(sc * 0.985, dp + seam_w * 0.4)
            ribbon(b, list(L) + [L[0]], [out] * (m + 1), seam_w, mat=mat)
    return place, cen, out

def ribbon(b, pts, normals, width, mat='sub_alien', lift=None, dash=None):
    """A lit strip along points; dash(i) False leaves a gap."""
    lift = width * 0.22 if lift is None else lift
    pts = [np.asarray(p, float) for p in pts]
    L = []; R = []
    for i, p in enumerate(pts):
        d = norm(pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)])
        n = norm(normals[i])
        s = norm(np.cross(n, d)) * width / 2
        L.append(p + n * lift - s); R.append(p + n * lift + s)
    V = []; F = []
    for i in range(len(pts) - 1):
        if dash is not None and not dash(i):
            continue
        k = len(V)
        V += [L[i], L[i + 1], R[i + 1], R[i]]
        f = [k, k + 1, k + 2, k + 3]
        if np.dot(np.cross(V[k + 1] - V[k], V[k + 2] - V[k]), normals[i]) < 0:
            f = f[::-1]
        F.append(f)
    if F:
        with b.glow(1.0):
            b.poly(mat, np.array(V), F, smooth=1)

def seam(b, sh, path, width, step=0.012, dash=None, mat='sub_alien'):
    """path: [(s,u)] corners; straight in parameter space. step: parameter-length per sample (s units)."""
    pts, ns = [], []
    for (s0, u0), (s1, u1) in zip(path[:-1], path[1:]):
        k = max(1, int(math.ceil(max(abs(s1 - s0), abs(u1 - u0) * 0.25) / step)))
        for i in range(k + (1 if (s1, u1) == tuple(path[-1]) else 0)):
            t = i / k
            s, u = s0 + (s1 - s0) * t, u0 + (u1 - u0) * t
            p = sh.P(s, u)
            du = sh.P(s, u + 1e-4) - p; ds = sh.P(min(1, s + 1e-4), u) - sh.P(max(0, s - 1e-4), u)
            n = norm(np.cross(du, ds))
            if np.dot(n, sh.outward(p, s)) < 0:
                n = -n
            pts.append(p); ns.append(n)
    ribbon(b, pts, ns, width, mat=mat, dash=dash)
