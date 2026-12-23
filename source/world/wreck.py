"""The coaster Halcyon, broken in two. Local frame per half: forward -Z, up +Y, keel at y=0.
  -> wreck.glb (wreck_stern, wreck_bow, pt_recorder, pt_piece) + cache/wreck_colliders.json"""
import math, json, os
import numpy as np
from scipy.spatial.transform import Rotation
from common import *
from meshlib import *
from life import lathe, bez, ribbon
import layout as L

B = 7.5; D = 8.0          # half beam, deck height
HOLE = np.array((0.9, -7.5))   # x, z of the breach (stern local)

def nz(a, b=0.0, c=0.0, f=1.0, s=0):
    return float(fbm3(np.array([a]), np.array([b]), np.array([c]), f, 3, 0.55, s)[0])

class Ship:
    def __init__(self, kind):
        self.kind = kind
        self.m = Model(7 if kind == 'stern' else 8); self.m.tile = 2.0
        self.col = []
        self.rng = np.random.default_rng(3 if kind == 'stern' else 4)

    # ---- hull form ----
    def beam(self, z):
        if self.kind == 'stern':
            return float(np.interp(z, [-28, 6, 13, 19, 23, 25], [B, B, 7.1, 6.3, 5.4, 4.7]))
        return float(np.interp(z, [-22.5, -21, -18, -13, -6, 2, 26], [0.12, 1.3, 3.4, 5.6, 7.0, B, B]))

    def keel(self, z):
        if self.kind == 'stern':
            return float(np.interp(z, [-28, 12, 17, 21, 25], [0, 0, 1.2, 4.2, 5.2]))
        return float(np.interp(z, [-22.5, -21.5, -19, -14, 26], [5.5, 2.4, 0.5, 0, 0]))

    def top(self, z):          # gunwale (bulwark top)
        if self.kind == 'stern':
            return D + 1.0
        return float(np.interp(z, [-22.5, -12.2, -12.0, 26], [12.6, 11.6, D + 1.0, D + 1.0]))

    def deck(self, z):
        if self.kind == 'bow' and z < -12:
            return float(np.interp(z, [-22.5, -12], [11.5, 10.6]))
        return D

    def section(self, z, n_bottom=5, n_bilge=5, n_side=8):
        """half section (x>=0) from keel centre to gunwale."""
        b = self.beam(z); k = self.keel(z); t = self.top(z)
        r = min(1.9, b * 0.6)
        pts = []
        flare = 1.0 if self.kind == 'stern' else float(np.interp(z, [-22.5, -8, 26], [0.45, 1.0, 1.0]))
        br = max(b * flare - r, 0.02)
        for i in range(n_bottom):
            pts.append((br * i / n_bottom, k))
        for i in range(n_bilge):
            a = i / n_bilge * math.pi / 2
            pts.append((br + r * math.sin(a), k + r * (1 - math.cos(a))))
        for i in range(n_side + 1):
            u = i / n_side
            y = (k + r) * (1 - u) + t * u
            x = (br + r) + (b - br - r) * u ** 0.7
            pts.append((max(x, 0.05), y))
        return np.array(pts)

    def side_x(self, z, y):
        s = self.section(z)
        o = np.argsort(s[:, 1], kind='stable')
        return float(np.interp(y, s[o, 1], s[o, 0]))

    def growth(self, P, N, base=0.0):
        g = np.clip(fbm3(P[:, 0], P[:, 1], P[:, 2], 0.35, 4, 0.62, 90) * 2.0 + 0.12, 0, 1)
        return np.clip(g * (0.35 + 0.65 * np.clip(N[:, 1] + 0.3, 0, 1)) + base, 0, 1)

    def surf(self, mat, P, F, g=None, ao=1.0, smooth=40, outward=None):
        P = np.asarray(P, float); F = np.asarray(F)
        if outward is not None:
            fn = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
            d = (fn * (P[F].mean(1) - np.asarray(outward, float))).sum(1)
            if d.sum() < 0:
                F = F[:, ::-1]
        N = vertex_normals(P, F)
        C = np.zeros((len(P), 4)); C[:, 0] = ao; C[:, 2] = self.rng.random()
        C[:, 1] = self.growth(P, N) if g is None else g
        self.m.add(mat, P, F, None, C, smooth=smooth)

    def slab(self, mat_top, mat_bot, P, F, th, ao_top=1.0, ao_bot=0.35, up=(0, 1, 0)):
        """thin plate: given surface + an underside offset along -up."""
        P = np.asarray(P, float); F = np.asarray(F)
        fn = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
        if (fn @ np.asarray(up, float)).sum() < 0:
            F = F[:, ::-1]
        self.surf(mat_top, P, F, ao=ao_top)
        self.surf(mat_bot, P - np.asarray(up, float) * th, F[:, ::-1], g=0.05, ao=ao_bot)

    def box(self, mat, size, t, R=np.eye(3), col=True, bev=0.04, **kw):
        kw.setdefault('g', 0.25); kw.setdefault('tile', 2.0)
        self.m.box(mat, size, t, R, bev=bev, **kw)
        if col:
            self.cbox(t, np.array(size) / 2, R)

    def cbox(self, c, half, R=np.eye(3)):
        self.col.append(('box', np.array(c, float), np.array(half, float), np.array(R, float)))

    def ccap(self, a, b, r):
        self.col.append(('capsule', np.array(a, float), np.array(b, float), r))

    # ---- shell ----
    def hull(self, z0, z1, break_at, break_amp=2.6):
        """z0..z1; break_at = which end is torn (-1: z0, +1: z1)."""
        sec_n = len(self.section(0))
        nst = 44
        for side in (-1, 1):
            ends = []
            for j in range(sec_n):
                e = break_amp * nz(j * 0.8, side * 3.1, 0.5, 0.45, 12) * 1.8 + 1.1 * nz(j * 3.3, side, 0.2, 1.0, 13)
                ends.append(e)
            P = []
            for i in range(nst + 1):
                t = i / nst
                for j in range(sec_n):
                    a = z0 + (ends[j] if break_at < 0 else 0); bb = z1 + (ends[j] if break_at > 0 else 0)
                    tt = t ** 1.0
                    z = a + (bb - a) * tt
                    x, y = self.section(z)[j]
                    bend = math.exp(-abs(z - (a if break_at < 0 else bb)) / 1.6)
                    x += bend * 0.9 * nz(j * 0.9, z, side, 0.7, 14) * min(j / 4, 1)
                    # dents and plate buckling
                    x += 0.14 * nz(z * 0.45, y * 0.55, side * 5, 1.0, 15) * min(j / 4, 1)
                    P.append((side * x, y, z))
            P = np.array(P)
            F = quads_grid(sec_n, nst + 1)
            fn = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
            c = P[F].mean(1)
            if (fn[:, 0] * side)[c[:, 1] > 3].sum() < 0:
                F = F[:, ::-1]
            mid = P[F].mean(1)
            low = mid[:, 1] < 4.6
            N = vertex_normals(P, F)
            g = self.growth(P, N)
            C = np.zeros((len(P), 4)); C[:, 0] = np.clip(0.55 + P[:, 1] / 7, 0, 1); C[:, 1] = g; C[:, 2] = 0.5
            for mat, sel in (('hull_red', low), ('hull_paint', ~low)):
                self.m.add(mat, P, F[sel], None, C, N, tile=4.0)
            Ci = C.copy(); Ci[:, 0] = 0.28; Ci[:, 1] *= 0.3
            self.m.add('rust', P - N * 0.14, F[:, ::-1], None, Ci, -N, tile=2.5)
            # gunwale cap + torn edge
            top = [i * sec_n + sec_n - 1 for i in range(nst + 1)]
            self.m.tube('rust', P[top] - N[top] * 0.07, 0.13, 6, True, g=0.4)
            edge = [(0 if break_at < 0 else nst) * sec_n + j for j in range(sec_n)]
            Pe = np.concatenate([P[edge], P[edge] - N[edge] * 0.14])
            Fe = quads_grid(sec_n, 2)
            self.surf('rust', Pe, Fe, ao=0.8); self.surf('rust', Pe, Fe[:, ::-1], ao=0.8)
        # shell colliders
        zs = np.linspace(z0 + 1.0 if break_at < 0 else z0, z1 - 1.0 if break_at > 0 else z1, 7 if self.kind == 'stern' else 8)
        for a, b in zip(zs[:-1], zs[1:]):
            for side in (-1, 1):
                zm = (a + b) / 2
                k = self.keel(zm); t = self.top(zm)
                lo = min(k + 0.6, t - 1)
                p0 = np.array((side * (self.side_x(a, (lo + t) / 2) - 0.25), (lo + t) / 2, a))
                p1 = np.array((side * (self.side_x(b, (lo + t) / 2) - 0.25), (lo + t) / 2, b))
                d = p1 - p0; l = np.linalg.norm(d)
                self.cbox((p0 + p1) / 2, (0.3, (t - lo) / 2, l / 2 + 0.1), rot(1, math.degrees(math.atan2(d[0], d[2]))))

    def rib(self, z, extend=0.0):
        s = self.section(z)
        for side in (-1, 1):
            pts = s[::2].copy()
            path = np.stack([side * np.maximum(pts[:, 0] - 0.28, 0), pts[:, 1] + 0.28 * (pts[:, 1] < 1.5), np.full(len(pts), z)], 1)
            path = path[path[:, 1] <= self.deck(z) + 0.01]
            if extend:
                path[-1] += (side * extend * 0.4, extend * 0.6, -extend * 0.5)
            self.m.tube('rust', path, 0.14, 4, False, g=0.2, ao=0.55)

    def rusticle(self, p, L_, r=0.07):
        p = np.asarray(p, float)
        d = self.rng.standard_normal(3) * (0.12, 0, 0.12)
        path = np.array((p, p + d * 0.5 * L_ + (0, -L_ * 0.55, 0), p + d * L_ + (0, -L_, 0)))
        self.m.tube('rust', path, (r, r * 0.6, 0.008), 3, False, g=0.0, ao=0.85, tile=1.0)

    def railing(self, pts, gaps=0.2, h=1.05):
        pts = np.asarray(pts, float)
        for i, (a, b) in enumerate(zip(pts[:-1], pts[1:])):
            lean = np.array((nz(i, 1, 2, 1.3, 4) * 0.5, 0, nz(i, 3, 2, 1.3, 5) * 0.5))
            self.m.tube('rust', [a, a + (0, h, 0) + lean * 0.3], 0.04, 4, False, g=0.3)
            if self.rng.random() < gaps:
                if self.rng.random() < 0.5:
                    self.m.tube('rust', [a + (0, h, 0), (a + b) / 2 + (lean[0] * 2, h * 0.2, lean[2] * 2)], 0.035, 4, False, g=0.3)
                continue
            self.m.tube('rust', [a + (0, h, 0) + lean * 0.3, b + (0, h, 0)], 0.045, 4, False, g=0.3)
            self.m.tube('rust', [a + (0, h * 0.52, 0), b + (0, h * 0.52, 0)], 0.028, 3, False, g=0.3)
            if self.rng.random() < 0.55:
                self.rusticle((a + b) / 2 + (0, h * 0.5, 0), self.rng.uniform(0.2, 0.55), 0.04)

    def plate(self, mat, x0, x1, zz0, zz1, y, hole=None, nx=16, nz_=30, jag=0, ao_top=1.0, ao_bot=0.3, clip=True, sag=0.0):
        """horizontal deck panel; hole(x,z)->bool removes cells."""
        xs = np.linspace(x0, x1, nx); zs = np.linspace(zz0, zz1, nz_)
        P = []
        for z in zs:
            lim = self.side_x(z, min(y, self.top(z))) - 0.16 if clip else 1e9
            for x in xs:
                zz = z
                if jag and abs(z - (zz0 if jag < 0 else zz1)) < 1e-6:
                    zz = z + 2.2 * nz(x * 0.6, y, 1.0, 1.0, 33) * 1.5
                xx = max(min(x, lim), -lim)
                P.append((xx, y + 0.09 * nz(x * 0.3, z * 0.3, y, 1.0, 21) - sag * math.exp(-((z - (zz0 + zz1) / 2) / 8) ** 2), zz))
        P = np.array(P)
        F = quads_grid(nx, nz_)
        if hole is not None:
            c = P[F].mean(1)
            F = F[~hole(c[:, 0], c[:, 2])]
        self.slab(mat, 'rust', P, F, 0.14, ao_top, ao_bot)

    def pipes_fittings(self, z):
        for side in (-1, 1):
            x = self.side_x(z, D) - 0.9
            self.m.tube('rust', [(side * x, D, z), (side * x, D + 0.55, z)], 0.22, 8, True, g=0.5)
            self.m.tube('rust', [(side * x, D + 0.55, z), (side * x, D + 0.65, z)], 0.34, 8, True, g=0.5)

    # ---- breach ----
    def breach_floor(self, mat, y, R, x0, x1, z0, z1, curl, seed, ao=1.0):
        na = 56; nr = 7
        cx, cz = HOLE
        P = []; rim = []
        for i in range(na):
            a = i / na * 6.2832
            dx, dz = math.cos(a), math.sin(a)
            tx = ((x1 - cx) / dx) if dx > 1e-6 else ((x0 - cx) / dx if dx < -1e-6 else 1e9)
            tz = ((z1 - cz) / dz) if dz > 1e-6 else ((z0 - cz) / dz if dz < -1e-6 else 1e9)
            tmax = min(tx, tz)
            r0 = R * (1 + 0.1 * nz(math.cos(a) * 2, math.sin(a) * 2, seed, 1.0, 50))
            petal = max(0.0, nz(math.cos(a) * 4, math.sin(a) * 4, seed + 3, 1.0, 51) * 1.8 + 0.35)
            for j in range(nr + 1):
                t = (j / nr) ** 1.6
                r = r0 + (tmax - r0) * t
                up = curl * (0.35 + petal) * math.exp(-(r - r0) / 0.9)
                rr = r - 0.18 * up
                P.append((cx + dx * rr, y + up + 0.05 * nz(dx * r * 0.4, dz * r * 0.4, y, 1.0, 52), cz + dz * rr))
            rim.append(P[-nr - 1])
        P = np.array(P)
        F = quads_grid(nr + 1, na)
        i0 = (na - 1) * (nr + 1); wrap = []
        for j in range(nr):
            a, b, c, d = i0 + j, i0 + j + 1, j + 1, j
            wrap += [(a, b, c), (a, c, d)]
        F = np.concatenate([F, wrap])
        fn = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
        if fn[:, 1].sum() < 0:
            F = F[:, ::-1]
        # inner two rings are fused black metal
        ring = np.arange(len(P)) % (nr + 1)
        melt = (ring[F].max(1) <= 2)
        C = np.zeros((len(P), 4)); C[:, 0] = np.where(ring == 0, 1.0, ao); C[:, 1] = np.where(ring > 3, self.growth(P, np.tile((0, 1.0, 0), (len(P), 1))) * 0.6, 0); C[:, 2] = 0.5
        N = vertex_normals(P, F)
        self.m.add('dark_metal', P, F[melt], None, C, N)
        self.m.add('rust', P, F[~melt], None, C, N)
        C2 = C.copy(); C2[:, 0] = 0.3
        self.m.add('dark_metal', P - N * 0.12, F[melt][:, ::-1], None, C2, -N)
        self.m.add('rust', P - N * 0.12, F[~melt][:, ::-1], None, C2, -N)
        rim = np.array(rim + rim[:1])
        self.m.tube('dark_metal', rim + (0, -0.05, 0), 0.19 + 0.08 * np.abs(np.sin(np.arange(len(rim)) * 0.9)), 7, False, g=0.0)
        for k in range(14):        # frozen drips
            p = rim[self.rng.integers(na)]
            self.m.blob('dark_metal', (0.14, self.rng.uniform(0.2, 0.55), 0.14), p + (0, -0.25, 0), sub=1, g=0.0, b=0.5, smooth=80)
        # floor colliders around the opening
        rh = R * 1.02
        for c0, c1, d0, d1 in ((x0, cx - rh, z0, z1), (cx + rh, x1, z0, z1), (cx - rh, cx + rh, z0, cz - rh), (cx - rh, cx + rh, cz + rh, z1)):
            if c1 - c0 > 0.2 and d1 - d0 > 0.2:
                self.cbox(((c0 + c1) / 2, y - 0.2, (d0 + d1) / 2), ((c1 - c0) / 2, 0.2, (d1 - d0) / 2))

    def letters(self, text, origin, eu, ev, h, project=None, off=0.07):
        """stroke lettering; project(u,v)->point on a curved surface."""
        G = {'H': [[(0, 0), (0, 1)], [(1, 0), (1, 1)], [(0, .5), (1, .5)]],
             'A': [[(0, 0), (.5, 1), (1, 0)], [(.2, .38), (.8, .38)]],
             'L': [[(0, 1), (0, 0), (1, 0)]],
             'C': [[(1, .82), (.72, 1), (.28, 1), (0, .75), (0, .25), (.28, 0), (.72, 0), (1, .18)]],
             'Y': [[(0, 1), (.5, .52), (1, 1)], [(.5, .52), (.5, 0)]],
             'O': [[(.28, 0), (0, .25), (0, .75), (.28, 1), (.72, 1), (1, .75), (1, .25), (.72, 0), (.28, 0)]],
             'N': [[(0, 0), (0, 1), (1, 0), (1, 1)]]}
        w = h * 0.62; gap = h * 0.26; th = h * 0.15
        if project is None:
            def project(u, v):
                return np.asarray(origin, float) + np.asarray(eu, float) * u + np.asarray(ev, float) * v
        nrm = norm(np.cross(np.asarray(eu, float), np.asarray(ev, float)))
        for i, ch in enumerate(text):
            ox = i * (w + gap)
            for stroke in G[ch]:
                for (a, b) in zip(stroke[:-1], stroke[1:]):
                    a = np.array((ox + a[0] * w, a[1] * h)); b = np.array((ox + b[0] * w, b[1] * h))
                    d = norm(b - a); n2 = np.array((-d[1], d[0])) * th / 2
                    a2 = a - d * th / 2; b2 = b + d * th / 2
                    ts = np.linspace(0, 1, 5)
                    P = np.array([project(*(a2 + (b2 - a2) * t + s * n2)) + nrm * off for t in ts for s in (-1, 1)])
                    F = quads_grid(2, 5)
                    if np.dot(np.cross(P[F[0, 1]] - P[F[0, 0]], P[F[0, 2]] - P[F[0, 0]]), nrm) < 0:
                        F = F[:, ::-1]
                    C = np.zeros((len(P), 4)); C[:, 0] = 1; C[:, 1] = 0.12; C[:, 2] = 0.5; C[:, 3] = 0.06
                    self.m.add('paint_white', P, F, None, C, np.tile(nrm, (len(P), 1)), tile=1.5)
        return len(text) * (w + gap) - gap

    def side_letters(self, z_from, y, h, side):
        """name on the curved side, reading correctly from outside."""
        width = 7 * h * 0.88 - h * 0.26
        eu = np.array((0, 0, -side * 1.0))      # port (side -1) reads toward +z, starboard toward -z
        start = z_from if side < 0 else z_from + width
        def proj(u, v):
            z = start + eu[2] * u; yy = y + v
            return np.array((side * (self.side_x(z, yy) + 0.1), yy, z))
        self.letters('HALCYON', (side * self.side_x(start, y), y, start), eu, (0, 1, 0), h, proj, 0.07)

# ---------------------------------------------------------------- superstructure
def wall(S, mat, a, b, y0, y1, n, windows=0, wh=0.7, wy=0.55, broken=True):
    """wall from a to b (x,z) with rectangular openings; n = outward (x,z)."""
    a = np.array((a[0], 0, a[1]), float); b = np.array((b[0], 0, b[1]), float)
    n3 = np.array((n[0], 0, n[1]), float)
    Lw = np.linalg.norm(b - a); eu = (b - a) / Lw
    R = np.stack([eu, (0, 1, 0), np.cross(eu, (0, 1, 0))], 1)
    def piece(u0, u1, v0, v1):
        c = a + eu * (u0 + u1) / 2 + (0, (v0 + v1) / 2, 0)
        S.box(mat, (u1 - u0, v1 - v0, 0.14), c, R, col=False, bev=0.02, g=0.2)
        ci = c - n3 * 0.1
        P = np.array([ci + eu * su * (u1 - u0) / 2 + (0, sv * (v1 - v0) / 2, 0) for sv in (-1, 1) for su in (-1, 1)])
        S.surf('rust', P, np.array(((0, 1, 3), (0, 3, 2))), g=0.0, ao=0.2, outward=ci + n3)
    if not windows:
        piece(0, Lw, y0, y1)
        return
    vb = y0 + wy * (y1 - y0) - wh / 2; vt = vb + wh
    piece(0, Lw, y0, vb); piece(0, Lw, vt, y1)
    pitch = Lw / windows; ww = pitch * 0.72
    piece(0, (pitch - ww) / 2, vb, vt); piece(Lw - (pitch - ww) / 2, Lw, vb, vt)
    for i in range(1, windows):
        piece(i * pitch - (pitch - ww) / 2, i * pitch + (pitch - ww) / 2, vb, vt)
    for i in range(windows):
        u0 = i * pitch + (pitch - ww) / 2
        for k in range(S.rng.integers(1, 4)):       # shards
            e = S.rng.integers(4)
            p = {0: (u0 + S.rng.random() * ww, vb), 1: (u0 + S.rng.random() * ww, vt), 2: (u0, vb + S.rng.random() * wh), 3: (u0 + ww, vb + S.rng.random() * wh)}[e]
            q = (u0 + ww / 2 + S.rng.uniform(-.2, .2), (vb + vt) / 2 + S.rng.uniform(-.2, .2))
            P = np.array([a + eu * uu + (0, vv, 0) + n3 * 0.02 for uu, vv in ((p[0] - 0.14 * (e < 2), p[1] - 0.14 * (e > 1)), (p[0] + 0.14 * (e < 2), p[1] + 0.14 * (e > 1)),
                                                                              (p[0] * 0.55 + q[0] * 0.45, p[1] * 0.55 + q[1] * 0.45))])
            S.surf('dark_metal', P, np.array(((0, 1, 2),)), g=0.0, outward=P.mean(0) - n3)
            S.surf('dark_metal', P, np.array(((2, 1, 0),)), g=0.0, outward=P.mean(0) + n3)

def house(S, x, z0, z1, y0, y1, win_f=0, win_s=0, mat='paint_white', roof=True):
    wall(S, mat, (x, z0), (-x, z0), y0, y1, (0, -1), win_f)
    wall(S, mat, (-x, z1), (x, z1), y0, y1, (0, 1), win_f // 2)
    wall(S, mat, (-x, z0), (-x, z1), y0, y1, (-1, 0), win_s)
    wall(S, mat, (x, z1), (x, z0), y0, y1, (1, 0), win_s)
    if roof:
        S.plate('rust', -x - 0.4, x + 0.4, z0 - 0.4, z1 + 0.4, y1, nx=7, nz_=7, clip=False, ao_bot=0.2)
    S.cbox((0, (y0 + y1) / 2, (z0 + z1) / 2), (x, (y1 - y0) / 2, (z1 - z0) / 2))

def rect_hole(x, z0, z1):
    return lambda px, pz: (np.abs(px) < x) & (pz > z0) & (pz < z1)

def coaming(S, x, z0, z1, y, h=0.8):
    for c, size in (((x, y + h / 2, (z0 + z1) / 2), (0.18, h, z1 - z0)), ((-x, y + h / 2, (z0 + z1) / 2), (0.18, h, z1 - z0)),
                    ((0, y + h / 2, z0), (2 * x + 0.18, h, 0.18)), ((0, y + h / 2, z1), (2 * x + 0.18, h, 0.18))):
        S.box('rust', size, c, g=0.55)
    for s in (-1, 1):
        for z in np.arange(z0 + 1, z1, 2.0):
            S.box('rust', (0.3, h * 0.8, 0.12), (s * (x + 0.2), y + h * 0.4, z), col=False, g=0.4)

# ---------------------------------------------------------------- stern
def stern():
    S = Ship('stern'); m = S.m
    S.hull(-25.0, 25.0, -1)
    # transom
    sec = S.section(25.0)
    loop = np.concatenate([sec * (1, 1), (sec * (-1, 1))[::-1]])
    P = np.array([(x, y, 25.0) for x, y in loop] + [(0, (S.keel(25) + S.top(25)) / 2, 25.25)])
    F = np.array([(i, (i + 1) % len(loop), len(loop)) for i in range(len(loop))])
    S.surf('hull_paint', P, F, ao=1.0, smooth=50, outward=(0, 7, 20))
    S.surf('rust', P - (0, 0, 0.15), F[:, ::-1], ao=0.3, outward=(0, 7, 40), g=0.0)
    S.cbox((0, 7.1, 24.85), (4.6, 1.9, 0.25))
    S.letters('HALCYON', (-3.1, 6.9, 25.27), (1, 0, 0), (0, 1, 0), 1.05)
    S.side_letters(13.0, 6.0, 1.15, -1); S.side_letters(13.0, 6.0, 1.15, 1)
    # decks
    hx, hz0, hz1 = 5.2, -19.5, 3.0
    S.plate('rust', -B, B, -24.0, 25.0, D, hole=rect_hole(hx, hz0, hz1), nx=25, nz_=50, jag=-1, ao_bot=0.25)
    for s in (-1, 1):
        S.cbox((s * (hx + 1.05), D - 0.2, -8.5), (1.05, 0.2, 14.5))
    S.cbox((0, D - 0.2, -21.5), (hx, 0.2, 1.8)); S.cbox((0, D - 0.2, 5.8), (hx, 0.2, 2.6))
    S.cbox((0, D - 0.2, 19.5), (5.5, 0.2, 5.2))
    coaming(S, hx, hz0, hz1, D)
    # a hatch cover torn off and lying across the side deck
    S.box('rust', (5.0, 0.25, 3.2), (7.4, 8.9, -3.0), rot(2, -24) @ rot(1, 14), g=0.6)
    S.box('rust', (4.6, 0.22, 3.0), (-3.6, 4.95, 0.2), rot(0, 5) @ rot(1, 27), g=0.6)
    # hold floor (tween deck) with the breach, tank top below it
    hx0, hx1 = -(B - 0.45), B - 0.45
    S.breach_floor('rust', 4.5, 3.2, hx0, hx1, -23.0, 6.0, 1.15, 1, ao=0.75)
    S.breach_floor('rust', 1.9, 2.75, hx0 + 0.3, hx1 - 0.3, -22.0, 5.0, 0.9, 2, ao=0.45)
    for s in (-1, 1):      # torn girders reaching over the hole
        for k, z in enumerate((-9.8, -5.0)):
            p0 = np.array((s * 6.8, 4.3, z))
            tip = np.array((HOLE[0] + s * 3.3, 5.4 + 0.5 * k, z + s * 0.5))
            m.tube('rust', [p0, (p0 + tip) / 2 + (0, -0.05, 0), tip], (0.18, 0.15, 0.06), 4, True, g=0.1)
    # bulkheads
    for z, jag in ((6.0, False), (-22.5, True)):
        nx, ny = 17, 8
        xs = np.linspace(-1, 1, nx)
        P = []
        for j in range(ny):
            v = j / (ny - 1)
            y = 0.3 + (D - 0.45) * v
            for x in xs:
                yy = y
                if jag:
                    yy = min(y, 3.2 + 3.0 * abs(x) + 1.3 * nz(x * 4, 1, z, 1.0, 61))
                P.append((x * (S.side_x(z, max(yy, 0.4)) - 0.2), yy, z + 0.12 * nz(x * 3, y * 0.6, z, 1.0, 62)))
        P = np.array(P); F = quads_grid(nx, ny)
        c = P[F].mean(1)
        if jag:   # keep the hold readable from the break
            F = F[~((np.abs(c[:, 0]) < 3.0) & (c[:, 1] > 2.6))]
        S.surf('rust', P, F, g=0.1, ao=0.5, outward=(0, 4, z + 5)); S.surf('rust', P, F[:, ::-1], g=0.1, ao=0.5, outward=(0, 4, z - 5))
    S.cbox((0, 4.0, 6.0), (7.0, 4.0, 0.2))
    S.cbox((-5.0, 2.0, -22.5), (2.3, 2.0, 0.2)); S.cbox((5.0, 2.0, -22.5), (2.3, 2.0, 0.2))
    # frames and deck beams
    for z in np.arange(-24.2, 6, 2.1):
        S.rib(z, extend=1.4 if z < -23 else 0.0)
        if z < -19.5:
            m.tube('rust', [(-7.1, D - 0.3, z), (0, D - 0.3 - (0.5 if z < -23 else 0), z), (7.1 - (3 if z < -23 else 0), D - 0.3, z)], 0.13, 4, True, g=0.1, ao=0.5)
    # break: dangling plates, pipes and cable
    for k in range(14):
        x = S.rng.uniform(-6.5, 6.5); y = S.rng.choice((1.9, 4.5, 8.0)); z = -23.6 + S.rng.uniform(-1.0, 0.6)
        if k < 8:
            path = bez((x, y - 0.2, z + 1.5), (x + S.rng.uniform(-1, 1), y - 0.3, z - 1.5), (x + S.rng.uniform(-1.6, 1.6), max(y - S.rng.uniform(1.0, 3.5), 1.6), z - 2.0), 8)
            m.tube('rust', path, S.rng.choice((0.06, 0.1, 0.18)), 5, True, g=0.0)
        else:
            S.box('rust', (S.rng.uniform(1, 2.6), 0.1, S.rng.uniform(1.2, 2.8)), (x, y - 0.5, z - 0.6), rot(1, S.rng.uniform(-30, 30)) @ rot(0, S.rng.uniform(25, 65)), col=False, g=0.1)
    # hold contents: crates stacked against the aft bulkhead; the recorder sits on top
    def crate(c, s, yaw, pitch=0.0, col=True):
        R = rot(1, yaw) @ rot(0, pitch)
        S.box('wood', (s, s, s), c, R, col=col, bev=0.04)
        for ax in (0, 1):
            for a in (-1, 1):
                size = [0.1, 0.1, 0.1]; size[1 - ax] = s * 1.02; size[2] = 0.1
                p = [0.0, 0.0, 0.0]; p[ax] = a * (s / 2 - 0.02)
                for f in (-1, 1):
                    m.box('wood', size, np.array(c) + R @ np.array((p[0], p[1], f * s / 2)), R, bev=0.015, g=0.3, tile=1.0)
    crate((-2.4, 5.2, 0.6), 1.4, 8); crate((-0.9, 5.2, 0.9), 1.4, -5); crate((-1.7, 6.45, 0.7), 1.1, 22)
    crate((3.9, 5.1, 2.0), 1.2, -18); crate((4.9, 5.0, -1.5), 1.0, 30, 6); crate((-5.4, 5.05, -14), 1.1, 15); crate((-5.0, 5.05, -15.4), 1.1, -8)
    crate((5.2, 5.15, -17), 1.3, 41, -4)
    recorder = np.array((-1.7, 7.02, 0.6))
    for k in range(7):
        x = S.rng.choice((-1, 1)) * S.rng.uniform(4.3, 6.2); z = S.rng.uniform(-20, 1)
        m.tube(S.rng.choice(['rust', 'paint_blue', 'paint_red']), [(x, 4.55, z), (x + S.rng.uniform(-.2, .2), 5.5, z + S.rng.uniform(-.2, .2))] if k % 2 else
               [(x, 4.85, z), (x + 0.7, 4.85, z + 0.6)], 0.32, 10, True, g=0.3)
    # deck gear
    for z in (-22.0, 5.2):
        S.pipes_fittings(z)
    for sx in (-3.5, 3.5):
        S.box('rust', (1.8, 0.5, 1.3), (sx, D + 0.25, 5.0), g=0.6)
        m.tube('rust', [(sx - 1.0, D + 0.85, 5.0), (sx + 1.0, D + 0.85, 5.0)], 0.42, 10, True, g=0.5)
    # superstructure
    house(S, 5.4, 8.0, 20.0, D, D + 2.9, win_f=6, win_s=7)
    house(S, 4.6, 9.0, 17.0, D + 2.9, D + 5.6, win_f=6, win_s=5)
    house(S, 4.0, 9.2, 13.6, D + 5.6, D + 8.2, win_f=5, win_s=2)
    for s in (-1, 1):   # bridge wings
        S.box('rust', (2.6, 0.16, 2.2), (s * 5.3, D + 5.6, 10.6), g=0.6)
        S.railing([(s * 4.1, D + 5.7, 9.5), (s * 6.5, D + 5.7, 9.5), (s * 6.5, D + 5.7, 11.7), (s * 4.1, D + 5.7, 11.7)], 0.15)
    S.railing([(x, D + 2.95, 7.7) for x in np.linspace(-5.6, 5.6, 9)])
    for s in (-1, 1):
        S.railing([(s * 5.7, D + 2.95, z) for z in np.linspace(7.7, 20.3, 9)])
    # funnel with red band, leaning a little
    R = rot(2, 7) @ rot(0, 5)
    def funnel_ring(y0, y1, r, mat, ao=1.0):
        sub = Model(5); sub.tile = 2.0
        lathe(sub, mat, [(r, y0), (r, (y0 + y1) / 2), (r, y1)], 18, g=[0.2, 0.2, 0.3])
        for p in sub.parts:
            p['P'] = p['P'] * (0.8, 1, 1.15); p['N'] = norm(p['N'] / (0.8, 1, 1.15))
        m.extend(sub, R, (0, D + 5.6, 15.8))
    funnel_ring(0, 3.2, 1.65, 'hull_paint'); funnel_ring(3.2, 4.3, 1.68, 'paint_red'); funnel_ring(4.3, 5.2, 1.65, 'hull_paint')
    m.tube('rust', [np.array((0, D + 5.6, 15.8)) + R @ np.array((1.32 * math.cos(a), 5.2, 1.9 * math.sin(a))) for a in np.linspace(0, 6.283, 19)], 0.12, 6, False)
    for x in (-0.45, 0.45):
        m.tube('rust', [(x, D + 6, 15.8), np.array((x, D + 5.6, 15.8)) + R @ np.array((0, 5.9, 0))], 0.26, 8, False, ao=0.6)
    S.ccap((0, D + 6, 15.8), np.array((0, D + 5.6, 15.8)) + R @ np.array((0, 5.0, 0)), 1.6)
    # ventilator cowls
    for x, z in ((-3.4, 18.5), (3.4, 18.5), (3.2, 15.2)):
        y = D + 2.9 if z > 17 else D + 5.6
        m.tube('paint_white', [(x, y, z), (x, y + 1.3, z), (x, y + 1.75, z - 0.25), (x, y + 1.85, z - 0.7)], (0.3, 0.3, 0.36, 0.5), 10, False, g=0.4)
    # mast above the bridge
    mtop = np.array((0.5, D + 15.0, 12.6))
    m.tube('rust', [(0, D + 8.2, 11.8), mtop], (0.26, 0.13), 8, True, g=0.3)
    m.tube('rust', [(-2.4, D + 12.2, 12.3), (2.8, D + 12.0, 12.3)], 0.09, 5, True, g=0.3)
    for p in ((-2.4, D + 12.2, 12.3), (2.8, D + 12.0, 12.3)):
        m.tube('rust', [p, (p[0] * 1.6, D + 8.4, 13.2)], 0.028, 3, False)
    m.tube('rust', bez(mtop, mtop + (-4, -9, -1), (-7.2, D + 0.9, 6.0), 10), 0.03, 3, False)
    m.tube('rust', bez((-2.4, D + 12.2, 12.3), (-7, D + 2, 7), (-8.2, D - 2.5, 2.0), 10), 0.03, 3, False)
    S.ccap((0, D + 8.2, 11.8), mtop, 0.35)
    # railings along the main deck
    for s in (-1, 1):
        zs = np.linspace(-23, 24.5, 34)
        S.railing([(s * (S.side_x(z, D + 1) - 0.1), D + 1.0, z) for z in zs], 0.3, 0.8)
    S.railing([(x, D + 1.0, 24.8) for x in np.linspace(-4.5, 4.5, 8)], 0.2, 0.8)
    # rusticles from gunwales, transom, roof edges
    for k in range(195):
        z = S.rng.uniform(-23.5, 24.5); s = S.rng.choice((-1, 1))
        y = D + 1.0 if k % 4 else 4.6 + S.rng.uniform(-0.2, 0.2)
        S.rusticle((s * (S.side_x(z, y) + 0.1), y - 0.02, z), S.rng.uniform(0.25, 1.5) * (1 if k % 4 else 0.5), S.rng.uniform(0.04, 0.11))
    for k in range(60):
        S.rusticle((S.rng.uniform(-5.6, 5.6), D + 2.85, S.rng.choice((7.6, 20.4))), S.rng.uniform(0.2, 0.9), 0.05)
    for k in range(30):
        S.rusticle((S.rng.uniform(-5.0, 5.0), D - 0.14, S.rng.choice((hz0 - 0.3, hz1 + 0.3))), S.rng.uniform(0.2, 0.8), 0.05)
    # propeller, shaft, rudder
    hub = np.array((0, 2.3, 22.6))
    m.tube('rust', [(0, 2.3, 17.5), hub], 0.3, 8, False, g=0.4)
    m.tube('rust', [hub, hub + (0, 0, 1.0)], (0.55, 0.25), 10, True, g=0.3)
    for k in range(4):
        a = k * 1.5708 + 0.5
        u = np.linspace(0, 1, 9)
        rows = []
        for t in u:
            r = 0.4 + 2.0 * t
            chord = 1.25 * math.sin(math.pi * min(t * 0.82 + 0.15, 1)) ** 0.7 + 0.05
            for c in (-0.5, -0.17, 0.17, 0.5):
                ang = a + c * chord / r
                rows.append(hub + (math.cos(ang) * r, math.sin(ang) * r, 0.5 + c * chord * 0.55 * (1 - 0.4 * t)))
        P = np.array(rows); F = quads_grid(4, len(u))
        S.surf('rust', P, F, g=0.25, outward=P.mean(0) - (0, 0, 3)); S.surf('rust', P + (0, 0, 0.09), F[:, ::-1], g=0.25, outward=P.mean(0) + (0, 0, 3))
    S.ccap(hub + (0, -1, 0.4), hub + (0, 1, 0.4), 2.0)
    S.box('hull_red', (0.35, 4.6, 1.7), (0, 2.6, 24.9), rot(1, 16), g=0.4)
    # keel/ bottom collider below the lower floor
    S.cbox((0, 0.4, -12), (6.8, 0.5, 2.0)); S.cbox((0, 0.4, 7.5), (6.8, 0.5, 9.5))
    piece = np.array((HOLE[0], 2.15, HOLE[1]))
    return S, {'pt_recorder': recorder, 'pt_piece': piece}

# ---------------------------------------------------------------- bow
def bow():
    S = Ship('bow'); m = S.m
    S.hull(-22.5, 22.5, +1, 2.2)
    S.side_letters(-13.5, 6.4, 1.25, -1); S.side_letters(-13.5, 6.4, 1.25, 1)
    S.plate('rust', -B, B, -12.0, 21.0, D, hole=rect_hole(5.0, -7.0, 16.0), nx=25, nz_=34, jag=1, ao_bot=0.25)
    # forecastle deck
    zs = np.linspace(-22.3, -12.0, 14); P = []
    for z in zs:
        lim = max(S.side_x(z, S.deck(z)) - 0.14, 0.05)
        for u in np.linspace(-1, 1, 13):
            P.append((u * lim, S.deck(z), z))
    S.slab('rust', 'rust', np.array(P), quads_grid(13, len(zs)), 0.14, 1.0, 0.25)
    for z in (-19.5, -15.5):
        S.cbox((0, S.deck(z) - 0.2, z), (S.beam(z) * 0.85, 0.25, 2.0))
    wall(S, 'paint_white', (6.6, -12.0), (-6.6, -12.0), D, 10.5, (0, 1), 5, wh=0.9, wy=0.5)
    S.cbox((0, 9.3, -12.1), (6.6, 1.3, 0.2))
    S.cbox((0, D - 0.2, -10), (7.0, 0.2, 2.0))
    for s in (-1, 1):
        S.cbox((s * 6.2, D - 0.2, 7), (1.2, 0.2, 14))
    coaming(S, 5.0, -7.0, 16.0, D)
    S.box('rust', (9.6, 0.25, 4.0), (0.3, D + 1.0, 13.6), rot(1, 7) @ rot(0, 3), g=0.6)
    # inner floor, bulkhead, frames
    S.plate('rust', -B + 0.4, B - 0.4, -12, 20.5, 1.6, nx=9, nz_=18, jag=1, ao_top=0.45, ao_bot=0.3)
    S.cbox((0, 1.4, 4), (6.8, 0.3, 16))
    for z in np.arange(-11, 24.6, 2.1):
        S.rib(z, extend=1.3 if z > 22 else 0.0)
        if z > 16:
            m.tube('rust', [(-7.1, D - 0.3, z), (0, D - 0.4, z), (7.1 - (4 if z > 22 else 0), D - 0.3, z)], 0.13, 4, True, g=0.1, ao=0.5)
    for k in range(10):
        x = S.rng.uniform(-6.5, 6.5); y = S.rng.choice((1.6, 8.0)); z = 21.0 + S.rng.uniform(-0.5, 1.0)
        path = bez((x, y - 0.2, z - 1.5), (x + S.rng.uniform(-1, 1), y - 0.3, z + 1.5), (x + S.rng.uniform(-1.6, 1.6), max(y - S.rng.uniform(1, 3.5), 1.2), z + 2.2), 8)
        m.tube('rust', path, S.rng.choice((0.06, 0.1, 0.18)), 5, True, g=0.0)
    # cargo mast (snapped) with boom, windlass, anchors
    m.tube('rust', [(0, D, -9.5), (0.4, D + 7.5, -9.3)], (0.42, 0.28), 10, True, g=0.3)
    m.tube('rust', [(0.5, D + 7.2, -9.0), (4.8, D + 1.3, 7.0)], 0.22, 8, True, g=0.4)
    for p in ((-7.0, D + 1, -3), (7.0, D + 1, -3)):
        m.tube('rust', [(0.4, D + 7.4, -9.3), p], 0.035, 3, False)
    S.ccap((0, D, -9.5), (0.4, D + 7.5, -9.3), 0.45); S.ccap((0.5, D + 7.2, -9.0), (4.8, D + 1.3, 7.0), 0.3)
    for sx in (-1.6, 1.6):
        S.box('rust', (1.5, 0.6, 1.4), (sx, S.deck(-17) + 0.3, -17), g=0.6)
        m.tube('rust', [(sx - 0.8, S.deck(-17) + 0.85, -17), (sx + 0.8, S.deck(-17) + 0.85, -17)], 0.4, 10, True, g=0.5)
    for s in (-1, 1):
        z = -18.5; x = s * (S.side_x(z, 8.6) + 0.25)
        m.tube('rust', [(x, 9.4, z), (x + s * 0.1, 7.2, z + 0.3)], 0.18, 8, True, g=0.3)
        m.tube('rust', bez((x, 7.9, z - 0.8), (x + s * 0.3, 6.5, z + 0.3), (x, 7.9, z + 1.4), 8), 0.16, 6, True, g=0.3)
        m.tube('rust', bez((s * 1.6, S.deck(-17) + 0.6, -17.6), (x * 0.9, S.deck(z) + 0.9, z), (x, 9.3, z), 9), 0.1, 5, True)
        S.railing([(s * (S.side_x(z, S.top(z)) - 0.1), S.top(z), z) for z in np.linspace(-22.0, -12.3, 9)], 0.25, 0.8)
        S.railing([(s * (S.side_x(z, D + 1) - 0.1), D + 1.0, z) for z in np.linspace(-11.6, 20, 24)], 0.35, 0.8)
    m.tube('rust', [(0, S.top(-22.4) - 1.4, -22.5), (0, S.top(-22.4) + 2.6, -22.7)], (0.14, 0.08), 6, True)
    S.pipes_fittings(-9); S.pipes_fittings(18.5)
    # hatch beams across the open hold, a cover hanging by one edge, cargo jammed inside
    for z in (-3.0, 1.5, 6.0, 11.0):
        S.box('rust', (10.2, 0.45, 0.3), (0, D - 0.1, z), col=False, g=0.4)
    S.box('rust', (4.6, 0.22, 5.0), (-3.0, D - 1.5, -1.0), rot(2, -38), col=False, g=0.4)
    for k in range(12):
        x = S.rng.uniform(-6, 3); z = S.rng.uniform(-6, 15)
        S.box(str(S.rng.choice(['wood', 'wood', 'paint_blue', 'paint_red'])), S.rng.uniform(1.0, 2.2, 3), (x - 1.0, S.rng.uniform(2.3, 6.0), z),
              rot(1, S.rng.uniform(0, 90)) @ rot(2, S.rng.uniform(-30, 30)), col=False, g=0.2)
    for x in (-6.3, 6.3):
        m.tube('rust', [(x, D + 0.45, -9), (x, D + 0.45, 18)], 0.16, 7, True, g=0.5)
    for k in range(170):
        z = S.rng.uniform(-21.5, 21.5); s = S.rng.choice((-1, 1))
        y = S.top(z) if k % 3 else 4.6
        S.rusticle((s * (S.side_x(z, y) + 0.1), y - 0.02, z), S.rng.uniform(0.25, 1.3), S.rng.uniform(0.04, 0.1))
    return S, {}

# ---------------------------------------------------------------- placement in the world
def transform(kind, S):
    """returns (R, t): world = R @ local + t"""
    if kind == 'stern':
        x, z, hd = L.STERN
        return rot(1, -hd), np.array((x, -119.0, z))
    x, z, hd = L.BOWP
    R = rot(1, -hd) @ rot(2, 78) @ rot(0, -3)
    V = S.m.verts() @ R.T
    y = -117.2 - 1.3 - np.percentile(V[:, 1], 1)
    mid = (V.min(0) + V.max(0)) / 2
    return R, np.array((x - mid[0], y, z - mid[2]))

def build():
    g = GLB()
    cols = []; marks = {}; tris = {}
    scale_g = 0.55
    for kind, fn in (('stern', stern), ('bow', bow)):
        S, pts = fn()
        R, t = transform(kind, S)
        # rusticles must hang downward even on the half lying on its side: they were built in ship space
        prims = []
        for p in S.m.merged():
            q = dict(p); q['P'] = p['P'] @ R.T; q['N'] = p['N'] @ R.T
            q['C'] = p['C'].copy(); q['C'][:, 1] *= scale_g
            prims.append(q)
        g.add('wreck_' + kind, prims, translation=t)
        tris[kind] = sum(len(p['F']) for p in prims)
        for k, v in pts.items():
            w = R @ v + t
            g.add(k, [], translation=w)
            marks[k] = [round(float(a), 3) for a in w]
        for c in S.col:
            if c[0] == 'box':
                _, ce, half, Rb = c
                cols.append({'type': 'box', 'c': (R @ ce + t).round(3).tolist(), 'half': half.round(3).tolist(),
                             'q': Rotation.from_matrix(R @ Rb).as_quat().round(5).tolist()})
            else:
                _, a, b, r = c
                cols.append({'type': 'capsule', 'a': (R @ a + t).round(3).tolist(), 'b': (R @ b + t).round(3).tolist(), 'r': round(float(r), 3)})
        V = S.m.verts() @ R.T + t
        marks[kind + '_bounds'] = [V.min(0).round(2).tolist(), V.max(0).round(2).tolist()]
    g.save(os.path.join(OUT, 'wreck.glb'))
    json.dump({'colliders': cols, 'marks': marks, 'tris': tris}, open(os.path.join(CACHE, 'wreck_colliders.json'), 'w'))
    print('wreck tris', tris, 'colliders', len(cols), marks)

if __name__ == '__main__':
    build()
