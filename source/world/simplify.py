"""Quadric edge-collapse with locked vertices (numba)."""
import numpy as np, heapq
from numba import njit

@njit(cache=True)
def _cost(Q, V, a, b, locked):
    q = Q[a] + Q[b]
    A = np.array([[q[0], q[1], q[2]], [q[1], q[4], q[5]], [q[2], q[5], q[7]]])
    bb = np.array([q[3], q[6], q[8]])
    cands = np.empty((4, 3))
    cands[0] = V[a]; cands[1] = V[b]; cands[2] = (V[a] + V[b]) * 0.5
    nc = 3
    det = np.linalg.det(A)
    if abs(det) > 1e-5:
        x = np.linalg.solve(A, -bb)
        if np.sum((x - cands[2]) ** 2) < np.sum((V[a] - V[b]) ** 2) * 1.5:
            cands[3] = x; nc = 4
    if locked[a]:
        cands[0] = V[a]; nc = 1
    elif locked[b]:
        cands[0] = V[b]; nc = 1
    best = 1e30; bx = cands[0].copy()
    for i in range(nc):
        v = cands[i]
        e = v @ (A @ v) + 2 * (bb @ v) + q[9]
        if e < best:
            best = e; bx = v.copy()
    l2 = np.sum((V[a] - V[b]) ** 2)
    return best + 0.002 * l2 * l2, bx

@njit(cache=True)
def _run(V, F, locked, target, Q):
    nv = V.shape[0]
    alive = np.ones(F.shape[0], np.bool_)
    ver = np.zeros(nv, np.int64)
    vf = [[-1] for _ in range(nv)]
    for f in range(F.shape[0]):
        for k in range(3):
            vf[F[f, k]].append(f)
    heap = [(0.0, 0, 0, 0, 0)]
    heap.pop()
    for f in range(F.shape[0]):
        for k in range(3):
            a = F[f, k]; b = F[f, (k + 1) % 3]
            if a < b or (locked[a] or locked[b]):
                if locked[a] and locked[b]:
                    continue
                c, _ = _cost(Q, V, a, b, locked)
                heapq.heappush(heap, (c, a, b, 0, 0))
    ntri = F.shape[0]
    while ntri > target and len(heap) > 0:
        c, a, b, va, vb = heapq.heappop(heap)
        if ver[a] != va or ver[b] != vb:
            continue
        if locked[b]:
            a, b = b, a
        _, x = _cost(Q, V, a, b, locked)
        # link condition + flip check
        na = [-1]; nb = [-1]; shared = 0
        for v, s in ((a, na), (b, nb)):
            for f in vf[v]:
                if f >= 0 and alive[f]:
                    for k in range(3):
                        if F[f, k] != a and F[f, k] != b and not (F[f, k] in s):
                            s.append(F[f, k])
        for f in vf[a]:
            if f >= 0 and alive[f] and (F[f, 0] == b or F[f, 1] == b or F[f, 2] == b):
                shared += 1
        common = 0
        for w in na:
            if w >= 0 and w in nb:
                common += 1
        if common > shared or shared == 0:
            continue
        ok = True
        for v in (a, b):
            for f in vf[v]:
                if f < 0 or not alive[f]:
                    continue
                i0 = F[f, 0]; i1 = F[f, 1]; i2 = F[f, 2]
                has_a = i0 == a or i1 == a or i2 == a
                has_b = i0 == b or i1 == b or i2 == b
                if has_a and has_b:
                    continue
                p0 = V[i0]; p1 = V[i1]; p2 = V[i2]
                n0 = np.cross(p1 - p0, p2 - p0)
                q0 = x if i0 == v else p0
                q1 = x if i1 == v else p1
                q2 = x if i2 == v else p2
                n1 = np.cross(q1 - q0, q2 - q0)
                d = n0 @ n1
                l = np.sqrt((n0 @ n0) * (n1 @ n1))
                if d <= 0.25 * l or l < 1e-12:
                    ok = False
        if not ok:
            continue
        V[a] = x
        Q[a] += Q[b]
        for f in vf[b]:
            if f < 0 or not alive[f]:
                continue
            if F[f, 0] == a or F[f, 1] == a or F[f, 2] == a:
                alive[f] = False; ntri -= 1
            else:
                for k in range(3):
                    if F[f, k] == b:
                        F[f, k] = a
                vf[a].append(f)
        ver[a] += 1; ver[b] += 1
        nbs = [-1]
        for f in vf[a]:
            if f >= 0 and alive[f]:
                for k in range(3):
                    if F[f, k] != a and not (F[f, k] in nbs):
                        nbs.append(F[f, k])
        for w in nbs:
            if w < 0 or (locked[a] and locked[w]):
                continue
            c2, _ = _cost(Q, V, a, w, locked)
            heapq.heappush(heap, (c2, a, w, ver[a], ver[w]))
    return alive

def simplify(V, F, target, locked=None):
    V = np.array(V, float); F = np.array(F, np.int64)
    if len(F) <= target:
        return compact(V, F)
    if locked is None:
        locked = np.zeros(len(V), bool)
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    a = np.linalg.norm(fn, axis=1) + 1e-12
    n = fn / a[:, None]
    d = -(n * V[F[:, 0]]).sum(1)
    p = np.concatenate([n, d[:, None]], 1)
    iu = np.triu_indices(4)
    K = p[:, iu[0]] * p[:, iu[1]] * (a * 0.5)[:, None]
    Q = np.zeros((len(V), 10))
    for k in range(3):
        np.add.at(Q, F[:, k], K)
    alive = _run(V, F, locked, target, Q)
    return compact(V, F[alive])

def compact(V, F):
    F = F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])]
    u, inv = np.unique(F, return_inverse=True)
    return V[u], inv.reshape(-1, 3)
