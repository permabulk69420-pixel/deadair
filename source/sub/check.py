"""Clearance round the grips and round the eyes, from build/geo.pkl."""
import pickle, numpy as np
g = pickle.load(open('build/geo.pkl', 'rb'))
def samples(P, n=40):
    tri = P.reshape(-1, 3, 3)
    r = np.random.default_rng(1).random((n, 2)); f = r.sum(1) > 1; r[f] = 1 - r[f]
    w = np.stack([1 - r.sum(1), r[:, 0], r[:, 1]], 1)
    return np.concatenate([P, (w @ tri).reshape(-1, 3)])
world = {}
for (node, mat), d in g['data'].items():
    P = d['P']
    if node not in ('static', 'ext'):
        M = g['nodes'][node]['world']; P = P @ M[:3, :3].T + M[:3, 3]
    world.setdefault(node, []).append(samples(P))
world = {k: np.concatenate(v) for k, v in world.items()}
st = world['static']
for name, h in (('drive', (-0.27, 1.10, -0.42)), ('claw', (0.27, 1.10, -0.42)), ('pull', (0.16, 1.98, -0.30))):
    h = np.array(h)
    if name == 'pull':
        a, b, r = h + (-0.052, 0, 0), h + (0.052, 0, 0), 0.017
    else:
        a, b, r = h + (0, -0.055, 0), h + (0, 0.075, 0), 0.017
    t = np.clip((st - a) @ (b - a) / ((b - a) @ (b - a)), 0, 1)
    d = np.linalg.norm(st - (a + t[:, None] * (b - a)), axis=1) - r
    if name == 'pull':
        d = d[np.linalg.norm((st - h)[:, [0, 2]], axis=1) > 0.012]
    print('clearance %-5s %.0f mm' % (name, d.min() * 1000))
eye = np.array((0, 1.6, 0))
best = sorted((float(np.linalg.norm(P - eye, axis=1).min()), k) for k, P in world.items())[:4]
print('nearest to eyes:', [(k, round(d, 3)) for d, k in best])
