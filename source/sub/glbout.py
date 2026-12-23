"""Builder buffers -> welded meshes with vertex-colour masks and lightmap UVs -> glb."""
import json, math, struct, time, pickle, os
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from scipy.ndimage import map_coordinates

MATS = ['sub_paint', 'sub_white', 'sub_orange', 'sub_antifoul', 'sub_pad', 'sub_rubber', 'sub_dark', 'sub_steel', 'sub_brass', 'sub_decal', 'sub_alien']

def collect(b):
    """(node, mat) -> corner arrays."""
    out = {}
    for (node, mat), buf in b.bufs.items():
        out[node, mat] = dict(P=np.array(buf.P), N=np.array(buf.N), UV=np.array(buf.UV), W=np.array(buf.W),
                              E=np.array(buf.E), prim=np.repeat(np.array(buf.prim), 3), scale=np.repeat(np.array(buf.scale), 3))
    return out

def xform(M, P):
    return P @ M[:3, :3].T + M[:3, 3]

# ---------------------------------------------------------------- AO + wear
def _hemi(n, k=28):
    i = np.arange(k) + 0.5
    r = np.sqrt(i / k); phi = i * 2.399963
    return np.stack([r * np.cos(phi), r * np.sin(phi), np.sqrt(1 - r * r)], 1)

DIRS = _hemi(28)

def _vnoise(P, f):
    q = P * f
    s = np.sin(q[:, 0] * 1.7 + np.sin(q[:, 1] * 2.3)) + np.sin(q[:, 1] * 1.9 + np.sin(q[:, 2] * 2.9)) + np.sin(q[:, 2] * 2.1 + np.sin(q[:, 0] * 1.3))
    return s / 3.0

def ambient_occlusion(P, N, tree, dist=0.14):
    """Per corner; rays start pulled toward the triangle centroid so corners buried in neighbours do not go black."""
    tri = P.reshape(-1, 3, 3)
    cen = np.repeat(tri.mean(axis=1), 3, axis=0)
    d = cen - P
    l = np.linalg.norm(d, axis=1, keepdims=True)
    O = P + d / (l + 1e-12) * np.minimum(l * 0.3, 0.006) + N * 0.0015
    key = np.round(np.concatenate([O, N], 1) * 2000).astype(np.int64)
    uniq, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    res = np.empty(len(first))
    cast = tree.ray_cast
    for j, i in enumerate(first):
        n = N[i]
        a = np.array((1.0, 0, 0)) if abs(n[0]) < 0.9 else np.array((0, 1.0, 0))
        t = np.cross(n, a); t /= np.linalg.norm(t); bt = np.cross(n, t)
        D = DIRS[:, 0:1] * t + DIRS[:, 1:2] * bt + DIRS[:, 2:3] * n
        o = Vector(O[i]); occ = 0.0
        for dv in D.tolist():
            h = cast(o, dv, dist)
            if h[0] is not None:
                occ += 1.0 - 0.6 * h[3] / dist
        res[j] = 1.0 - occ / len(D)
    return np.clip(res[inv.ravel()] * 1.05, 0, 1)

def bvh(tris_list):
    P = np.concatenate(tris_list)
    return BVHTree.FromPolygons(P.tolist(), np.arange(len(P)).reshape(-1, 3).tolist())

def colours(b, data, statics=('static',), ao_dist=0.14, noise_scale=1.0):
    t = time.time()
    trees = {}
    for st in statics:
        w = [d['P'] for (n, m), d in data.items() if n == st and m != 'sub_decal']
        if w: trees[st] = bvh(w)
    main = trees.get(statics[0])
    for (node, mat), d in data.items():
        P, N = d['P'], d['N']
        if node in statics:
            Pw = P
            ao = ambient_occlusion(P, N, trees.get(node, main), ao_dist)
        else:
            M = b.nodes[node]['world']
            Pw = xform(M, P); Nw = N @ M[:3, :3].T
            mine = bvh([xform(b.nodes[n]['world'], dd['P']) for (n, m), dd in data.items() if n == node])
            ao = ambient_occlusion(Pw, Nw, mine, ao_dist * 0.6)
            if main is not None:
                ao = np.minimum(ao, 0.35 + 0.65 * ambient_occlusion(Pw, Nw, main, ao_dist * 0.6))
        rn = np.random.default_rng(5).random(int(d['prim'].max()) + 1)
        f = 55.0 * noise_scale
        wear = d['W'] * np.clip(0.55 + 0.75 * _vnoise(Pw, f) + 0.35 * _vnoise(Pw, f * 3.1), 0, 1)
        C = np.zeros((len(P), 4))
        C[:, 0] = ao; C[:, 1] = wear; C[:, 2] = rn[d['prim']]; C[:, 3] = d['E']
        d['C'] = np.round(C * 255).astype(np.uint8)
    print('ao %.0fs' % (time.time() - t), flush=True)

# ---------------------------------------------------------------- lightmap UV
def lightmap_uv(data, res=2048, padding=4):
    import uvpack
    return uvpack.unwrap(data, [k for k in data if k[0] == 'static'], res, padding)

# ---------------------------------------------------------------- weld + glb
def weld(d, uv1=False):
    cols = [np.round(d['P'] * 1e5), np.round(d['N'] * 500), np.round(d['UV'] * 8192), d['C']]
    if uv1:
        cols.append(np.round(d['UV1'] * 16384))
    key = np.concatenate([np.asarray(c, np.int64) for c in cols], 1)
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    out = dict(P=d['P'][first].astype(np.float32), N=d['N'][first].astype(np.float32), UV=d['UV'][first].astype(np.float32),
               C=d['C'][first], I=inv.ravel().astype(np.uint32))
    if uv1:
        out['UV1'] = d['UV1'][first].astype(np.float32)
    return out

def quat(M):
    R = M[:3, :3]
    t = np.trace(R)
    if t > 0:
        s = math.sqrt(t + 1) * 2
        q = ((R[2, 1] - R[1, 2]) / s, (R[0, 2] - R[2, 0]) / s, (R[1, 0] - R[0, 1]) / s, s / 4)
    else:
        i = int(np.argmax(np.diag(R))); j, k = (i + 1) % 3, (i + 2) % 3
        s = math.sqrt(1 + R[i, i] - R[j, j] - R[k, k]) * 2
        q = [0, 0, 0, 0]
        q[i] = s / 4; q[j] = (R[j, i] + R[i, j]) / s; q[k] = (R[k, i] + R[i, k]) / s; q[3] = (R[k, j] - R[j, k]) / s
    q = np.array(q, float); q /= np.linalg.norm(q)
    return [float(round(v, 8)) for v in q]

class GLB:
    def __init__(self):
        self.bin = bytearray()
        self.j = dict(asset=dict(version='2.0', generator='hadal sub art'), scene=0, scenes=[dict(nodes=[])],
                      nodes=[], meshes=[], materials=[], accessors=[], bufferViews=[], buffers=[])
        self.mats = {}

    def material(self, name):
        if name not in self.mats:
            base = dict(sub_paint=(0.14, 0.17, 0.18), sub_white=(0.7, 0.67, 0.58), sub_orange=(0.75, 0.12, 0.01), sub_antifoul=(0.18, 0.03, 0.02),
                        sub_pad=(0.09, 0.055, 0.03), sub_rubber=(0.015, 0.015, 0.015), sub_dark=(0.02, 0.02, 0.02), sub_steel=(0.18, 0.17, 0.15),
                        sub_brass=(0.4, 0.24, 0.07), sub_decal=(0.5, 0.45, 0.35), sub_alien=(0.008, 0.009, 0.012)).get(name, (0.5, 0.5, 0.5))
            m = dict(name=name, pbrMetallicRoughness=dict(baseColorFactor=[*base, 1], metallicFactor=0.0, roughnessFactor=0.6))
            self.mats[name] = len(self.j['materials']); self.j['materials'].append(m)
        return self.mats[name]

    def accessor(self, arr, ctype, atype, target, normalized=False, minmax=False):
        while len(self.bin) % 4: self.bin.append(0)
        raw = arr.tobytes()
        self.j['bufferViews'].append(dict(buffer=0, byteOffset=len(self.bin), byteLength=len(raw), target=target))
        self.bin += raw
        a = dict(bufferView=len(self.j['bufferViews']) - 1, componentType=ctype, count=len(arr), type=atype)
        if normalized: a['normalized'] = True
        if minmax:
            a['min'] = arr.min(axis=0).tolist(); a['max'] = arr.max(axis=0).tolist()
        self.j['accessors'].append(a)
        return len(self.j['accessors']) - 1

    def primitive(self, m, mat):
        att = dict(POSITION=self.accessor(m['P'], 5126, 'VEC3', 34962, minmax=True),
                   NORMAL=self.accessor(m['N'], 5126, 'VEC3', 34962),
                   TEXCOORD_0=self.accessor(m['UV'], 5126, 'VEC2', 34962))
        if 'UV1' in m: att['TEXCOORD_1'] = self.accessor(m['UV1'], 5126, 'VEC2', 34962)
        if 'C' in m: att['COLOR_0'] = self.accessor(m['C'], 5121, 'VEC4', 34962, normalized=True)
        return dict(attributes=att, indices=self.accessor(m['I'], 5125, 'SCALAR', 34963), material=self.material(mat))

    def node(self, name, M=None, prims=None, parent=None):
        n = dict(name=name)
        if M is not None:
            n['translation'] = [float(round(v, 6)) for v in M[:3, 3]]
            n['rotation'] = quat(M)
        if prims:
            self.j['meshes'].append(dict(name=name, primitives=prims)); n['mesh'] = len(self.j['meshes']) - 1
        self.j['nodes'].append(n); i = len(self.j['nodes']) - 1
        if parent is None:
            self.j['scenes'][0]['nodes'].append(i)
        else:
            self.j['nodes'][parent].setdefault('children', []).append(i)
        return i

    def save(self, path):
        while len(self.bin) % 4: self.bin.append(0)
        self.j['buffers'] = [dict(byteLength=len(self.bin))]
        js = json.dumps(self.j, separators=(',', ':')).encode()
        js += b' ' * (-len(js) % 4)
        total = 12 + 8 + len(js) + 8 + len(self.bin)
        with open(path, 'wb') as f:
            f.write(struct.pack('<III', 0x46546C67, 2, total))
            f.write(struct.pack('<II', len(js), 0x4E4F534A) + js)
            f.write(struct.pack('<II', len(self.bin), 0x004E4942) + bytes(self.bin))

SMALL = dict(sub_steel='sw_m_steel', sub_brass='sw_m_brass', sub_rubber='sw_m_rubber', sub_dark='sw_m_dark')

def fold_into_decal(data, key_pred):
    """Re-point small metal/rubber parts at atlas swatches so they share the decal material (fewer draws)."""
    import atlas_sub as atlas
    from kit import TILE
    for (node, mat) in list(data):
        table = key_pred(node, mat)
        if table is None:
            continue
        d = data.pop((node, mat))
        r = atlas.ITEMS[table].rect
        S = atlas.SIZE
        half = np.array((r[2], r[3])) / 2 - 3
        mid = np.array((r[0] + r[2] / 2, r[1] + r[3] / 2))
        uv = d['UV'].reshape(-1, 3, 2)
        off = (uv - uv.mean(axis=1, keepdims=True)) * TILE[mat] * atlas.PPM
        # keep each triangle's own grain, placed somewhere repeatable inside the swatch
        jit = (np.mod(uv.mean(axis=1, keepdims=True) * 7.31, 1.0) - 0.5) * half
        d['UV'] = ((mid + np.clip(off + jit, -half, half)) / S).reshape(-1, 2)
        k = (node, 'sub_decal')
        if k in data:
            data[k] = {n: np.concatenate([data[k][n], d[n]]) for n in data[k]}
        else:
            data[k] = d

def export(path, nodes, data, statics=(), screens={}, points={}, extra=None):
    """statics: [(buffer node name, glTF name prefix, has_uv1)]. points: name -> matrix or (matrix, parent)."""
    g = GLB()
    counts = {}
    for st, prefix, uv1 in statics:
        for mat in MATS:
            if (st, mat) in data:
                m = weld(data[st, mat], uv1=uv1 and 'UV1' in data[st, mat])
                g.node(prefix + mat, prims=[g.primitive(m, mat)])
                counts[prefix + mat] = len(m['I']) // 3
    ids = {}
    skip = {st for st, _, _ in statics}
    done = [n for n in nodes if n not in skip]
    while done:
        for name in list(done):
            info = nodes[name]
            if info['parent'] and info['parent'] not in ids: continue
            done.remove(name)
            prims = [g.primitive(weld(data[name, mat]), mat) for mat in MATS if (name, mat) in data]
            counts[name] = sum(len(data[name, mat]['P']) // 3 for mat in MATS if (name, mat) in data)
            M = info['world']; parent = None
            if info['parent']:
                parent = ids[info['parent']]; M = np.linalg.inv(nodes[info['parent']]['world']) @ M
            ids[name] = g.node(name, M, prims, parent)
    for name, s in screens.items():
        m = dict(P=s['verts'], N=s['normals'], UV=s['uvs'], I=s['tris'])
        if 'uv1' in s: m['UV1'] = s['uv1']
        g.node(name, s.get('matrix'), [g.primitive(m, s.get('material', name))])
        counts[name] = len(s['tris']) // 3
    for name, M in points.items():
        parent = None
        if isinstance(M, tuple):
            M, pname = M
            parent = ids[pname]; M = np.linalg.inv(nodes[pname]['world']) @ M
        g.node(name, M, parent=parent)
    if extra: extra(g, ids)
    g.save(path)
    return counts
