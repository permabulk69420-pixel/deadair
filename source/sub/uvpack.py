"""Lightmap unwrap: per-primitive normal-cone charts, tiny parts unrolled to one disc, skyline packing."""
import math, time
import numpy as np
import cv2

CONE = math.cos(math.radians(66))
TINY = 0.075
SLIVER = 0.011      # charts narrower than this borrow the edge texels of their neighbour

def charts_for(V, F, scale):
    """V (n,3) welded verts of one primitive, F (m,3). Yields (face_ids, uv (k,3,2) in metres)."""
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    area = np.linalg.norm(fn, axis=1)
    fn = fn / (area[:, None] + 1e-15)
    ext = (V.max(0) - V.min(0)).max()
    if ext < TINY:
        # one unrolled disc, seen from the most room-facing large face; faces turned away borrow texels later
        to_eye = np.array((0, 1.6, 0)) - V.mean(0); to_eye /= np.linalg.norm(to_eye)
        score = area * (0.15 + np.maximum(fn @ to_eye, 0))
        acc = (fn * area[:, None]).sum(0)
        n = acc / np.linalg.norm(acc) if np.linalg.norm(acc) > 0.35 * area.sum() else fn[int(np.argmax(score))]
        front = np.flatnonzero(fn @ n > -0.45)
        back = np.flatnonzero(fn @ n <= -0.45)
        ref = np.array((1.0, 0, 0)) if abs(n[0]) < 0.9 else np.array((0, 1.0, 0))
        t = np.cross(n, ref); t /= np.linalg.norm(t); bt = np.cross(n, t)
        d = V - V[F[front]].reshape(-1, 3).mean(0)
        h = d @ n; u = d @ t; v = d @ bt; r = np.hypot(u, v)
        hmax = h[F[front]].max()
        k = np.where(r > 1e-6, (r + 0.6 * np.maximum(hmax - h, 0)) / np.maximum(r, 1e-6), 0)
        uv = np.stack([u * k, v * k], 1) * scale
        yield front, uv[F[front]], False
        if len(back):
            yield back, uv[F[back]], True
        return
    edges = {}
    for i, f in enumerate(F.tolist()):
        for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
            edges.setdefault((a, b) if a < b else (b, a), []).append(i)
    adj = [[] for _ in range(len(F))]
    for fs in edges.values():
        for i in fs:
            for j in fs:
                if i != j: adj[i].append(j)
    done = np.zeros(len(F), bool)
    nl = fn.tolist()
    al = (area / 2).tolist()
    for seed in np.argsort(-area, kind='stable').tolist():
        if done[seed]: continue
        sx, sy, sz = nl[seed]
        n = fn[seed]
        tri = V[F[seed]]
        e = tri[[1, 2, 0]] - tri
        t = e[int(np.argmax((e ** 2).sum(1)))]
        t = t - n * (t @ n); t /= np.linalg.norm(t) + 1e-15
        bt = np.cross(n, t)
        q = np.stack([V @ t, V @ bt], 1)
        ql = q.tolist(); Fl = F.tolist()
        lo = list(q[F[seed]].min(0)); hi = list(q[F[seed]].max(0)); tot = al[seed]
        comp = [seed]; done[seed] = True; k = 0
        while k < len(comp):
            for j in adj[comp[k]]:
                if done[j]: continue
                x, y, z = nl[j]
                if not (x * sx + y * sy + z * sz > CONE or area[j] < 1e-9): continue
                pa, pb, pc = (ql[v] for v in Fl[j])
                x0 = min(lo[0], pa[0], pb[0], pc[0]); x1 = max(hi[0], pa[0], pb[0], pc[0])
                y0 = min(lo[1], pa[1], pb[1], pc[1]); y1 = max(hi[1], pa[1], pb[1], pc[1])
                box = (x1 - x0) * (y1 - y0)
                if box > 0.03 and box > 3.0 * (tot + al[j]): continue      # would leave the rectangle mostly empty
                lo = [x0, y0]; hi = [x1, y1]; tot += al[j]
                done[j] = True; comp.append(j)
            k += 1
        ids = np.array(comp)
        m = (fn[ids] * area[ids, None]).sum(0); l = np.linalg.norm(m)
        m = m / l if l > 1e-12 else n
        t2 = t - m * (t @ m); t2 /= np.linalg.norm(t2) + 1e-15
        P = V[F[ids]]
        yield ids, np.stack([P @ t2, P @ np.cross(m, t2)], -1) * scale, False

def skyline(sizes, W, H):
    """sizes list of (w,h) ints already sorted tallest first. Returns positions or None."""
    sky = np.zeros(W, np.int32)
    pos = []
    last_w = None
    for w, h in sizes:
        if w > W: return None
        # lowest resting height for every x, via sliding max
        if w == 1:
            m = sky
        else:
            m = cv2.dilate(sky.astype(np.float32).reshape(1, -1), np.ones((1, w), np.uint8), anchor=(0, 0),
                           borderType=cv2.BORDER_CONSTANT, borderValue=0).ravel()[:W - w + 1]
        x = int(np.argmin(m[:W - w + 1]))
        y = int(m[x])
        if y + h > H: return None
        pos.append((x, y))
        sky[x:x + w] = y + h
    return pos

def unwrap(data, keys, res=2048, padding=4):
    t0 = time.time()
    P = np.concatenate([data[k]['P'] for k in keys])
    prim = np.concatenate([data[k]['prim'] for k in keys])
    scale = np.concatenate([data[k]['scale'] for k in keys])
    order = np.argsort(prim, kind='stable')          # corners grouped by primitive, triangle order kept
    starts = np.flatnonzero(np.r_[True, np.diff(prim[order]) != 0])
    ends = np.r_[starts[1:], len(order)]
    charts = []                                      # (corner indices (k,3), uv metres (k,3,2))
    for a, b in zip(starts, ends):
        ci = order[a:b]
        key = np.round(P[ci] * 20000).astype(np.int64)
        _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
        V = P[ci][first]; F = inv.ravel().reshape(-1, 3)
        tri_ci = ci.reshape(-1, 3)
        for ids, uv, borrow in charts_for(V, F, float(scale[ci[0]])):
            charts.append((tri_ci[ids], uv, borrow))
    # tightest rectangle per chart
    local = []; dims = []; keep = []; slivers = []
    for ci, uv, borrow in charts:
        if borrow:
            slivers.append(ci); continue
        pts = uv.reshape(-1, 2)
        (_, _), (_, _), ang = cv2.minAreaRect(pts.astype(np.float32))
        c, s = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        q = pts @ np.array(((c, -s), (s, c)))
        q -= q.min(0)
        e = q.max(0)
        if e[1] > e[0]:
            q = q[:, ::-1] * np.array((1, -1)); q -= q.min(0); e = q.max(0)
        if e[1] < SLIVER * float(scale[ci[0, 0]]) and len(ci) > 0:
            slivers.append(ci)
            continue
        keep.append((ci, uv)); local.append(q); dims.append(e)
    # a sliver needs a kept chart in its own primitive to borrow from
    have = {int(prim[ci[0, 0]]) for ci, _ in keep}
    orphan = [ci for ci in slivers if int(prim[ci[0, 0]]) not in have]
    slivers = [ci for ci in slivers if int(prim[ci[0, 0]]) in have]
    for ci in orphan:
        pts = P[ci.ravel()]
        d = pts - pts.mean(0)
        _, _, vt = np.linalg.svd(d, full_matrices=False)
        q = (d @ vt[:2].T).reshape(-1, 2) * float(scale[ci[0, 0]]); q -= q.min(0)
        keep.append((ci, None)); local.append(q); dims.append(q.max(0))
    charts = keep
    dims = np.array(dims)
    def attempt(tpu):
        wh = np.ceil(np.maximum(dims * tpu, 1.0)).astype(int) + 1 + padding
        od = np.lexsort((-wh[:, 0], -wh[:, 1]))
        pos = skyline(wh[od].tolist(), res, res)
        return None if pos is None else (od, pos)
    lo, hi = 40.0, 600.0
    best = None
    for _ in range(10):
        mid = (lo + hi) / 2
        r = attempt(mid)
        if r: best, lo = (mid, r), mid
        else: hi = mid
    tpu, (od, pos) = best
    UV = np.zeros((len(P), 2))
    for k, (x, y) in zip(od.tolist(), pos):
        ci, _ = charts[k]
        UV[ci.ravel()] = (local[k] * tpu + np.array((x, y)) + 0.5 + padding / 2) / res
    mine = {}
    for ci, _ in charts:
        mine.setdefault(int(prim[ci[0, 0]]), []).append(ci.ravel())
    for ci in slivers:
        cands = mine[int(prim[ci[0, 0]])]
        pts = P[ci.ravel()]
        # borrow from ONE neighbouring chart so no stretched triangle can cross the atlas
        best = min(cands, key=lambda c: ((pts[:, None, :] - P[c][None, :, :]) ** 2).sum(2).min(1).sum()) if len(cands) > 1 else cands[0]
        for tri in ci:
            uv = np.array([UV[best[int(np.argmin(((P[best] - P[c]) ** 2).sum(1)))]] for c in tri])
            a_, b_ = uv[1] - uv[0], uv[2] - uv[0]
            if abs(a_[0] * b_[1] - a_[1] * b_[0]) * res * res > 0.05:     # keep it a line, never an area
                uv[2] = uv[0] if np.linalg.norm(b_) <= np.linalg.norm(uv[2] - uv[1]) else uv[1]
            UV[tri] = uv
    o = 0
    for k in keys:
        n = len(data[k]['P']); data[k]['UV1'] = UV[o:o + n]; o += n
    used = float((np.ceil(dims * tpu) + 1).prod(1).sum() / res ** 2)
    info = dict(width=res, height=res, padding_px=padding, texels_per_m=round(tpu, 1), charts=len(charts), slivers_collapsed=len(slivers), rect_fill=round(used, 3))
    print('lightmap uv %.0fs' % (time.time() - t0), info, flush=True)
    return info
