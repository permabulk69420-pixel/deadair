"""machine.glb: rib, ring, iris, seeker.  Same language as the piece."""
import math, pickle
import numpy as np
import bpy  # noqa
from kit import *
import glbout
from alien import *

b = Builder()
POINTS = {}

def node(name, M=None, parent=None):
    b.nodes[name] = dict(world=np.eye(4) if M is None else M, parent=parent)
    b.node = name

def ticks(sh, k, s0, s1, u, count, du, w):
    """`count` short strokes across a facet: the counting marks."""
    for i in range(count):
        s = s0 + (s1 - s0) * i / max(1, count - 1) if count > 1 else s0
        seam(b, sh, [(s, k + u), (s, k + u + du * (1.0 + 0.5 * (i % 2)))], w, step=0.02)

# ---------------------------------------------------------------- rib: 18 m buttress, foot at the origin, leaning to -Z
def rib():
    node('rib')
    R_, ang = 15.0, 18.0 / 15.0
    def spine(s):
        a = s * ang
        return (0.0, R_ * math.sin(a), -R_ * (1 - math.cos(a)))
    sh = Shard(spine, lambda s: 1.55 * (1 - 0.82 * s ** 1.3) + 0.25 * max(0, 0.08 - s) / 0.08, twist=lambda s: math.pi / 2 + 0.55 * s, n=3, bulge=2.2,
               up=(1.0, 0, 0))
    skin(b, sh, 36, 8)
    break_end(b, sh, 1.0, 8, [(0.82, 0.0), (0.78, -0.18), (0.45, -0.18), (0.40, 0.55)], seam_w=0.03, lit=(2,))
    for k in range(3):
        seam(b, sh, [(0.02, k + 0.10), (0.93, k + 0.10)], 0.055, step=0.03)
        seam(b, sh, [(0.02, k + 0.16), (0.55, k + 0.16), (0.55, k + 0.34), (0.82, k + 0.34)], 0.035, step=0.03)
        seam(b, sh, [(0.02, k + 0.21), (0.34, k + 0.21), (0.34, k + 0.62), (0.60, k + 0.62), (0.60, k + 0.82), (0.96, k + 0.82)], 0.035, step=0.03)
        ticks(sh, k, 0.66, 0.74, 0.55, 2 + k * 1, 0.18, 0.04)
    for s in (0.090, 0.104, 0.127):
        seam(b, sh, [(s, 0.0), (s, 3.0)], 0.04, step=0.05)
    # thin blades that stand off the inner face, touching nothing
    for i, s in enumerate((0.24, 0.40, 0.54, 0.66, 0.76)):
        o, a, c, t = sh.frame(s)
        inner = norm(np.cross(t, (1.0, 0, 0)))
        if inner[2] > 0: inner = -inner
        r = sh.radius(s)
        def sp(q, o=o, inner=inner, t=t, r=r):
            x = (q - 0.5) * 2
            return o + inner * (r + 0.45 - 0.35 * x * x * r) + np.array((x * r * 1.5, 0, 0)) + t * (x * x * 0.5)
        bl_ = Shard(sp, lambda q, r=r: 0.20 * r * max(0.05, math.sin(math.pi * (0.02 + 0.96 * q))) ** 0.6, n=3, bulge=2.6, up=t)
        skin(b, bl_, 12, 3)
        seam(b, bl_, [(0.08, 0.5), (0.92, 0.5)], 0.028, step=0.06)

# ---------------------------------------------------------------- ring: 60 m across, 24 pieces, standing in XY about the origin
RING_R = 30.0
def ring_segment(kind):
    node('ring_seg_mesh_%d' % kind)
    span = math.radians(15.0)
    def spine(s):
        a = (s - 0.5) * span * 0.93
        return (RING_R * math.sin(a), RING_R * math.cos(a) - RING_R, 0.0)          # local origin on the ring, +Y outward
    sh = Shard(spine, lambda s: 1.35 + 0.22 * (abs(s - 0.5) * 2) ** 8 - (0.12 if kind else 0.0), twist=lambda s: -math.pi / 2 + (0.0 if kind == 0 else math.pi / 4),
               n=3 if kind == 0 else 4, bulge=2.0, up=(0, 0, 1.0))
    skin(b, sh, 10, 5)
    for s in (0.0, 1.0):
        break_end(b, sh, s, 5, [(0.72, 0.0), (0.66, -0.35), (0.30, -0.35), (0.26, 0.20)], seam_w=0.035, lit=(2,))
    for k in range(sh.n):
        seam(b, sh, [(0.04, k + 0.18), (0.96, k + 0.18)], 0.07, step=0.09)
        if k % 2 == kind:
            seam(b, sh, [(0.10, k + 0.30), (0.44, k + 0.30), (0.44, k + 0.68), (0.90, k + 0.68)], 0.05, step=0.06)
            ticks(sh, k, 0.56, 0.72, 0.28, 3 + 2 * kind, 0.22, 0.05)
    for s in (0.06, 0.09):
        seam(b, sh, [(s, 0.0), (s, sh.n)], 0.045, step=0.3)

def ring_instances():
    out = []
    for i in range(24):
        a = 15.0 * i
        M = RZ(-a) @ T(0, RING_R, 0)
        out.append(('ring_seg_%02d' % i, 'ring_seg_mesh_%d' % ((i % 3) == 2), M))
    return out

# ---------------------------------------------------------------- iris: 24 m aperture lying flat (axis +Y), 9 blades
PIVOT_R = 12.6
def iris():
    node('iris')
    # the collar
    prof = [(12.2, -0.9), (13.0, -1.0), (15.2, -0.6), (15.0, 0.9), (13.6, 1.5), (12.4, 1.1), (12.15, 0.2)]
    b.lathe('sub_alien', prof, seg=72, smooth=25, closed_profile=True, wear=[0.4] * len(prof))
    def circle(r, y, a0, a1, w, n):
        pts = [np.array((r * math.sin(a), y, r * math.cos(a))) for a in np.linspace(a0, a1, n)]
        ribbon(b, pts, [(0, 1.0, 0)] * n, w)
    for k in range(9):
        a = 2 * math.pi * k / 9
        circle(14.3, 1.21, a + 0.05, a + 0.62, 0.09, 14)
        circle(13.8, 1.45, a + 0.05, a + 0.30, 0.05, 8)
        for i in range(k % 3 + 1):
            x = a + 0.40 + 0.07 * i
            ribbon(b, [np.array((r * math.sin(x), 1.46 if r < 13.9 else 1.25, r * math.cos(x))) for r in (13.65, 14.15)], [(0, 1.0, 0)] * 2, 0.07)
        with b.at(RY(math.degrees(a))):
            b.box('sub_alien', (1.7, 0.9, 1.5), pos=(0, 1.2, PIVOT_R + 0.2), bevel=0.3)
            b.ring('sub_alien', 0.30, 0.52, 1.75, seg=12) if False else b.cyl('sub_alien', 0.45, 0.35, pos=(0, 1.6, PIVOT_R), seg=9)
            with b.at(T(0, 1.962, PIVOT_R)):
                with b.glow(1.0):
                    b.ring('sub_alien', 0.22, 0.29, 0.012, seg=18)
    # blades
    wedge = math.radians(68)
    for k in range(9):
        a0 = 2 * math.pi * k / 9
        P = np.array((PIVOT_R * math.sin(a0), 0.0, PIVOT_R * math.cos(a0)))
        def S(s, u, a0=a0, P=P):
            """s: 0 rim -> 1 centre, u: 0..1 across the blade. Closed pose, pivot-local."""
            r = 12.25 - (12.25 - 0.25) * s
            a = a0 + u * wedge * (1 - 0.15 * s) + 0.62 * s ** 1.5
            y = -0.35 + 0.85 * u + 0.12 * math.sin(math.pi * u) + 0.25 * s
            return np.array((r * math.sin(a), y, r * math.cos(a))) - P
        node('iris_blade_%d' % (k + 1), T(P), parent='iris')
        ss = np.linspace(0, 1, 15); us = np.linspace(0, 1, 9)
        top = np.array([[S(s, u) for u in us] for s in ss])
        bot = top - np.array((0, 0.28, 0))
        def grid_(pts, up):
            nv, nu, _ = pts.shape
            V = pts.reshape(-1, 3); F = []
            for j in range(nv - 1):
                for i in range(nu - 1):
                    f = [j * nu + i, j * nu + i + 1, (j + 1) * nu + i + 1, (j + 1) * nu + i]
                    p = V[f]; n = np.cross(p, np.roll(p, -1, axis=0)).sum(axis=0)
                    if n[1] * up < 0: f = f[::-1]
                    F.append(f)
            b.poly('sub_alien', V, F, smooth=30)
        grid_(top, 1); grid_(bot, -1)
        border = list(top[0, :]) + list(top[1:, -1]) + list(top[-1, -2::-1]) + list(top[-2:0:-1, 0])
        centre = top.reshape(-1, 3).mean(axis=0)
        for i in range(len(border)):
            p, q = border[i], border[(i + 1) % len(border)]
            V = np.array([p, q, q - (0, 0.28, 0), p - (0, 0.28, 0)])
            n = np.cross(V[1] - V[0], V[3] - V[0]); f = [0, 1, 2, 3]
            if np.dot(n, (p + q) / 2 - centre) < 0: f = f[::-1]
            b.poly('sub_alien', V, [f])
        def line(path, w, n=18):
            pts = []
            for (s0, u0), (s1, u1) in zip(path[:-1], path[1:]):
                for t in np.linspace(0, 1, n):
                    pts.append(S(s0 + (s1 - s0) * t, u0 + (u1 - u0) * t) + (0, 0.02, 0))
            ribbon(b, pts, [(0, 1.0, 0)] * len(pts), w)
        line([(0.02, 0.93), (0.97, 0.93)], 0.09)
        line([(0.05, 0.85), (0.55, 0.85), (0.55, 0.62), (0.80, 0.62)], 0.055, 10)
        line([(0.05, 0.78), (0.34, 0.78), (0.34, 0.30), (0.52, 0.30)], 0.055, 10)
        for i in range(k % 3 + 2):
            line([(0.14 + 0.05 * i, 0.42), (0.14 + 0.05 * i, 0.58 + 0.06 * (i % 2))], 0.07, 5)

# ---------------------------------------------------------------- seeker: head + 12 segments, straight along +Z behind the head
def seeker():
    node('seeker')
    node('seeker_head', parent='seeker')
    L = 2.3
    def spine(s): return (0, 0, -2.3 + s * L * 0.96)
    head = Shard(spine, lambda s: 0.34 + 0.36 * math.sin(math.pi * min(1.0, 0.12 + s * 0.78)) ** 0.9 - (0.10 * max(0, s - 0.8) / 0.2),
                 twist=lambda s: -math.pi / 2 + 0.5 * s, n=3, bulge=2.1)
    skin(b, head, 20, 9)
    place, cen, out = break_end(b, head, 0.0, 9, [(0.84, 0.0), (0.80, -0.10), (0.55, -0.10), (0.50, -0.30), (0.26, -0.30), (0.22, -0.16)], seam_w=0.014, lit=(2,))
    break_end(b, head, 1.0, 9, [(0.6, -0.12)], seam_w=0.012, lit=())
    eye = cen + out * 0.02
    with b.glow(1.0):
        with b.at(look_y(eye, out)):
            b.lathe('sub_alien', [(0.075, -0.02), (0.060, 0.025), (0.030, 0.045), (0, 0.052)], seg=18)
    POINTS['pt_seeker_eye'] = (T(eye + out * 0.08), 'seeker_head')
    for k in range(3):
        seam(b, head, [(0.04, k + 0.12), (0.62, k + 0.12), (0.62, k + 0.40), (0.95, k + 0.40)], 0.014, step=0.03)
        ticks(head, k, 0.20, 0.34, 0.55, 2 + k, 0.2, 0.012)
    z = 0.0
    for i in range(12):
        name = 'seeker_seg_%d' % (i + 1)
        ln = 1.22 - 0.035 * i          # total about 14 m
        sc = 1.0 - 0.062 * i
        node(name, T(0, 0, z), parent='seeker')
        sp = lambda s, ln=ln: (0, 0, 0.09 + s * (ln - 0.16))
        sh = Shard(sp, lambda s, sc=sc: 0.62 * sc * (0.50 + 0.50 * math.sin(math.pi * (0.10 + 0.72 * s)) ** 0.8),
                   twist=lambda s, i=i: -math.pi / 2 + 0.70 * i + 0.55 * s, n=3, bulge=2.1)
        skin(b, sh, 7, 6)
        for end in (0.0, 1.0):
            break_end(b, sh, end, 6, [(0.62, 0.0), (0.56, -0.07 * sc), (0.24, -0.07 * sc)], seam_w=0.012 * (0.5 + sc / 2), lit=(1,) if end == 0 else ())
        for k in range(3):
            seam(b, sh, [(0.05, k + 0.12), (0.95, k + 0.12)], 0.016 * (0.5 + sc / 2), step=0.1)
        k = i % 3
        seam(b, sh, [(0.12, k + 0.32), (0.55, k + 0.32), (0.55, k + 0.70), (0.90, k + 0.70)], 0.012, step=0.05)
        ticks(sh, k, 0.66, 0.84, 0.30, 1 + i % 4, 0.2, 0.012)
        # the joint: a small dark drum that never quite touches either side
        with b.at(RX(90)):
            b.lathe('sub_alien', [(0, -0.075), (0.17 * sc, -0.06), (0.20 * sc, 0.0), (0.17 * sc, 0.06), (0, 0.075)], seg=9, smooth=25)
        if i % 2 == 0:
            # three swept vanes
            for k in range(3):
                th = -math.pi / 2 + 0.70 * i + 2 * math.pi * k / 3 + 0.25
                rad = np.array((math.cos(th), math.sin(th), 0))
                r0 = 0.62 * sc
                def vsp(q, rad=rad, r0=r0, ln=ln):
                    return rad * (r0 * (0.95 + 0.85 * q - 0.2 * q * q)) + np.array((0, 0, 0.3 * ln + q * q * ln * 1.0))
                v = Shard(vsp, lambda q, sc=sc: 0.085 * sc * (1 - 0.92 * q), twist=lambda q: 1.0, n=3, bulge=2.6, up=rad)
                skin(b, v, 9, 3)
                seam(b, v, [(0.05, 0.5), (0.85, 0.5)], 0.010, step=0.08)
        z += ln
    b.node = 'static'
    return z

def main():
    rib(); ring_segment(0); ring_segment(1); node('ring'); iris()
    total = seeker()
    data = glbout.collect(b)
    seg_nodes = [n for n in b.nodes if n.startswith('seeker_seg') or n == 'seeker_head']
    for names, dist, ns in ((['rib'], 1.5, 0.03), (['ring_seg_mesh_0'], 1.5, 0.03), (['ring_seg_mesh_1'], 1.5, 0.03),
                            (['iris'] + ['iris_blade_%d' % i for i in range(1, 10)], 1.5, 0.03), (seg_nodes, 0.4, 0.15)):
        sub = {k: v for k, v in data.items() if k[0] in names}
        glbout.colours(b, sub, statics=('static',), ao_dist=dist, noise_scale=ns)
    inst = ring_instances()

    def extra(g, ids):
        meshes = {}
        for kind in (0, 1):
            name = 'ring_seg_mesh_%d' % kind
            prims = [g.primitive(glbout.weld(data[name, m]), m) for m in glbout.MATS if (name, m) in data]
            g.j['meshes'].append(dict(name=name, primitives=prims)); meshes[name] = len(g.j['meshes']) - 1
        for name, mesh, M in inst:
            i = g.node(name, M, parent=ids['ring'])
            g.j['nodes'][i]['mesh'] = meshes[mesh]

    nodes = {n: v for n, v in b.nodes.items() if not n.startswith('ring_seg_mesh')}
    expo = {k: v for k, v in data.items() if not k[0].startswith('ring_seg_mesh')}
    counts = glbout.export('/home/claude/deep/sub/machine.glb', nodes, expo, points=POINTS, extra=extra)
    seg = {k: sum(len(d['P']) // 3 for (n, m), d in data.items() if n == 'ring_seg_mesh_%d' % k) for k in (0, 1)}
    ringt = sum(seg[int(m[-1])] for _, m, _ in inst)
    tot = dict(rib=counts['rib'], ring=ringt, iris=sum(v for k, v in counts.items() if k.startswith('iris')),
               seeker=sum(v for k, v in counts.items() if k.startswith('seeker')))
    print('machine', tot, 'total', sum(tot.values()), 'seeker length %.1f' % (total + 2.3))
    pickle.dump(dict(nodes=b.nodes, data=data, instances=[(n, m, M) for n, m, M in inst]), open('build/machine.pkl', 'wb'))

if __name__ == '__main__':
    main()
