"""Geometry kit. All coordinates are Godot space: metres, Y up, -Z front."""
import math, contextlib, random
import numpy as np
from mathutils import Vector
from mathutils.geometry import tessellate_polygon

TILE = {'sub_paint': 1.0, 'sub_white': 1.0, 'sub_orange': 0.8, 'sub_dark': 0.4, 'sub_steel': 0.5, 'sub_pad': 0.5,
        'sub_rubber': 0.25, 'sub_brass': 0.4, 'sub_alien': 1.0, 'sub_antifoul': 2.5}
RNG = random.Random(9)

# ---------------------------------------------------------------- transforms
def T(x, y=None, z=None):
    if y is None:
        x, y, z = x
    m = np.eye(4); m[:3, 3] = (x, y, z); return m

def _rot(ax, deg):
    a = math.radians(deg); c, s = math.cos(a), math.sin(a); m = np.eye(4)
    i, j = {0: (1, 2), 1: (2, 0), 2: (0, 1)}[ax]
    m[i, i] = c; m[j, j] = c; m[i, j] = -s; m[j, i] = s
    return m
def RX(d): return _rot(0, d)
def RY(d): return _rot(1, d)
def RZ(d): return _rot(2, d)

def pol(yaw, r, y):
    a = math.radians(yaw)
    return np.array((r * math.sin(a), y, -r * math.cos(a)))

def station(yaw, r, y):
    """Frame at a wall station: +X player's right, +Y up, +Z toward the player."""
    return T(pol(yaw, r, y)) @ RY(-yaw)

def basis(x, y, z, o=(0, 0, 0)):
    m = np.eye(4); m[:3, 0] = x; m[:3, 1] = y; m[:3, 2] = z; m[:3, 3] = o; return m

def norm(v):
    v = np.asarray(v, float); n = np.linalg.norm(v)
    return v / n if n > 1e-12 else v

def look_y(o, d):
    """Frame at o whose +Y is direction d."""
    y = norm(d)
    ref = np.array((0, 0, 1.0)) if abs(y[2]) < 0.9 else np.array((1.0, 0, 0))
    x = norm(np.cross(y, ref)); z = np.cross(x, y)
    return basis(x, y, z, o)

def look_z(o, d):
    """Frame at o whose +Z is direction d, +Y as close to world up as possible."""
    z = norm(d)
    up = np.array((0, 1.0, 0)) if abs(z[1]) < 0.95 else np.array((0, 0, -1.0))
    x = norm(np.cross(up, z)); y = np.cross(z, x)
    return basis(x, y, z, o)

# ---------------------------------------------------------------- builder
class Buf:
    def __init__(self):
        self.P = []; self.N = []; self.UV = []; self.W = []; self.prim = []; self.scale = []; self.E = []

class Builder:
    def __init__(self):
        self.bufs = {}          # (node, mat) -> Buf
        self.nodes = {}         # node name -> dict(matrix, parent)
        self.node = 'static'
        self.stack = [np.eye(4)]
        self.prim_id = 0
        self.lm_scale = 1.0     # lightmap importance of what is being added
        self.emit = 0.0         # vertex colour alpha (emissive mask)

    @property
    def M(self):
        return self.stack[-1]

    @contextlib.contextmanager
    def at(self, *ms):
        m = self.stack[-1]
        for x in ms:
            m = m @ x
        self.stack.append(m)
        try:
            yield m
        finally:
            self.stack.pop()

    @contextlib.contextmanager
    def mover(self, name, matrix, parent=None):
        """A movable part. Geometry added inside is given in the node's local frame."""
        world = self.M @ matrix
        self.nodes[name] = dict(world=world, parent=parent)
        prev = (self.node, self.stack)
        self.node, self.stack = name, [np.eye(4)]
        try:
            yield world
        finally:
            self.node, self.stack = prev

    @contextlib.contextmanager
    def glow(self, v=1.0):
        p = self.emit; self.emit = v
        try:
            yield
        finally:
            self.emit = p

    @contextlib.contextmanager
    def importance(self, s):
        p = self.lm_scale; self.lm_scale = s
        try:
            yield
        finally:
            self.lm_scale = p

    # -------- core
    def poly(self, mat, verts, faces, smooth=60.0, wear=None, uvs=None, uvmode='box',
             closed=False, convex=False, axis_info=None, swatch=None, planar=None):
        V = np.asarray(verts, float)
        faces = [list(f) for f in faces]
        if wear is None:
            wear = np.zeros(len(V))
        fn = []; area = []
        def newell(f):
            p = V[f]; q = np.roll(p, -1, axis=0)
            return np.cross(p, q).sum(axis=0) * 0.5
        if convex:
            c = V.mean(axis=0)
            for i, f in enumerate(faces):
                if np.dot(newell(f), V[f].mean(axis=0) - c) < 0:
                    faces[i] = f[::-1]
                    if uvs: uvs[i] = uvs[i][::-1]
        elif closed:
            c = V.mean(axis=0)
            vol = 0.0
            for f in faces:
                p = V[f] - c
                for k in range(1, len(f) - 1):
                    vol += np.dot(p[0], np.cross(p[k], p[k + 1]))
            if vol < 0:
                faces = [f[::-1] for f in faces]
                if uvs: uvs = [u[::-1] for u in uvs]
        for f in faces:
            n = newell(f); a = np.linalg.norm(n)
            area.append(a); fn.append(n / a if a > 1e-14 else np.array((0, 1.0, 0)))
        vf = [[] for _ in range(len(V))]
        for i, f in enumerate(faces):
            for v in f:
                vf[v].append(i)
        cth = math.cos(math.radians(smooth))
        key = (self.node, mat)
        buf = self.bufs.get(key)
        if buf is None:
            buf = self.bufs[key] = Buf()
        M = self.M
        R = M[:3, :3]
        flip = np.linalg.det(R) < 0
        NM = np.linalg.inv(R).T
        W = V @ R.T + M[:3, 3]
        tile = TILE.get(mat, 1.0)
        off = np.array((RNG.random(), RNG.random()))
        self.prim_id += 1
        for i, f in enumerate(faces):
            cn = []
            for v in f:
                s = np.zeros(3)
                for j in vf[v]:
                    if np.dot(fn[i], fn[j]) >= cth:
                        s += fn[j] * area[j]
                l = np.linalg.norm(s)
                cn.append(s / l if l > 1e-14 else fn[i])
            if planar is not None:
                # project onto the XY plane of a reference frame, unrolling depth radially
                Minv, rect, he, k = planar
                q = W[f] @ Minv[:3, :3].T + Minv[:3, 3]
                rr = np.hypot(q[:, 0], q[:, 1])
                g = np.where(rr > 1e-6, (rr + q[:, 2] * k) / np.maximum(rr, 1e-6), 1.0)
                uu = np.clip((q[:, 0] * g + he) / (2 * he), 0.002, 0.998)
                vv = np.clip((he - q[:, 1] * g) / (2 * he), 0.002, 0.998)
                uv = np.stack([rect[0] + (rect[2] - rect[0]) * uu, rect[1] + (rect[3] - rect[1]) * vv], 1)
            elif swatch is not None:
                # map local planar coords into an atlas swatch rect (u0,v0,u1,v1), px per metre
                rect, ppm = swatch
                a = int(np.argmax(np.abs(fn[i])))
                ua, va = [(2, 1), (0, 2), (0, 1)][a]
                uv = np.stack([V[f][:, ua], -V[f][:, va]], 1) * ppm / 2048.0
                uv += np.array(((rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2))
                uv[:, 0] = np.clip(uv[:, 0], rect[0], rect[2]); uv[:, 1] = np.clip(uv[:, 1], rect[1], rect[3])
            elif uvs is not None:
                uv = np.asarray(uvs[i], float)
                if uvmode != 'atlas':
                    uv = uv / tile + off
            else:
                a = int(np.argmax(np.abs(fn[i])))
                s = 1.0 if fn[i][a] >= 0 else -1.0
                p = V[f]
                if a == 0:
                    uv = np.stack([-s * p[:, 2], -p[:, 1]], 1)
                elif a == 1:
                    uv = np.stack([p[:, 0], s * p[:, 2]], 1)
                else:
                    uv = np.stack([s * p[:, 0], -p[:, 1]], 1)
                uv = uv / tile + off
            n3 = np.asarray(cn) @ NM.T
            n3 /= np.linalg.norm(n3, axis=1)[:, None] + 1e-12
            for k in range(1, len(f) - 1):
                tri = (0, k, k + 1)
                if flip:
                    tri = (0, k + 1, k)
                if np.linalg.norm(np.cross(W[f[tri[1]]] - W[f[tri[0]]], W[f[tri[2]]] - W[f[tri[0]]])) < 1e-12:
                    continue
                for t in tri:
                    buf.P.append(W[f[t]]); buf.N.append(n3[t]); buf.UV.append(uv[t]); buf.W.append(wear[f[t]]); buf.E.append(self.emit)
                buf.prim.append(self.prim_id); buf.scale.append(self.lm_scale)

    # -------- primitives
    def box(self, mat, size, pos=(0, 0, 0), bevel=None, ring=None, **kw):
        """Chamfered box centred at pos. Large faces get an inset ring so edge wear stays at edges."""
        h = np.asarray(size, float) / 2
        if bevel is None:
            bevel = min(0.006, float(h.min()) * 0.45)
        b = min(bevel, float(h.min()) * 0.9)
        if ring is None:
            ring = sorted(h)[1] > 0.06
        V = []; wear = []; idx = {}
        def add(p, w):
            V.append(np.asarray(p) + pos); wear.append(w); return len(V) - 1
        signs = [(sx, sy, sz) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
        for c in signs:
            for a in range(3):
                p = [c[k] * (h[k] if k == a else h[k] - b) for k in range(3)]
                idx[c, a] = add(p, 1.0)
        F = []
        for a in range(3):
            u, v = [k for k in range(3) if k != a]
            for s in (-1, 1):
                quad = []
                for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                    c = [0, 0, 0]; c[a] = s; c[u] = su; c[v] = sv
                    quad.append((idx[tuple(c), a], su, sv))
                if ring and min(h[u], h[v]) - b > 0.02:
                    d = min(0.012, (min(h[u], h[v]) - b) * 0.5)
                    inner = []
                    for _, su, sv in quad:
                        p = [0, 0, 0]; p[a] = s * h[a]; p[u] = su * (h[u] - b - d); p[v] = sv * (h[v] - b - d)
                        inner.append(add(p, 0.0))
                    F.append(inner)
                    for k in range(4):
                        F.append([quad[k][0], quad[(k + 1) % 4][0], inner[(k + 1) % 4], inner[k]])
                else:
                    F.append([q[0] for q in quad])
        for d in range(3):
            a, c2 = [k for k in range(3) if k != d]
            for sa in (-1, 1):
                for sc in (-1, 1):
                    c0 = [0, 0, 0]; c0[a] = sa; c0[c2] = sc; c0[d] = -1
                    c1 = list(c0); c1[d] = 1
                    F.append([idx[tuple(c0), a], idx[tuple(c1), a], idx[tuple(c1), c2], idx[tuple(c0), c2]])
        for c in signs:
            F.append([idx[c, 0], idx[c, 1], idx[c, 2]])
        # orientation: all convex about the box centre
        V = np.array(V); cen = np.asarray(pos, float)
        for i, f in enumerate(F):
            p = V[f]; n = np.cross(p, np.roll(p, -1, axis=0)).sum(axis=0)
            if np.dot(n, p.mean(axis=0) - cen) < 0:
                F[i] = f[::-1]
        self.poly(mat, V, F, wear=np.array(wear), **kw)

    def lathe(self, mat, profile, seg=16, smooth=40.0, wear=None, closed_profile=False, a0=0.0, a1=360.0, **kw):
        """Revolve [(radius, height)] about local +Y."""
        full = abs(a1 - a0 - 360.0) < 1e-6
        n = seg if full else seg + 1
        ang = [math.radians(a0 + (a1 - a0) * i / seg) for i in range(n)]
        V = []; W = []; rows = []
        if wear is None:
            wear = [0.0] * len(profile)
        for j, (r, h) in enumerate(profile):
            if r < 1e-6:
                rows.append([len(V)] * n); V.append((0, h, 0)); W.append(wear[j])
            else:
                row = []
                for a in ang:
                    row.append(len(V)); V.append((r * math.sin(a), h, r * math.cos(a))); W.append(wear[j])
                rows.append(row)
        F = []; UVS = []
        arc = [0.0]
        for j in range(1, len(profile)):
            arc.append(arc[-1] + math.hypot(profile[j][0] - profile[j - 1][0], profile[j][1] - profile[j - 1][1]))
        rmax = max(p[0] for p in profile)
        circ = 2 * math.pi * rmax
        tile = TILE.get(mat, 1.0)
        circ = max(1, round(circ / tile)) * tile if circ > tile * 0.7 else circ
        pairs = list(zip(range(len(profile) - 1), range(1, len(profile))))
        if closed_profile:
            pairs.append((len(profile) - 1, 0))
        for j0, j1 in pairs:
            dr = profile[j1][0] - profile[j0][0]; dh = profile[j1][1] - profile[j0][1]
            planar = abs(dr) > abs(dh) * 1.2
            for i in range(seg):
                i1 = (i + 1) % n
                f = [rows[j0][i], rows[j0][i1], rows[j1][i1], rows[j1][i]]
                u0 = circ * i / seg; u1 = circ * (i + 1) / seg
                vv0 = arc[j0]; vv1 = arc[j1] if j1 > j0 else arc[j0] + math.hypot(dr, dh)
                uv = [(u0, vv0), (u1, vv0), (u1, vv1), (u0, vv1)]
                g = []; gu = []
                for k in range(4):
                    if f[k] not in g:
                        g.append(f[k])
                        if planar:
                            gu.append((V[f[k]][0], V[f[k]][2]))
                        else:
                            gu.append(uv[k])
                if len(g) >= 3:
                    F.append(g); UVS.append(gu)
        closed = full and (closed_profile or (profile[0][0] < 1e-6 and profile[-1][0] < 1e-6))
        if kw.get('swatch') is not None or kw.get('planar') is not None:
            UVS = None
        self.poly(mat, V, F, smooth=smooth, wear=np.array(W), uvs=UVS, closed=closed, **kw)

    def cyl(self, mat, r, h, pos=(0, 0, 0), seg=16, bevel=None, r2=None, **kw):
        """Bevelled cylinder along local +Y from pos.y to pos.y+h."""
        if r2 is None: r2 = r
        b = min(0.004, min(r, r2) * 0.25, h * 0.3) if bevel is None else bevel
        prof = [(0, 0), (r - b, 0), (r, b), (r2, h - b), (r2 - b, h), (0, h)]
        with self.at(T(pos)):
            self.lathe(mat, prof, seg=seg, wear=[0, 1, 1, 1, 1, 0], smooth=50, **kw)

    def ring(self, mat, r_in, r_out, h, seg=32, bevel=0.003, **kw):
        b = min(bevel, (r_out - r_in) * 0.3, h * 0.3)
        prof = [(r_in, 0), (r_out - b, 0), (r_out, b), (r_out, h - b), (r_out - b, h), (r_in, h)]
        self.lathe(mat, prof, seg=seg, closed_profile=True, wear=[0.5, 1, 1, 1, 1, 0.5], smooth=50, **kw)

    def sweep(self, mat, pts, radius, sides=8, fillet=0.0, fseg=5, caps=True, closed=False, smooth=60, rad_fn=None, wear_v=0.0, **kw):
        P = [np.asarray(p, float) for p in pts]
        if fillet > 0 and len(P) > 2:
            Q = [] if closed else [P[0]]
            rng = range(len(P)) if closed else range(1, len(P) - 1)
            for i in rng:
                a, b, c = P[i - 1], P[i], P[(i + 1) % len(P)]
                d0 = norm(a - b); d1 = norm(c - b)
                ang = math.acos(max(-1, min(1, float(np.dot(d0, d1)))))
                if ang > math.pi - 0.05:
                    Q.append(b); continue
                cut = min(fillet / math.tan(ang / 2), np.linalg.norm(a - b) * 0.49, np.linalg.norm(c - b) * 0.49)
                s = b + d0 * cut; e = b + d1 * cut
                for k in range(fseg + 1):
                    t = k / fseg
                    Q.append((1 - t) ** 2 * s + 2 * t * (1 - t) * b + t * t * e)
            if not closed:
                Q.append(P[-1])
            P = Q
        R = [P[0]]
        for p in P[1:]:
            if np.linalg.norm(p - R[-1]) > 1e-5: R.append(p)
        P = R; n = len(P)
        tang = []
        for i in range(n):
            a = P[(i - 1) % n] if (closed or i > 0) else P[i]
            b = P[(i + 1) % n] if (closed or i < n - 1) else P[i]
            tang.append(norm(b - a))
        ref = np.array((0, 1.0, 0)) if abs(tang[0][1]) < 0.9 else np.array((1.0, 0, 0))
        u = norm(np.cross(ref, tang[0]))
        V = []; arc = [0.0]; us = []
        for i in range(n):
            t = tang[i]
            u = norm(u - t * np.dot(u, t)); v = np.cross(t, u); us.append(u)
            if i: arc.append(arc[-1] + np.linalg.norm(P[i] - P[i - 1]))
            r = radius * (rad_fn(i) if rad_fn else 1.0)
            for k in range(sides):
                a = 2 * math.pi * k / sides
                V.append(P[i] + (u * math.cos(a) + v * math.sin(a)) * r)
        F = []; UVS = []
        tile = TILE.get(mat, 1.0)
        circ = 2 * math.pi * radius
        circ = max(1, round(circ / tile)) * tile if circ > tile * 0.6 else circ
        for i in range(n if closed else n - 1):
            j = (i + 1) % n
            v0 = arc[i]; v1 = arc[j] if j > i else arc[i] + np.linalg.norm(P[j] - P[i])
            for k in range(sides):
                k1 = (k + 1) % sides
                F.append([i * sides + k, i * sides + k1, j * sides + k1, j * sides + k])
                UVS.append([(circ * k / sides, v0), (circ * (k + 1) / sides, v0), (circ * (k + 1) / sides, v1), (circ * k / sides, v1)])
        if caps and not closed:
            for end, i in ((0, 0), (1, n - 1)):
                f = [i * sides + k for k in range(sides)]
                if end == 0: f = f[::-1]
                F.append(f); UVS.append([(float(np.dot(V[q] - P[i], us[i])), float(np.dot(V[q] - P[i], np.cross(tang[i], us[i])))) for q in f])
        W = np.full(len(V), wear_v)
        if kw.get('swatch') is not None or kw.get('planar') is not None:
            UVS = None
        self.poly(mat, V, F, smooth=smooth, wear=W, uvs=UVS, closed=(caps or closed), **kw)

    def torus(self, mat, R, r, seg=40, sides=10, **kw):
        """Torus in the local XY plane."""
        pts = [(R * math.cos(2 * math.pi * i / seg), R * math.sin(2 * math.pi * i / seg), 0) for i in range(seg)]
        self.sweep(mat, pts, r, sides=sides, closed=True, **kw)

    def prism(self, mat, pts, depth, z0=0.0, bevel=0.003, smooth=60, **kw):
        """Extrude a 2D polygon (local XY) along +Z with chamfered caps."""
        P = np.asarray(pts, float)
        area = 0.5 * np.sum(P[:, 0] * np.roll(P[:, 1], -1) - np.roll(P[:, 0], -1) * P[:, 1])
        if area < 0: P = P[::-1]
        n = len(P)
        b = min(bevel, depth * 0.4)
        ins = []
        for i in range(n):
            a, c, d = P[i - 1], P[i], P[(i + 1) % n]
            e0 = (c - a) / (np.linalg.norm(c - a) + 1e-12); e1 = (d - c) / (np.linalg.norm(d - c) + 1e-12)
            n0 = np.array((-e0[1], e0[0])); n1 = np.array((-e1[1], e1[0]))
            m = n0 + n1; m /= np.linalg.norm(m) + 1e-12
            ins.append(c + m * min(b / max(0.3, float(np.dot(m, n0))), b * 3))
        ins = np.array(ins)
        V = []
        for ring, z in ((ins, z0), (P, z0 + b), (P, z0 + depth - b), (ins, z0 + depth)):
            V.extend([(p[0], p[1], z) for p in ring])
        F = []
        for j in range(3):
            for i in range(n):
                k = (i + 1) % n
                F.append([j * n + i, j * n + k, (j + 1) * n + k, (j + 1) * n + i])
        tris = tessellate_polygon([[Vector((p[0], p[1], 0)) for p in ins]])
        for t in tris:
            a, c, d = [ins[q] for q in t]
            ccw = (c[0] - a[0]) * (d[1] - a[1]) - (c[1] - a[1]) * (d[0] - a[0]) > 0
            t = list(t) if ccw else list(t)[::-1]
            F.append([3 * n + q for q in t])
            F.append([q for q in t[::-1]])
        self.poly(mat, V, F, smooth=smooth, wear=np.ones(len(V)), closed=True, **kw)

    def loft(self, mat, section, frames, closed=False, smooth=50, caps=True, **kw):
        """section: 2D polygon (a,b); frames: list of (origin, axisA, axisB)."""
        S = np.asarray(section, float); m = len(S); n = len(frames)
        V = []
        for o, a, b in frames:
            for p in S:
                V.append(np.asarray(o) + np.asarray(a) * p[0] + np.asarray(b) * p[1])
        arc = [0.0]
        for i in range(1, n):
            arc.append(arc[-1] + np.linalg.norm(np.asarray(frames[i][0]) - np.asarray(frames[i - 1][0])))
        per = [0.0]
        for i in range(1, m + 1):
            per.append(per[-1] + np.linalg.norm(S[i % m] - S[i - 1]))
        F = []; UVS = []
        for i in range(n if closed else n - 1):
            j = (i + 1) % n
            v0 = arc[i]; v1 = arc[j] if j > i else arc[i] + np.linalg.norm(np.asarray(frames[j][0]) - np.asarray(frames[i][0]))
            for k in range(m):
                k1 = (k + 1) % m
                F.append([i * m + k, i * m + k1, j * m + k1, j * m + k])
                UVS.append([(per[k], v0), (per[k + 1], v0), (per[k + 1], v1), (per[k], v1)])
        if caps and not closed:
            tris = tessellate_polygon([[Vector((p[0], p[1], 0)) for p in S]])
            sa = 0.5 * np.sum(S[:, 0] * np.roll(S[:, 1], -1) - np.roll(S[:, 0], -1) * S[:, 1])
            for t in tris:
                a, c, d = [S[q] for q in t]
                ccw = (c[0] - a[0]) * (d[1] - a[1]) - (c[1] - a[1]) * (d[0] - a[0]) > 0
                t = list(t)
                if ccw != (sa > 0): t = t[::-1]
                F.append(t[::-1]); UVS.append([tuple(S[q]) for q in t[::-1]])
                F.append([(n - 1) * m + q for q in t]); UVS.append([tuple(S[q]) for q in t])
        self.poly(mat, V, F, smooth=smooth, wear=np.ones(len(V)) * 0.8, uvs=UVS, closed=closed or caps, **kw)

    def quad(self, mat, w, h, uvrect, pos=(0, 0, 0), sub=1):
        """Textured plane facing +Z; uvrect=(u0,v0,u1,v1) in glTF convention (v down)."""
        u0, v0, u1, v1 = uvrect
        x, y, z = pos
        V = [(x - w / 2, y - h / 2, z), (x + w / 2, y - h / 2, z), (x + w / 2, y + h / 2, z), (x - w / 2, y + h / 2, z)]
        self.poly(mat, V, [[0, 1, 2, 3]], uvs=[[(u0, v1), (u1, v1), (u1, v0), (u0, v0)]], uvmode='atlas')

    def disc(self, mat, r, uvrect, z=0.0, seg=40):
        u0, v0, u1, v1 = uvrect
        V = [(0, 0, z)]; UV = [(0.5, 0.5)]
        for i in range(seg):
            a = 2 * math.pi * i / seg
            V.append((r * math.cos(a), r * math.sin(a), z)); UV.append((0.5 + 0.5 * math.cos(a), 0.5 - 0.5 * math.sin(a)))
        F = [[0, 1 + i, 1 + (i + 1) % seg] for i in range(seg)]
        UVS = [[(u0 + (u1 - u0) * UV[q][0], v0 + (v1 - v0) * UV[q][1]) for q in f] for f in F]
        self.poly(mat, V, F, uvs=UVS, uvmode='atlas')

    # -------- fasteners (axis = local +Z of the given frame)
    def rivet(self, pos, n, r=0.007, mat='sub_paint'):
        with self.at(look_y(pos, n)), self.importance(0.6):
            prof = [(r, -0.001), (r * 0.72, r * 0.52), (0, r * 0.72)]
            self.lathe(mat, prof, seg=5, wear=[0, 0.5, 1.0], smooth=80)

    def bolt(self, pos, n, r=0.008, mat='sub_steel'):
        with self.at(look_y(pos, n), RY(RNG.random() * 60)), self.importance(0.6):
            w = r * 1.35; h = r * 0.75
            self.lathe(mat, [(w, -0.001), (w * 0.86, r * 0.24)], seg=8, wear=[0, 1])
            self.lathe(mat, [(r, r * 0.2), (r * 0.9, h + r * 0.18), (0, h + r * 0.18)], seg=6, smooth=35, wear=[0, 1, 0.3])

    def screw(self, pos, n, r=0.0045, mat='sub_steel'):
        with self.at(look_y(pos, n), RY(RNG.random() * 180)), self.importance(0.5):
            self.lathe(mat, [(r, -0.0008), (r * 0.82, r * 0.45), (0, r * 0.55)], seg=8, wear=[0, 1, 0.2])
            a, c, h = r * 0.72, r * 0.14, r * 0.60
            self.poly('sub_dark', [(-a, h, -c), (-a, h, c), (a, h, c), (a, h, -c)], [[0, 1, 2, 3]])

    def screws4(self, w, h, z, inset=0.012, r=0.0045, mat='sub_steel'):
        for sx in (-1, 1):
            for sy in (-1, 1):
                self.screw((sx * (w / 2 - inset), sy * (h / 2 - inset), z), (0, 0, 1), r=r, mat=mat)

    def tri_count(self, node_prefix=None):
        return sum(len(b.prim) for (n, m), b in self.bufs.items() if node_prefix is None or n.startswith(node_prefix))
