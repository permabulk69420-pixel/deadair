"""Small mesh kit for the animals: lofts, normals, AO, GLB writer, software preview renderer.
Axes are glTF/Godot: Y up, metres. Colours: R=AO, G=flex, B=paint, A=glow."""
import json, struct, math, os
import numpy as np

OUT = "/home/claude/deep/world"
PREVIEW = "/home/claude/work/deep/life/out"


def sm(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def pchip(pts):
    """monotone cubic through (x,y) control points"""
    x = np.array([p[0] for p in pts], float)
    y = np.array([p[1] for p in pts], float)
    h = np.diff(x); d = np.diff(y) / h
    m = np.zeros_like(y)
    m[0], m[-1] = d[0], d[-1]
    for i in range(1, len(x) - 1):
        if d[i - 1] * d[i] > 0:
            w1 = 2 * h[i] + h[i - 1]; w2 = h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    def f(q):
        q = np.clip(q, x[0], x[-1])
        i = np.clip(np.searchsorted(x, q, side="right") - 1, 0, len(x) - 2)
        t = (q - x[i]) / h[i]
        t2 = t * t; t3 = t2 * t
        return (2*t3-3*t2+1)*y[i] + (t3-2*t2+t)*h[i]*m[i] + (-2*t3+3*t2)*y[i+1] + (t3-t2)*h[i]*m[i+1]
    return f


def hash3(p):
    n = np.sin(p @ np.array([127.1, 311.7, 74.7])) * 43758.5453
    return n - np.floor(n)


def noise(p, scale=1.0):
    p = np.atleast_2d(p) * scale
    i = np.floor(p); f = p - i
    f = f * f * (3 - 2 * f)
    r = 0.0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                w = (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2])
                r = r + w * hash3(i + np.array([dx, dy, dz]))
    return r


class Mesh:
    def __init__(self):
        self.v = []; self.c = []; self.t = []; self.n = 0

    def add(self, verts, tris, col=None, orient=None):
        """orient: 'vol' flips closed parts so the normals face out"""
        verts = np.asarray(verts, float).reshape(-1, 3)
        tris = np.asarray(tris, int).reshape(-1, 3)
        if col is None:
            col = np.tile([1.0, 0, 0, 0], (len(verts), 1))
        col = np.asarray(col, float)
        if col.ndim == 1:
            col = np.tile(col, (len(verts), 1))
        # drop degenerate triangles (collapsed poles)
        a, b, c = verts[tris[:, 0]], verts[tris[:, 1]], verts[tris[:, 2]]
        area = np.linalg.norm(np.cross(b - a, c - a), axis=1)
        tris = tris[area > 1e-10]
        if orient == "vol":
            m = verts.mean(0)
            a, b, c = verts[tris[:, 0]] - m, verts[tris[:, 1]] - m, verts[tris[:, 2]] - m
            if np.sum(a * np.cross(b, c)) < 0:
                tris = tris[:, [0, 2, 1]]
        self.v.append(verts); self.c.append(col.copy()); self.t.append(tris + self.n)
        self.n += len(verts)

    def arrays(self):
        v = np.concatenate(self.v); c = np.concatenate(self.c); t = np.concatenate(self.t)
        used = np.zeros(len(v), bool); used[t] = True
        remap = np.cumsum(used) - 1
        return v[used], np.clip(c[used], 0, 1), remap[t]


def stitch(sa, ia, sb, ib, closed=True):
    """triangles between two rings; sa/sb are increasing ring parameters in [0,1), ia/ib vertex indices"""
    sa = list(sa); sb = list(sb); ia = list(ia); ib = list(ib)
    if closed:
        sa.append(sa[0] + 1); ia.append(ia[0])
        sb.append(sb[0] + 1); ib.append(ib[0])
    i = j = 0; tris = []
    while i < len(sa) - 1 or j < len(sb) - 1:
        if j >= len(sb) - 1 or (i < len(sa) - 1 and sa[i + 1] <= sb[j + 1]):
            tris.append((ia[i], ia[i + 1], ib[j])); i += 1
        else:
            tris.append((ia[i], ib[j + 1], ib[j])); j += 1
    return tris


def loft(rings, params=None, closed=True, cap0=True, cap1=True):
    """rings: list of (n_i,3). Returns verts, tris. Caps are centroid fans."""
    if params is None:
        params = [np.arange(len(r)) / (len(r) if closed else max(len(r) - 1, 1)) for r in rings]
    verts = []; idx = []; n = 0
    for r in rings:
        verts.append(np.asarray(r, float)); idx.append(np.arange(n, n + len(r))); n += len(r)
    tris = []
    for k in range(len(rings) - 1):
        tris += stitch(params[k], idx[k], params[k + 1], idx[k + 1], closed)
    for cap, k in ((cap0, 0), (cap1, len(rings) - 1)):
        if cap:
            verts.append(np.asarray(rings[k]).mean(0)[None]); c = n; n += 1
            ids = idx[k]
            m = len(ids) if closed else len(ids) - 1
            for q in range(m):
                a, b = ids[q], ids[(q + 1) % len(ids)]
                tris.append((b, a, c) if k == 0 else (a, b, c))
    return np.concatenate(verts), np.array(tris)


def dome(centre, normal, radius, height, sides=7, sink=0.3):
    """little bump: verts, tris (normals out along `normal`)"""
    n = np.asarray(normal, float); n /= np.linalg.norm(n)
    a = np.cross(n, [0.3, 0.9, 0.31]); a /= np.linalg.norm(a)
    b = np.cross(n, a)
    ang = np.arange(sides) / sides * 2 * math.pi
    ring = lambda r, h: centre + np.outer(np.cos(ang) * r, a) + np.outer(np.sin(ang) * r, b) + n * h
    rings = [ring(radius * 1.15, -height * sink), ring(radius * 0.72, height * 0.68), ]
    v, t = loft(rings, cap0=False, cap1=False)
    top = len(v)
    v = np.vstack([v, centre + n * height])
    t = list(t) + [(sides + q, sides + (q + 1) % sides, top) for q in range(sides)]
    t = np.array(t)
    # face outwards
    p = v[t]
    fn = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    if np.sum(fn @ n) < 0:
        t = t[:, [0, 2, 1]]
    return v, t


def vnormals(v, t):
    p = v[t]
    fn = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    ln = np.linalg.norm(fn, axis=1, keepdims=True)
    fn = fn / np.maximum(ln, 1e-12)
    out = np.zeros_like(v)
    for k in range(3):
        e1 = p[:, (k + 1) % 3] - p[:, k]; e2 = p[:, (k + 2) % 3] - p[:, k]
        e1 /= np.maximum(np.linalg.norm(e1, axis=1, keepdims=True), 1e-12)
        e2 /= np.maximum(np.linalg.norm(e2, axis=1, keepdims=True), 1e-12)
        ang = np.arccos(np.clip(np.sum(e1 * e2, 1), -1, 1))
        np.add.at(out, t[:, k], fn * ang[:, None])
    l = np.linalg.norm(out, axis=1, keepdims=True)
    out = np.where(l > 1e-9, out / np.maximum(l, 1e-9), [0, 1, 0])
    return out


def ao(v, t, n, dist, rays=32, strength=0.9, seed=3):
    import bpy  # makes mathutils importable
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector
    tree = BVHTree.FromPolygons([tuple(p) for p in v], [tuple(int(i) for i in f) for f in t])
    rng = np.random.default_rng(seed)
    d = rng.normal(size=(rays, 3)); d /= np.linalg.norm(d, axis=1, keepdims=True)
    res = np.ones(len(v))
    for i in range(len(v)):
        nn = n[i]
        dd = d * np.sign(d @ nn)[:, None] + nn * 0.35
        dd /= np.linalg.norm(dd, axis=1, keepdims=True)
        o = Vector((v[i] + nn * dist * 0.02).tolist())
        occ = 0.0
        for r in dd:
            hit = tree.ray_cast(o, Vector(r.tolist()), dist)
            if hit[0] is not None:
                occ += 1 - 0.6 * hit[3] / dist
        res[i] = 1 - strength * occ / rays
    return np.clip(res, 0.05, 1)


def write_glb(path, meshes):
    """meshes: list of dict(name, material, v, n, c, t, double)"""
    bin_ = bytearray(); views = []; accs = []
    gm = []; mats = []; nodes = []
    def acc(arr, ctype, typ, target, minmax=False):
        while len(bin_) % 4: bin_.append(0)
        raw = arr.tobytes()
        views.append({"buffer": 0, "byteOffset": len(bin_), "byteLength": len(raw), "target": target})
        bin_.extend(raw)
        a = {"bufferView": len(views) - 1, "componentType": ctype, "count": len(arr), "type": typ}
        if minmax:
            a["min"] = arr.min(0).tolist(); a["max"] = arr.max(0).tolist()
        accs.append(a); return len(accs) - 1
    for m in meshes:
        attrs = {"POSITION": acc(m["v"].astype("<f4"), 5126, "VEC3", 34962, True),
                 "NORMAL": acc(m["n"].astype("<f4"), 5126, "VEC3", 34962),
                 "COLOR_0": acc(m["c"].astype("<f4"), 5126, "VEC4", 34962)}
        wide = len(m["v"]) > 65535
        ix = acc(m["t"].astype("<u4" if wide else "<u2").reshape(-1), 5125 if wide else 5123, "SCALAR", 34963)
        mats.append({"name": m["material"], "doubleSided": bool(m.get("double", False)),
                     "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0, "roughnessFactor": 0.7}})
        gm.append({"name": m["name"], "primitives": [{"attributes": attrs, "indices": ix, "material": len(mats) - 1}]})
        nodes.append({"name": m["name"], "mesh": len(gm) - 1})
    while len(bin_) % 4: bin_.append(0)
    j = {"asset": {"version": "2.0", "generator": "life"}, "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}],
         "nodes": nodes, "meshes": gm, "materials": mats, "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": len(bin_)}]}
    js = json.dumps(j, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(js) + len(bin_)))
        f.write(struct.pack("<II", len(js), 0x4E4F534A)); f.write(js)
        f.write(struct.pack("<II", len(bin_), 0x004E4942)); f.write(bin_)
    os.replace(tmp, path)


def finish(mesh, name, material=None, ao_dist=0.0, ao_mul=None, double=False, rays=24):
    v, c, t = mesh.arrays()
    n = vnormals(v, t)
    if ao_dist:
        c[:, 0] = np.clip(c[:, 0] * ao(v, t, n, ao_dist, rays=rays), 0, 1)
    d = dict(name=name, material=material or name, v=v, n=n, c=c, t=t, double=double)
    print(f"{name}: {len(t)} tris, {len(v)} verts, bbox {np.round(v.min(0),2)} {np.round(v.max(0),2)}")
    return d


# ---------------------------------------------------------------- preview

def look(eye, target, up=(0, 1, 0)):
    f = np.asarray(target, float) - eye; f /= np.linalg.norm(f)
    r = np.cross(f, up); r /= np.linalg.norm(r)
    u = np.cross(r, f)
    return np.stack([r, u, f])


def render(meshes, az, el, dist=None, size=(900, 560), fov=40, target=None, mode="lit", double=None, ss=2,
           dark=(0.055, 0.07, 0.09), pale=(0.66, 0.70, 0.70), glow=(0.3, 0.9, 1.0), fog=0.008, rot=None):
    """az 0 = looking at the nose (camera on -Z), 90 = from +X side; el>0 from above."""
    from PIL import Image
    W, H = size[0] * ss, size[1] * ss
    allv = np.concatenate([m["v"] for m in meshes])
    if target is None:
        target = (allv.min(0) + allv.max(0)) / 2
    radius = np.linalg.norm(allv.max(0) - allv.min(0)) / 2
    if dist is None:
        dist = radius / math.tan(math.radians(fov) / 2) * 1.05
    a, e = math.radians(az), math.radians(el)
    eye = np.asarray(target) + dist * np.array([math.sin(a) * math.cos(e), math.sin(e), -math.cos(a) * math.cos(e)])
    up = (0, 0, -1) if abs(el) > 85 else (0, 1, 0)
    if abs(el) > 85:
        up = (-1, 0, 0) if rot is None else rot
    M = look(eye, target, up)
    fl = (W / 2) / math.tan(math.radians(fov) / 2)
    # background: sunlit blue above to deep blue-black below
    yy = (np.arange(H) - H / 2) / fl
    dirs_y = M[2][1] - yy * M[1][1]
    k = sm(-0.9, 0.9, dirs_y)[:, None]
    bg = (1 - k) * np.array([0.005, 0.02, 0.05]) + k * np.array([0.08, 0.34, 0.50])
    img = np.repeat(bg[:, None, :], W, 1).astype(np.float32)
    zb = np.full((H, W), np.inf, np.float32)
    sun = np.array([0.25, 0.93, -0.2]); sun /= np.linalg.norm(sun)
    for m in meshes:
        v, n, c, t = m["v"], m["n"], m["c"], m["t"]
        cam = (v - eye) @ M.T
        z = np.maximum(cam[:, 2], 1e-3)
        sx = W / 2 + fl * cam[:, 0] / z
        sy = H / 2 - fl * cam[:, 1] / z
        two = m.get("double", False) if double is None else double
        for tri in t:
            x = sx[tri]; y = sy[tri]
            if cam[tri, 2].min() < 0.01: continue
            area = (x[1]-x[0])*(y[2]-y[0]) - (x[2]-x[0])*(y[1]-y[0])
            if abs(area) < 1e-9: continue
            if area > 0 and not two: continue      # back face (screen y is down)
            x0 = max(int(x.min()), 0); x1 = min(int(x.max()) + 2, W)
            y0 = max(int(y.min()), 0); y1 = min(int(y.max()) + 2, H)
            if x1 <= x0 or y1 <= y0: continue
            px = np.arange(x0, x1) + 0.5; py = (np.arange(y0, y1) + 0.5)[:, None]
            w0 = ((x[2]-x[1])*(py-y[1]) - (y[2]-y[1])*(px-x[1])) / area
            w1 = ((x[0]-x[2])*(py-y[2]) - (y[0]-y[2])*(px-x[2])) / area
            w2 = 1 - w0 - w1
            ins = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
            if not ins.any(): continue
            iz = w0 / z[tri[0]] + w1 / z[tri[1]] + w2 / z[tri[2]]
            zz = 1 / np.where(np.abs(iz) < 1e-9, 1e-9, iz)
            sub = zb[y0:y1, x0:x1]
            ok = ins & (zz < sub)
            if not ok.any(): continue
            b = np.stack([w0[ok] / z[tri[0]], w1[ok] / z[tri[1]], w2[ok] / z[tri[2]]], 1) * zz[ok][:, None]
            nn = b @ n[tri]; nn /= np.linalg.norm(nn, axis=1, keepdims=True) + 1e-9
            col = b @ c[tri]
            pos = b @ v[tri]
            if two:
                flip = np.sum(nn * (eye - pos), 1) < 0
                nn[flip] *= -1
            base = np.outer(1 - col[:, 2], dark) + np.outer(col[:, 2], pale)
            diff = np.clip(nn @ sun, 0, 1)
            amb = 0.36 + 0.42 * sm(-1, 1, nn[:, 1])
            light = np.outer(amb, [0.55, 0.8, 1.0]) + np.outer(diff * 1.25, [0.8, 0.95, 1.0])
            out = base * light * (0.25 + 0.75 * col[:, 0:1])
            vd = eye - pos; dd = np.linalg.norm(vd, axis=1); vd /= dd[:, None]
            hv = vd + sun; hv /= np.linalg.norm(hv, axis=1, keepdims=True)
            out += (np.clip(np.sum(nn * hv, 1), 0, 1) ** 30 * 0.12 * col[:, 0])[:, None]
            out += np.outer(col[:, 3], glow)
            if mode == "g":
                out = np.stack([col[:, 1], 0.2 + 0.5 * diff, 1 - col[:, 1]], 1)
            if mode == "b":
                out = np.repeat((0.08 + 0.85 * col[:, 2])[:, None], 3, 1) * (0.6 + 0.4 * diff)[:, None]
            if mode == "clay":
                out = light * 0.45 * (0.3 + 0.7 * col[:, 0:1])
            f = 1 - np.exp(-fog * dd)
            out = out * (1 - f[:, None]) + np.array([0.03, 0.17, 0.28]) * f[:, None]
            sub[ok] = zz[ok]
            img[y0:y1, x0:x1][ok] = out
    img = np.clip(img, 0, 1) ** (1 / 1.6)
    im = Image.fromarray((img * 255).astype(np.uint8)).resize(size, Image.LANCZOS)
    return im


def sheet(images, path, cols=2):
    from PIL import Image
    w, h = images[0].size
    rows = math.ceil(len(images) / cols)
    s = Image.new("RGB", (cols * w + cols - 1, rows * h + rows - 1), (255, 255, 255))
    for i, im in enumerate(images):
        s.paste(im, ((i % cols) * (w + 1), (i // cols) * (h + 1)))
    s.save(path)


# ---------------------------------------------------------------- shared shapes

def spline(ts, pts):
    pts = np.asarray(pts, float)
    fs = [pchip(list(zip(ts, pts[:, k]))) for k in range(pts.shape[1])]
    return lambda t: np.stack([f(t) for f in fs], -1)


def frames(path):
    """parallel transport frames along a polyline: tangent, a, b"""
    T = np.gradient(path, axis=0); T /= np.linalg.norm(T, axis=1, keepdims=True)
    a = np.cross(T[0], [1.0, 0, 0] if abs(T[0][0]) < .9 else [0, 1.0, 0]); a /= np.linalg.norm(a)
    A = []
    for t in T:
        a = a - t * (a @ t); a /= np.linalg.norm(a); A.append(a.copy())
    A = np.array(A)
    return T, A, np.cross(T, A)


def tube(path, ra, rb, sides, up=None, cap0=True, cap1=True):
    """elliptic tube; if up given the `a` axis stays near it. returns verts, tris"""
    T, A, B = frames(path)
    if up is not None:
        A = np.asarray(up, float)[None] - T * (T @ np.asarray(up, float))[:, None]
        A /= np.linalg.norm(A, axis=1, keepdims=True); B = np.cross(T, A)
    ang = np.arange(sides) / sides * 2 * math.pi
    rings = [p + np.outer(np.cos(ang) * r0, a) + np.outer(np.sin(ang) * r1, b) for p, a, b, r0, r1 in zip(path, A, B, ra, rb)]
    return loft(rings, cap0=cap0, cap1=cap1)


def ringcol(nrings, sides, per_ring, caps=2):
    """per_ring: (nrings,4) -> colours matching loft() of equal rings plus caps"""
    c = np.repeat(per_ring, sides, axis=0)
    ext = [per_ring[0], per_ring[-1]][:caps]
    return np.vstack([c] + [e[None] for e in ext])


AIR_U = np.array([0, .035, .12, .28, .48, .70, .88, 1.0])


def airfoil(u):
    return 5 * (0.2969 * np.sqrt(u) - 0.126 * u - 0.3516 * u**2 + 0.2843 * u**3 - 0.1015 * u**4)


def wing_ring(le, te, nrm, thick_top, thick_bot=None, us=AIR_U):
    """closed section from leading to trailing point. returns points, info (u, side)"""
    thick_bot = thick_top if thick_bot is None else thick_bot
    info = [(u, 1) for u in us] + [(u, -1) for u in us[1:]][::-1]
    pts = np.array([le + (te - le) * u + np.asarray(nrm) * side * ((thick_top if side > 0 else thick_bot) * airfoil(u) + (.002 if u == 1 else 0)) for u, side in info])
    return pts, np.array(info, float)


def paddle(mesh, path_pts, ts_ctrl, chords, thick, stations, us, colfn, mirror=1, aft_dir=(0, 0, 1.0), knobs=None):
    """a flipper: spine spline, chord points towards aft_dir. colfn(t, pts, info) -> (n,4)"""
    P = spline(ts_ctrl, path_pts); C = pchip(list(zip(ts_ctrl, chords)))
    rings = []; cols = []
    for t in stations:
        p = P(t)
        d = P(min(t + .01, 1)) - P(max(t - .01, 0)); d /= np.linalg.norm(d)
        aft = np.array(aft_dir, float); aft -= d * (aft @ d); aft /= np.linalg.norm(aft)
        nrm = np.cross(aft, d); nrm /= np.linalg.norm(nrm)
        if nrm[1] < 0: nrm = -nrm
        c = float(C(t))
        pts, info = wing_ring(p - aft * c * .45, p + aft * c * .55, nrm, thick * (1 - .7 * t), us=us)
        cols.append(colfn(t, pts, info))
        pts = pts.copy(); pts[:, 0] *= mirror
        rings.append(pts)
    v, tr = loft(rings)
    mesh.add(v, tr, np.vstack(cols + [cols[0].mean(0)[None], cols[-1].mean(0)[None]]), orient="vol")


def preview(meshes, path, views=None, size=(620, 420), b_view=True, g_view=True, **kw):
    views = views or [(90, 8), (0, -89.9), (0, 89.9), (40, 22), (140, -30), (10, 0)]
    ims = []
    for az, el in views:
        ims.append(render(meshes, az, el, size=size, **kw))
    if b_view:
        ims.append(render(meshes, views[3][0], views[3][1], size=size, mode="b", **kw))
    if g_view:
        ims.append(render(meshes, views[3][0], views[3][1], size=size, mode="g", **kw))
    sheet(ims, path, cols=2)
