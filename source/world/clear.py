"""Openings must stay open for a 1.3 m sub: distance from test points to every collider and to the floor."""
import json, numpy as np
from scipy.spatial.transform import Rotation
from scipy.ndimage import map_coordinates
from common import *
C = json.load(open(os.path.join(OUT, 'colliders.json')))['colliders']
M = json.load(open(os.path.join(OUT, 'placement.json')))['marks']
H = np.fromfile(os.path.join(OUT, 'height.bin'), '<f4').reshape(581, 401)
def dist(p):
    p = np.array(p, float); best = (1e9, None)
    for i, c in enumerate(C):
        if c['type'] == 'sphere':
            d = np.linalg.norm(p - c['c']) - c['r']
        elif c['type'] == 'capsule':
            a = np.array(c['a']); b = np.array(c['b']); t = np.clip((p - a) @ (b - a) / ((b - a) @ (b - a) + 1e-9), 0, 1)
            d = np.linalg.norm(p - a - t * (b - a)) - c['r']
        else:
            q = Rotation.from_quat(c['q']).inv().apply(p - c['c']); e = np.abs(q) - c['half']
            d = np.linalg.norm(np.maximum(e, 0)) + min(e.max(), 0)
        if d < best[0]:
            best = (d, i)
    return best
def fl(p):
    return float(map_coordinates(H, [[60 - p[2]], [p[0] + 200]], order=1)[0])
def show(n, p):
    d, i = dist(p)
    print('%-12s collider gap %.2f (%s)  above floor %.2f' % (n, d, C[i]['type'], p[1] - fl(p)))
for k in ('hold_hover', 'hole_view', 'stern_break'):
    show(k, M[k])
show('urchin_hover', M['urchin_hover']['pos'])
h = np.array(M['hold_hover']); hf = np.array(M['hold_floor']); hv = np.array(M['hole_view'])
for t in np.linspace(0, 1, 6):
    show('down_hole%.1f' % t, hv + (np.array(M['pt_piece']) + (0, 1.4, 0) - hv) * t)
rec = np.array(M['pt_recorder'])
show('rec+1.8', rec + (0, 1.8, 0))
for a, yaw in zip(M['arches'], (18, -24)):
    for dz in (-4, 0, 4):
        r = math.radians(yaw)
        show('arch z%d' % dz, (a[0] + math.sin(r) * dz, a[1] + 6.0, a[2] + math.cos(r) * dz))
pts = [np.array((0, -10, 0.0))] + [np.array(p) for p in M['buoys']]
bad = []
for a, b in zip(pts[:-1], pts[1:]):
    for t in np.linspace(0, 1, 60):
        p = a + (b - a) * t + (0, 0.3, 0)
        d = dist(p)[0]
        if d < 1.3 or p[1] - fl(p) < 1.5:
            bad.append((p.round(1).tolist(), round(float(d), 2), round(p[1] - fl(p), 2)))
print('route blocked samples', len(bad), bad[:6])
