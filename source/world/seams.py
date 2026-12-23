"""Watertightness: weld all chunks (any LOD mix) and look for open edges away from the world border; height.bin error."""
import numpy as np
from common import *
import terrain as T
rng = np.random.default_rng(1)
for mode in (0, 1, 'mix'):
    Ps = []; Fs = []; off = 0
    for iz in range(15):
        for ix in range(10):
            d = np.load(os.path.join(CACHE, f'chunk_{ix}_{iz}.npz'))
            k = rng.integers(2) if mode == 'mix' else mode
            Ps.append(d[f'P{k}']); Fs.append(d[f'F{k}'] + off); off += len(d[f'P{k}'])
    P = np.concatenate(Ps); F = np.concatenate(Fs)
    _, inv = np.unique(np.round(P * 500).astype(np.int64), axis=0, return_inverse=True)
    W = inv.ravel()[F]
    E = np.sort(np.concatenate([W[:, [0, 1]], W[:, [1, 2]], W[:, [2, 0]]]), 1)
    u, c = np.unique(E, axis=0, return_counts=True)
    Q = np.zeros((inv.max() + 1, 3)); Q[inv.ravel()] = P
    bad = u[c == 1]
    mid = (Q[bad[:, 0]] + Q[bad[:, 1]]) / 2
    inside = (np.abs(mid[:, 0]) < 199.9) & (mid[:, 2] < 59.9) & (mid[:, 2] > -519.9)
    print('lod', mode, 'open edges inside map', int(inside.sum()), 'non-manifold', int((c > 2).sum()), mid[inside][:5].round(1).tolist())
# height accuracy
H = np.fromfile(os.path.join(OUT, 'height.bin'), '<f4').reshape(581, 401)
from scipy.spatial import cKDTree
X, Z = np.meshgrid(np.arange(-200, 200.01, 0.25), np.arange(60, -520.01, -0.25))
from scipy.ndimage import map_coordinates
Y = map_coordinates(H, [60 - Z, X + 200], order=1)
tree = cKDTree(np.stack([X.ravel(), Y.ravel(), Z.ravel()], 1))
V = []
for iz in range(15):
    for ix in range(10):
        d = np.load(os.path.join(CACHE, f'chunk_{ix}_{iz}.npz'))
        P, F = d['P0'], d['F0']
        V.append(P[F].mean(1)); V.append(P)
V = np.concatenate(V)
V = V[(np.abs(V[:, 0]) < 199) & (V[:, 2] < 59) & (V[:, 2] > -519)]
dv = np.abs(V[:, 1] - map_coordinates(H, [60 - V[:, 2], V[:, 0] + 200], order=1))
d3, _ = tree.query(V)
play = (np.abs(V[:, 0]) < 110) & (V[:, 1] > -135)
for n, m in (('all', np.ones(len(V), bool)), ('play area', play)):
    print(n, 'vertical err median %.2f p90 %.2f <0.4m %.1f%% | nearest-surface <0.4m %.1f%% p99 %.2f' % (np.median(dv[m]), np.percentile(dv[m], 90), 100 * (dv[m] < 0.4).mean(), 100 * (d3[m] < 0.4).mean(), np.percentile(d3[m], 99)))
