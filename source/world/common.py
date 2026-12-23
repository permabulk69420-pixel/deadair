"""Shared: paths, numba noise, GLB writer, small mesh helpers. Godot space (Y up, -Z front), metres."""
import os, json, struct, math
import numpy as np
from numba import njit, prange

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, 'cache')
OUT = '/home/claude/deep/world'
TEX = '/home/claude/deep/textures'
for d in (CACHE, OUT, TEX):
    os.makedirs(d, exist_ok=True)

# ---------------------------------------------------------------- noise
@njit(cache=True)
def _h(i, j, k, s):
    n = (i * 374761393 + j * 668265263 + k * 1274126177 + s * 1442695041) & 0x7fffffff
    n = ((n ^ (n >> 13)) * 1103515245) & 0x7fffffff
    n ^= n >> 16
    return (n & 0xffff) / 65535.0

@njit(cache=True)
def vnoise1(x, y, z, s):
    ix = int(math.floor(x)); iy = int(math.floor(y)); iz = int(math.floor(z))
    fx = x - ix; fy = y - iy; fz = z - iz
    fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy); fz = fz * fz * (3 - 2 * fz)
    a = _h(ix, iy, iz, s) * (1 - fx) + _h(ix + 1, iy, iz, s) * fx
    b = _h(ix, iy + 1, iz, s) * (1 - fx) + _h(ix + 1, iy + 1, iz, s) * fx
    c = _h(ix, iy, iz + 1, s) * (1 - fx) + _h(ix + 1, iy, iz + 1, s) * fx
    d = _h(ix, iy + 1, iz + 1, s) * (1 - fx) + _h(ix + 1, iy + 1, iz + 1, s) * fx
    return ((a * (1 - fy) + b * fy) * (1 - fz) + (c * (1 - fy) + d * fy) * fz) * 2 - 1

@njit(cache=True)
def _fbm(P, freq, octs, gain, seed, ridged):
    out = np.empty(P.shape[0])
    for n in range(P.shape[0]):
        x = P[n, 0] * freq; y = P[n, 1] * freq; z = P[n, 2] * freq
        a = 1.0; s = 0.0; w = 0.0
        for o in range(octs):
            v = vnoise1(x, y, z, seed + o * 17)
            if ridged:
                v = 1 - abs(v) * 2
            s += a * v; w += a; a *= gain
            x = x * 2.03 + 11.7; y = y * 2.03 + 3.1; z = z * 2.03 + 7.9
        out[n] = s / w
    return out

def fbm3(x, y, z, freq, octs=4, gain=0.5, seed=0, ridged=False):
    x, y, z = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float), np.asarray(z, float))
    P = np.stack([x.ravel(), y.ravel(), z.ravel()], 1)
    return _fbm(P, freq, octs, gain, seed, ridged).reshape(x.shape)

def fbm2(x, z, freq, octs=4, gain=0.5, seed=0, ridged=False):
    return fbm3(x, 0.37, z, freq, octs, gain, seed, ridged)

def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)

def norm(v):
    return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-12)

# ---------------------------------------------------------------- mesh helpers
def vertex_normals(V, F):
    n = np.zeros_like(V)
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    for k in range(3):
        np.add.at(n, F[:, k], fn)
    return norm(n)

def box_uv(V, F, N, tile):
    """Per-triangle dominant-axis projection; splits vertices where the axis changes.
    Returns (index_map into V, F2, UV)."""
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    ax = np.argmax(np.abs(fn) * np.array((1.0, 1.08, 1.0)), 1)
    key = (F * 3 + ax[:, None]).ravel()
    u, inv = np.unique(key, return_inverse=True)
    vi = u // 3; a = u % 3
    P = V[vi]
    uv = np.where((a == 0)[:, None], P[:, [2, 1]], np.where((a == 1)[:, None], P[:, [0, 2]], P[:, [0, 1]]))
    uv = uv * np.where((a == 1)[:, None], (1, 1), (1, -1)) / tile
    return vi, inv.reshape(-1, 3), uv

# ---------------------------------------------------------------- GLB
class GLB:
    def __init__(self):
        self.bin = bytearray(); self.views = []; self.acc = []; self.meshes = []; self.nodes = []; self.mats = []; self.mi = {}

    def _mat(self, name):
        if name not in self.mi:
            self.mi[name] = len(self.mats)
            m = {'name': name, 'pbrMetallicRoughness': {'metallicFactor': 0.0, 'roughnessFactor': 0.8}}
            if name in ('plant', 'seagrass'):
                m.update(alphaMode='MASK', alphaCutoff=0.5, doubleSided=True)
            self.mats.append(m)
        return self.mi[name]

    def _acc(self, a, ctype, kind, target, normalized=False, minmax=False):
        while len(self.bin) % 4:
            self.bin.append(0)
        off = len(self.bin); self.bin += a.tobytes()
        self.views.append({'buffer': 0, 'byteOffset': off, 'byteLength': a.nbytes, 'target': target})
        d = {'bufferView': len(self.views) - 1, 'componentType': ctype, 'count': len(a), 'type': kind}
        if normalized:
            d['normalized'] = True
        if minmax:
            d['min'] = a.min(0).tolist(); d['max'] = a.max(0).tolist()
        self.acc.append(d)
        return len(self.acc) - 1

    def add(self, name, prims, translation=None):
        """prims: list of dict(mat, P, N, UV, C (n,4 floats 0..1), F (m,3))."""
        out = []
        for p in prims:
            if len(p['F']) == 0:
                continue
            P = np.ascontiguousarray(p['P'], np.float32)
            N = np.ascontiguousarray(norm(np.asarray(p['N'], float)), np.float32)
            UV = np.ascontiguousarray(p['UV'], np.float32)
            C = np.ascontiguousarray(np.clip(p['C'], 0, 1) * 255 + 0.5, np.uint8)
            F = np.asarray(p['F']).ravel()
            F = F.astype(np.uint16) if len(P) < 65000 else F.astype(np.uint32)
            at = {'POSITION': self._acc(P, 5126, 'VEC3', 34962, minmax=True),
                  'NORMAL': self._acc(N, 5126, 'VEC3', 34962),
                  'TEXCOORD_0': self._acc(UV, 5126, 'VEC2', 34962),
                  'COLOR_0': self._acc(C, 5121, 'VEC4', 34962, normalized=True)}
            ind = self._acc(np.ascontiguousarray(F), 5123 if F.dtype == np.uint16 else 5125, 'SCALAR', 34963)
            out.append({'attributes': at, 'indices': ind, 'material': self._mat(p['mat'])})
        node = {'name': name}
        if out:
            self.meshes.append({'name': name, 'primitives': out})
            node['mesh'] = len(self.meshes) - 1
        if translation is not None:
            node['translation'] = [float(v) for v in translation]
        self.nodes.append(node)

    def save(self, path):
        while len(self.bin) % 4:
            self.bin.append(0)
        g = {'asset': {'version': '2.0', 'generator': 'deep-world'}, 'scene': 0,
             'scenes': [{'nodes': list(range(len(self.nodes)))}], 'nodes': self.nodes, 'meshes': self.meshes,
             'materials': self.mats, 'accessors': self.acc, 'bufferViews': self.views,
             'buffers': [{'byteLength': len(self.bin)}]}
        js = json.dumps(g, separators=(',', ':')).encode()
        js += b' ' * (-len(js) % 4)
        with open(path + '.tmp', 'wb') as f:
            f.write(struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(self.bin)))
            f.write(struct.pack('<II', len(js), 0x4E4F534A)); f.write(js)
            f.write(struct.pack('<II', len(self.bin), 0x004E4942)); f.write(self.bin)
        os.replace(path + '.tmp', path)
