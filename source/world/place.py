"""placement.json (ecology + composition) and colliders.json."""
import os, json, math
import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation
from common import *
from meshlib import rot
import layout as L
import rocks

rng = np.random.default_rng(5)

# ---------------------------------------------------------------- surface samples from the real mesh
def surface():
    S, N, A = [], [], []
    for iz in range(15):
        for ix in range(10):
            d = np.load(os.path.join(CACHE, f'chunk_{ix}_{iz}.npz'))
            P, F, C = d['P0'], d['F0'], d['C0']
            area = np.linalg.norm(np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]), axis=1) / 2
            n = rng.poisson(area * 1.3)
            idx = np.repeat(np.arange(len(F)), n)
            r1 = np.sqrt(rng.random(len(idx))); r2 = rng.random(len(idx))
            w = np.stack([1 - r1, r1 * (1 - r2), r1 * r2], 1)
            S.append((P[F[idx]] * w[..., None]).sum(1))
            fn = norm(np.cross(P[F[idx, 1]] - P[F[idx, 0]], P[F[idx, 2]] - P[F[idx, 0]]))
            N.append(fn)
            A.append((C[F[idx]] * w[..., None]).sum(1))
    S = np.concatenate(S); N = np.concatenate(N); A = np.concatenate(A)
    return S, N, A

S, N, A = surface()
TREE = cKDTree(S[:, [0, 2]])
H = np.fromfile(os.path.join(OUT, 'height.bin'), '<f4').reshape(581, 401)

def floor(x, z):
    u = min(max(x + 200, 0), 399.999); v = min(max(60 - z, 0), 579.999)
    i, j = int(u), int(v); fu, fv = u - i, v - j
    return float((H[j, i] * (1 - fu) + H[j, i + 1] * fu) * (1 - fv) + (H[j + 1, i] * (1 - fu) + H[j + 1, i + 1] * fu) * fv)

def low_floor(x, z, r):
    return min(floor(x + r * math.cos(a), z + r * math.sin(a)) for a in np.linspace(0, 6.28, 9)) if r else floor(x, z)

PL = {}
def put(name, pos, yaw=0.0, tilt=None, scale=1.0, lean=0.0):
    R = Rotation.from_euler('y', yaw, degrees=True)
    if tilt is not None and lean > 0:
        n = norm(np.array(tilt) * lean + np.array((0, 1.0, 0)) * (1 - lean))
        axis = np.cross((0, 1, 0), n); l = np.linalg.norm(axis)
        if l > 1e-6:
            R = Rotation.from_rotvec(axis / l * math.asin(min(l, 1))) * R
    q = R.as_quat()
    PL.setdefault(name, []).append([round(float(v), 3) for v in pos] + [round(float(v), 5) for v in q] + [round(float(scale), 3)])

def path_dist(P):
    pts = [(0, -10, 0)] + L.BUOYS
    d = np.full(len(P), 1e9)
    for a, b in zip(pts[:-1], pts[1:]):
        d = np.minimum(d, L.seg_dist(P[:, 0], P[:, 2], a[0], a[2], b[0], b[2])[0])
    return d

PD = path_dist(S)
CHD = L.channel_dist(S[:, 0], S[:, 2])
ARCHPTS = [(L.ARCH1, 9.0), (L.ARCH2, 11.0)]

def free_of_arches(x, z, extra=0.0):
    for (ax, az), r in ARCHPTS:
        if abs(z - az) < 4 + extra and abs(x - ax) < r + 3 + extra:
            return False
    return True

occupied = {}
def spaced(p, r, layer='a'):
    cell = occupied.setdefault(layer, {})
    k = (int(p[0] // 6), int(p[2] // 6))
    for dx in (-1, 0, 1):
        for dz in (-1, 0, 1):
            for q, rq in cell.get((k[0] + dx, k[1] + dz), ()):
                if np.linalg.norm(p - q) < r + rq:
                    return False
    cell.setdefault(k, []).append((p, r))
    return True

def near(x, z, r):
    return np.array(TREE.query_ball_point((x, z), r), dtype=int)

# ---------------------------------------------------------------- composed pieces
colliders = []
def sph(c, r):
    colliders.append({'type': 'sphere', 'c': [round(float(v), 3) for v in c], 'r': round(float(r), 3)})
def cap(a, b, r):
    colliders.append({'type': 'capsule', 'a': [round(float(v), 3) for v in a], 'b': [round(float(v), 3) for v in b], 'r': round(float(r), 3)})

big_rocks = []     # (name, pos, yaw, scale)
def rock_at(name, x, z, yaw=None, scale=1.0, sink=0.12, collide=True):
    if wreck_near(x, z, 1.0):
        return None
    yaw = rng.uniform(0, 360) if yaw is None else yaw
    cfg = rocks.ROCKS[name]
    r = max(max(rr[0], rr[2]) for _, rr in cfg['blobs']) * scale
    y = low_floor(x, z, r * 0.6) - sink * scale
    y = max(y, floor(x, z) - 1.6 * scale)
    put(name, (x, y, z), yaw, scale=scale)
    if collide and name != 'boulder_d':
        big_rocks.append((name, np.array((x, y, z)), yaw, scale))
    spaced(np.array((x, floor(x, z), z)), r, 'a')
    return y

def arches():
    for name, (x, z), yaw, scale in (('arch_a', L.ARCH1, 18, 1.15), ('arch_b', L.ARCH2, -24, 1.15)):
        y = floor(x, z) - 0.2
        put(name, (x, y, z), yaw, scale=scale)
        cfg = rocks.ARCHES[name]
        pts = np.array(cfg['path'], float)
        R = rot(1, yaw)
        t = np.linspace(0, len(pts) - 1, 12)
        path = np.stack([np.interp(t, np.arange(len(pts)), pts[:, k]) for k in range(3)], 1)
        for a, b in zip(path[:-1], path[1:]):
            cap(R @ np.array((a[0], a[1], 0)) * scale + (x, y, z), R @ np.array((b[0], b[1], 0)) * scale + (x, y, z), min(a[2], b[2]) * scale * 0.95)
        for sx in (pts[0][0], pts[-1][0]):
            spaced(np.array((x, y, z)) + R @ np.array((sx, 0, 0)), 4.5, 'a')
            for k in range(7):
                p = np.array((x, y, z)) + R @ np.array((sx * (1.05 + 0.3 * rng.random()), 0, rng.uniform(-6, 6)))
                rock_at(rng.choice(['boulder_a', 'boulder_b', 'boulder_d', 'boulder_d']), p[0], p[2], scale=rng.uniform(0.7, 1.3), collide=False)

def set_rocks():
    # silhouettes that frame the route and lead the eye
    for name, x, z, s, yaw in (
            ('stack_a', -12.5, -40, 1.0, 20), ('boulder_c', 16.5, -37, 1.1, 200), ('stack_b', 21, -73, 1.1, 90), ('slab', -15, -62, 1.3, 40),
            ('stack_a', -17, -118, 1.2, 130), ('spire', 17, -137, 1.0, 10), ('stack_b', -22, -160, 1.2, 250), ('spire', 24, -168, 1.25, 180),
            ('stack_a', -9, -170, 0.9, 30), ('boulder_c', 14, -166, 1.2, 0),
            # base of the drop: fallen blocks
            ('boulder_c', 2, -232, 1.9, 33), ('boulder_c', 33, -236, 1.5, 80), ('slab', 8, -244, 1.7, 110), ('boulder_a', -6, -226, 2.0, 0),
            ('boulder_c', 38, -252, 2.1, 230), ('slab', -20, -230, 2.2, 15),
            # sentinels on the way to the wreck and beyond
            ('spire', 48, -268, 1.5, 0), ('stack_b', 6, -252, 1.0, 45), ('spire', -44, -300, 1.6, 100), ('stack_a', 44, -338, 1.5, 0),
            ('spire', -52, -372, 1.8, 0), ('spire', -6, -384, 2.1, 140), ('stack_b', -56, -396, 1.7, 70), ('spire', -20, -398, 1.3, 220),
            ('boulder_c', -40, -368, 1.8, 0), ('boulder_c', -10, -360, 1.4, 90)):
        rock_at(name, x, z, yaw, s)
    for k in range(16):       # ring of teeth round the sinkhole
        a = k / 16 * 6.283 + 0.13
        if abs(math.remainder(a - 0.15, 6.283)) < 0.42:
            continue
        r = 55 + rng.uniform(-2, 5)
        rock_at('spire' if k % 3 else 'stack_b', L.SINK[0] + r * math.sin(a), L.SINK[1] + r * math.cos(a), scale=rng.uniform(0.8, 1.6), sink=0.4)

def pinnacle_skirt():
    x0, z0 = L.PIN_URCHIN[0], L.PIN_URCHIN[1]
    for name, dx, dz, s in (('boulder_c', -3.2, -1.6, 1.0), ('boulder_a', -1.0, -3.8, 1.2), ('boulder_b', -3.6, 2.4, 1.1), ('slab', 0.5, 4.2, 0.8), ('boulder_a', 3.6, -3.0, 0.8)):
        rock_at(name, x0 + dx, z0 + dz, scale=s, sink=0.2)

def talus():
    """boulders where walls meet floor, and a few on open ground."""
    up = N[:, 1]
    W = L.sample('W', S[:, 0], S[:, 2])
    ring = np.zeros(len(S))
    for a in range(8):
        ring = np.maximum(ring, L.sample('W', S[:, 0] + 5 * math.cos(a * 0.785), S[:, 2] + 5 * math.sin(a * 0.785)))
    cand = np.nonzero((ring > 0.6) & (W < 0.25) & (up > 0.85) & (CHD > 5) & (np.abs(S[:, 0]) < 110) & (S[:, 2] > -430) & (PD > 4))[0]
    rng.shuffle(cand)
    n = 0
    for i in cand:
        p = S[i]
        big = rng.random()
        name = 'boulder_d' if big < 0.55 else ('boulder_a' if big < 0.75 else ('boulder_b' if big < 0.9 else 'slab'))
        s = rng.uniform(0.55, 1.35)
        if not free_of_arches(p[0], p[2], 3) or not spaced(p, 3.2 * s, 'a'):
            continue
        rock_at(name, p[0], p[2], scale=s, collide=(name != 'boulder_d' and s > 0.9 and PD[i] < 22))
        n += 1
        if n >= 330:
            break
    # boulder field on the plain
    cand = np.nonzero((S[:, 1] < -100) & (S[:, 1] > -130) & (up > 0.93) & (np.abs(S[:, 0]) < 90) & (S[:, 2] < -228) & (S[:, 2] > -400))[0]
    rng.shuffle(cand); n = 0
    field = fbm2(S[cand, 0], S[cand, 2], 1 / 22, 3, 0.5, 120)
    for i, fv in zip(cand, field):
        p = S[i]
        if fv < 0.12 or wreck_near(p[0], p[2], 6) or math.hypot(p[0] + 70, p[2] + 265) < 18:
            continue
        s = 0.4 + rng.random() ** 3 * 1.6
        if not spaced(p, 3.0 * s, 'a'):
            continue
        rock_at(rng.choice(['boulder_d', 'boulder_a', 'boulder_b']), p[0], p[2], scale=s, collide=s > 1.2 and PD[i] < 20)
        n += 1
        if n >= 130:
            break

def wreck_near(x, z, m=3.0):
    for (cx, cz, hd) in (L.STERN, L.BOWP):
        a = math.radians(hd); fx, fz = math.sin(a), -math.cos(a)
        if L.seg_dist(np.array(x), np.array(z), cx - fx * 25, cz - fz * 25, cx + fx * 25, cz + fz * 25)[0] < 9 + m:
            return True
    return False

def cluster_scatter(mask, ncl, per, spread, chooser, min_r, layer='c', weight=None):
    cand = np.nonzero(mask)[0]
    if len(cand) == 0:
        return 0
    pw = None if weight is None else weight[cand] / weight[cand].sum()
    centres = rng.choice(cand, size=min(ncl * 6, len(cand)), replace=False, p=pw)
    used = []; total = 0
    for c in centres:
        if len(used) >= ncl:
            break
        if any(np.linalg.norm(S[c] - S[u]) < spread * 1.5 for u in used):
            continue
        used.append(c)
        ids = near(S[c, 0], S[c, 2], spread)
        ids = ids[mask[ids] & (np.abs(S[ids, 1] - S[c, 1]) < spread * 1.2)]
        rng.shuffle(ids)
        kinds = chooser(S[c])
        k = 0
        for i in ids:
            name, lean, s0, s1, rad = kinds[rng.choice(len(kinds))]
            s = rng.uniform(s0, s1)
            if not spaced(S[i], rad * s * min_r, layer):
                continue
            if wreck_near(S[i, 0], S[i, 2], 1.0):
                continue
            p = S[i] - (0, 0.08 * s, 0) - N[i] * 0.04
            put(name, p, rng.uniform(0, 360), N[i], s, lean)
            k += 1; total += 1
            if k >= per:
                break
    return total

def life():
    up = N[:, 1]; y = S[:, 1]
    living = A[:, 2]; sand = A[:, 1]; ao = A[:, 0]
    shallow = (y > -46) & (np.abs(S[:, 0]) < 100) & (S[:, 2] > -185) & (S[:, 2] < 45) & (ao > 0.45)
    arch_ok = np.ones(len(S), bool)
    for (ax, az), r in ARCHPTS:
        arch_ok &= ~((np.abs(S[:, 2] - az) < 3) & (np.abs(S[:, 0] - ax) < r))
    urch = np.hypot(S[:, 0] - L.PIN_URCHIN[0], S[:, 2] - L.PIN_URCHIN[1]) > 5.5
    reef = shallow & (living > 0.25) & (up > 0.45) & (CHD > 4) & arch_ok & urch
    # coral gardens, densest along the route
    w = np.exp(-((PD - 11) / 11.0) ** 2) + 0.04
    pal = [
        [('coral_table', 0.5, 0.8, 1.7, 1.0), ('coral_staghorn', 0.3, 0.8, 1.5, 0.6), ('coral_brain', 0.6, 0.5, 1.1, 0.7), ('coral_plate', 0.5, 0.7, 1.2, 0.6)],
        [('coral_staghorn', 0.3, 0.9, 1.7, 0.6), ('coral_staghorn_blue', 0.3, 0.7, 1.4, 0.6), ('coral_pillar', 0.15, 0.7, 1.3, 0.45), ('anemone', 0.7, 0.7, 1.4, 0.45)],
        [('coral_brain', 0.6, 0.6, 1.7, 0.8), ('coral_tube', 0.3, 0.7, 1.6, 0.45), ('coral_fan', 0.15, 0.7, 1.4, 0.6), ('coral_plate', 0.5, 0.8, 1.4, 0.6)],
        [('coral_fan_red', 0.15, 0.7, 1.6, 0.6), ('coral_whip', 0.2, 0.8, 1.4, 0.4), ('barrel_sponge', 0.2, 0.6, 1.5, 0.7), ('coral_tube', 0.3, 0.8, 1.4, 0.45)],
        [('coral_pillar', 0.15, 0.8, 1.6, 0.5), ('coral_table', 0.5, 0.6, 1.2, 1.0), ('anemone', 0.7, 0.8, 1.5, 0.45), ('coral_fan', 0.15, 0.9, 1.5, 0.6)],
    ]
    print('corals', cluster_scatter(reef, 150, 9, 4.0, lambda c: pal[rng.integers(len(pal))], 0.8, weight=w))
    # singles on any shallow rock so no ridge is bare
    print('singles', cluster_scatter(shallow & (sand < 0.4) & (up > 0.3) & arch_ok & urch & (PD < 40), 260, 1, 2.0, lambda c: [
        ('coral_whip', 0.3, 0.6, 1.2, 0.4), ('coral_tube', 0.4, 0.5, 1.0, 0.4), ('coral_brain', 0.6, 0.3, 0.8, 0.7), ('coral_fan', 0.15, 0.5, 1.1, 0.5),
        ('barrel_sponge', 0.2, 0.3, 0.8, 0.6), ('coral_staghorn', 0.3, 0.5, 1.0, 0.6)], 0.9))
    # sea grass meadows
    flat = shallow & (sand > 0.6) & (up > 0.9) & (CHD > 3.5) & arch_ok
    wg = np.exp(-((PD - 9) / 10.0) ** 2) + 0.05
    print('grass', cluster_scatter(flat, 75, 16, 4.2, lambda c: [('seagrass', 0.6, 0.6, 1.4, 0.42)], 1.0, 'g', wg))
    print('starfish', cluster_scatter(shallow & (up > 0.85) & (PD < 14), 34, 1, 2.0, lambda c: [('starfish', 1.0, 0.7, 1.5, 0.3)], 1.0, 's'))
    # kelp groves
    n = 0
    for gx, gz, r, cnt in ((-24, -113, 14, 16), (-19, -143, 9, 8), (37, -82, 14, 15), (33, -128, 10, 9), (-44, -34, 15, 16), (46, -14, 14, 12),
                           (-55, -80, 14, 10), (60, -100, 16, 12), (-32, -68, 7, 5), (-70, -130, 16, 8)):
        k = 0
        for t in range(400):
            a = rng.uniform(0, 6.283); d = r * math.sqrt(rng.random())
            x = gx + d * math.cos(a); z = gz + d * math.sin(a)
            yy = floor(x, z)
            if L.channel_dist(np.array(x), np.array(z)) < 9 or yy > -17 or path_dist(np.array([[x, 0, z]]))[0] < 8 or not free_of_arches(x, z, 4):
                continue
            yy = low_floor(x, z, 0.7)
            room = -yy - 1.5
            opts = [(nm, h) for nm, h in (('kelp_a', 30), ('kelp_b', 27), ('kelp_c', 22), ('kelp_d', 15)) if h * 0.9 <= room]
            if not opts:
                continue
            nm, h = opts[rng.integers(min(3, len(opts)))]
            s = min(rng.uniform(0.85, 1.15), room / h)
            if not spaced(np.array((x, yy, z)), 2.0, 'k'):
                continue
            put(nm, (x, yy - 0.1, z), rng.uniform(0, 360), scale=s)
            k += 1; n += 1
            if k >= cnt:
                break
    print('kelp', n)
    # drop-off wall: fans and whips on the ledges, then cold-water life deeper
    wall = (S[:, 2] < -172) & (S[:, 2] > -235) & (np.abs(S[:, 0]) < 90) & (up > 0.55) & (PD > 5) & (PD < 45)
    print('wall fans', cluster_scatter(wall & (y > -68), 45, 3, 3.0, lambda c: [('coral_fan_red', 0.2, 0.8, 1.7, 0.6), ('coral_whip', 0.3, 0.8, 1.5, 0.4), ('barrel_sponge', 0.3, 0.6, 1.3, 0.7)], 0.9, 'w'))
    print('wall glass', cluster_scatter(wall & (y < -60), 34, 3, 3.5, lambda c: [('glass_sponge', 0.3, 0.7, 1.8, 0.6), ('sea_pen', 0.2, 0.8, 1.6, 0.4)], 1.0, 'w', np.exp(-PD / 14)))
    deepfl = (y < -108) & (y > -132) & (up > 0.9) & (np.abs(S[:, 0]) < 85)
    free = deepfl.copy()
    idx = np.nonzero(free)[0]
    free[idx] = [not wreck_near(S[i, 0], S[i, 2], 2) for i in idx]
    # a faint avenue of sea pens beside the buoy trail to the wreck
    lane = free & (S[:, 2] > -290) & (S[:, 2] < -224) & (PD > 4) & (PD < 13)
    print('lane pens', cluster_scatter(lane, 34, 5, 3.0, lambda c: [('sea_pen', 0.2, 0.7, 1.7, 0.4), ('sea_pen', 0.2, 0.7, 1.4, 0.4), ('glass_sponge', 0.2, 0.5, 1.0, 0.6)], 1.2, 'd'))
    print('plain life', cluster_scatter(free & (S[:, 2] < -228) & (S[:, 2] > -420), 70, 4, 4.0, lambda c: [('sea_pen', 0.2, 0.7, 1.5, 0.4), ('glass_sponge', 0.2, 0.6, 1.5, 0.6), ('anemone', 0.6, 0.8, 1.8, 0.45), ('starfish', 1.0, 0.8, 1.6, 0.3)], 1.3, 'd'))
    print('outcrop glass', cluster_scatter((y < -96) & (y > -128) & (sand < 0.3) & (up > 0.4) & (S[:, 2] < -225) & (S[:, 2] > -470) & (np.abs(S[:, 0]) < 90), 55, 2, 2.5,
                                           lambda c: [('glass_sponge', 0.3, 0.7, 1.7, 0.6), ('coral_whip', 0.3, 0.8, 1.4, 0.4)], 1.0, 'd'))
    # around the whale fall
    w_ = free & (np.hypot(S[:, 0] + 70, S[:, 2] + 265) < 16) & (np.hypot(S[:, 0] + 70, S[:, 2] + 265) > 4)
    print('whale life', cluster_scatter(w_, 14, 5, 3.0, lambda c: [('anemone', 0.5, 0.6, 1.2, 0.45), ('starfish', 1.0, 0.8, 1.4, 0.3), ('sea_pen', 0.1, 0.6, 1.1, 0.4)], 1.0, 'd'))

def settle(name, x, z, yaw, scale=1.0, sink=0.15, r=1.5):
    y = (low_floor(x, z, r) + floor(x, z)) / 2 - sink
    n = norm(np.array((floor(x - 1.5, z) - floor(x + 1.5, z), 3.0, floor(x, z - 1.5) - floor(x, z + 1.5))))
    put(name, (x, y, z), yaw, n, scale, 0.8)
    return np.array((x, y, z))

def wreckage(marks):
    for name, x, z, yaw, r in (('container_closed', -2, -281, 35, 3), ('container_burst', 1.5, -297, 196, 3), ('container_crushed', 6, -317, 122, 3),
                               ('debris_crates', 7, -274, 15, 1), ('debris_crates', -3, -306, 140, 1), ('debris_drums', 2, -288, 60, 1),
                               ('debris_drums', 14, -262, 200, 1), ('debris_cable_reel', -7, -292, 20, 1), ('debris_railing', 9, -304, 75, 2),
                               ('debris_door', 12, -270, 250, 1), ('debris_anchor_chain', 4, -309, 165, 3), ('debris_door', -20, -302, 10, 1),
                               ('debris_railing', 40, -274, 110, 2), ('debris_crates', 39, -303, 300, 1)):
        p = settle(name, x, z, yaw, 1.0, 0.2 if 'container' in name else 0.08, r)
        if 'container' in name:
            R = rot(1, yaw)
            cols_c = p + (0, 1.25, 0)
            colliders.append({'type': 'box', 'c': cols_c.round(3).tolist(), 'half': [3.05, 1.25, 1.22], 'q': Rotation.from_matrix(R).as_quat().round(5).tolist()})
        marks.setdefault('wreck_debris', []).append([round(float(v), 2) for v in p])
    # whale, skull toward the route
    y = floor(*L.WHALE) - 0.05
    yaw = -72.0
    put('whale', (L.WHALE[0], y, L.WHALE[1]), yaw)
    marks['whale'] = [L.WHALE[0], round(y + 2, 2), L.WHALE[1]]
    R = rot(1, yaw)
    for a, b, r in (((0, 0.8, -9.3), (0, 0.8, -5.6), 0.8), ((0, 1.1, -5.4), (0, 1.1, -4.4), 1.4), ((0, 1.6, -3.6), (0.7, 1.7, 1.0), 2.0), ((0.8, 1.0, 2.0), (1.4, 0.4, 10.0), 0.6)):
        cap(R @ np.array(a) + (L.WHALE[0], y, L.WHALE[1]), R @ np.array(b) + (L.WHALE[0], y, L.WHALE[1]), r)

def urchins(marks):
    b = np.array(L.BUOYS[2], float)
    c = np.array((L.PIN_URCHIN[0], L.PIN_URCHIN[2], L.PIN_URCHIN[1]))
    to = norm(np.array((b[0] - c[0], 0, b[2] - c[2])))
    side = np.cross((0, 1, 0), to)
    sel = (np.linalg.norm(S[:, [0, 2]] - c[[0, 2]], axis=1) < 4.5) & (N[:, 1] > 0.55) & (S[:, 1] > c[1] - 2.6) & (((S - c) @ to) > 0.2)
    ids = np.nonzero(sel)[0]
    score = ((S[ids] - c) @ to) * 1.0 + (S[ids, 1] - c[1]) * 1.2 - np.abs((S[ids] - c) @ side) * 0.25
    ids = ids[np.argsort(-score)]
    got = []
    for i in ids:
        if all(np.linalg.norm(S[i] - S[j]) > 0.55 for j in got):
            got.append(i)
        if len(got) == 5:
            break
    marks['urchins'] = []
    for i in got:
        p = S[i] - N[i] * 0.02
        put('urchin', p, rng.uniform(0, 360), N[i], rng.uniform(0.95, 1.2), 0.7)
        marks['urchins'].append([round(float(v), 3) for v in p])
    m = np.mean([S[i] for i in got], 0)
    hover = m + to * 2.6 + np.array((0, -0.25, 0))
    hover[1] = max(hover[1], floor(hover[0], hover[2]) + 0.5)
    marks['urchin_hover'] = {'pos': [round(float(v), 2) for v in hover], 'yaw_deg': round(math.degrees(math.atan2(-to[0], to[2])), 1)}
    # dressing on the pinnacle so it reads as a place
    for name, k in (('anemone', 3), ('starfish', 2), ('coral_tube', 2), ('coral_fan_red', 2)):
        sel2 = np.nonzero((np.linalg.norm(S[:, [0, 2]] - c[[0, 2]], axis=1) < 6) & (N[:, 1] > 0.4) & (((S - c) @ to) < -0.8))[0]
        for i in rng.choice(sel2, k, replace=False):
            put(name, S[i] - N[i] * 0.05, rng.uniform(0, 360), N[i], rng.uniform(0.7, 1.0), 0.6)

def buoys(marks):
    marks['buoys'] = []
    for x, y, z in L.BUOYS:
        put('buoy', (x, y - 0.5, z), rng.uniform(0, 360))
        put('buoy_weight', (x, floor(x, z) - 0.05, z), rng.uniform(0, 360))
        marks['buoys'].append([x, y + 0.28, z])
    pts = [np.array(p) for p in marks['buoys']]
    for i in range(len(pts) - 1):
        d = np.linalg.norm(pts[i + 1] - pts[i])
        clear = min((pts[i] + (pts[i + 1] - pts[i]) * t)[1] - floor(*(pts[i] + (pts[i + 1] - pts[i]) * t)[[0, 2]]) for t in np.linspace(0, 1, 40))
        print('buoy', i, '->', i + 1, 'dist %.1f' % d, 'min height over floor %.1f' % clear)

def main():
    marks = {}
    buoys(marks)
    arches(); wreckage(marks); urchins(marks); pinnacle_skirt(); set_rocks(); talus(); life()
    wr = json.load(open(os.path.join(CACHE, 'wreck_colliders.json')))
    marks.update(wr['marks'])
    R = rot(1, -L.STERN[2]); t = np.array((L.STERN[0], -119.0, L.STERN[1]))
    for k, v in (('hold_hover', (0, 9.0, -4)), ('hold_floor', (0, 4.5, -8)), ('hole_view', (0.9, 8.2, -7.5)), ('stern_break', (0, 4, -27))):
        marks[k] = [round(float(a), 2) for a in R @ np.array(v, float) + t]
    marks['start'] = {'pos': [0, -10, 0], 'yaw_deg': 0}
    marks['drop_lip'] = [3, -36, -164]
    marks['sinkhole'] = {'centre': [L.SINK[0], -126, L.SINK[1]], 'radius': L.SINK[2]}
    marks['wreck_points'] = [marks['stern_break'], marks['hold_hover'], marks['pt_recorder'], marks['pt_piece']]
    marks['arches'] = [PL['arch_a'][0][:3], PL['arch_b'][0][:3]]
    PL['marks'] = marks
    # rock colliders, nearest the route first
    pts = [(0, -10, 0)] + L.BUOYS
    def pd(p):
        return min(float(L.seg_dist(np.array(p[0]), np.array(p[2]), a[0], a[2], b[0], b[2])[0]) for a, b in zip(pts[:-1], pts[1:]))
    allc = wr['colliders'] + colliders
    budget = 350 - len(allc)
    rock_c = []
    for name, p, yaw, s in sorted(big_rocks, key=lambda r: pd(r[1]) - 6 * r[3] - (25 if r[0] in ('spire', 'stack_a', 'stack_b') else 0)):
        R = rot(1, yaw)
        blobs = rocks.ROCKS[name]['blobs']
        if name in ('stack_a', 'stack_b', 'spire'):
            main_ = blobs[:4]
            for (c0, r0), (c1, r1) in (((main_[0]), (main_[1])), ((main_[1]), (main_[-1]))):
                rock_c.append({'type': 'capsule', 'a': (R @ np.array(c0) * s + p).round(3).tolist(), 'b': (R @ np.array(c1) * s + p).round(3).tolist(),
                               'r': round(float((r0[0] + r0[2] + r1[0] + r1[2]) / 4 * s * 0.85), 3)})
        else:
            c, r = blobs[0]
            if r[0] > r[2] * 1.3 or r[2] > r[1] * 1.5:
                rock_c.append({'type': 'box', 'c': (R @ np.array(c) * s + p).round(3).tolist(), 'half': (np.array(r) * s * 0.75).round(3).tolist(),
                               'q': Rotation.from_matrix(R).as_quat().round(5).tolist()})
            else:
                rock_c.append({'type': 'sphere', 'c': (R @ np.array(c) * s + p).round(3).tolist(), 'r': round(float(np.mean(r) * s * 0.85), 3)})
    allc += rock_c[:budget]
    json.dump({'colliders': allc}, open(os.path.join(OUT, 'colliders.json'), 'w'), separators=(',', ':'))
    json.dump(PL, open(os.path.join(OUT, 'placement.json'), 'w'), separators=(',', ':'))
    print('placed', {k: len(v) for k, v in PL.items() if k != 'marks'})
    print('total', sum(len(v) for k, v in PL.items() if k != 'marks'), 'colliders', len(allc), 'rock colliders dropped', max(len(rock_c) - budget, 0))

if __name__ == '__main__':
    main()
