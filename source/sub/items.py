"""items.glb: recorder, piece, ship_hull (+ ship_cable)."""
import math, json
import numpy as np
import bpy  # noqa
from kit import *
import atlas_sub as atlas
import glbout
from alien import *

b = Builder()

def SW(n):
    r = atlas.ITEMS[n].rect
    return ((r[0] + r[2] * 0.25) / atlas.SIZE, (r[1] + r[3] * 0.25) / atlas.SIZE,
            (r[0] + r[2] * 0.75) / atlas.SIZE, (r[1] + r[3] * 0.75) / atlas.SIZE), atlas.PPM

def node(name, M=None, parent=None):
    b.nodes[name] = dict(world=np.eye(4) if M is None else M, parent=parent)
    b.node = name

def recorder():
    node('recorder')
    # base frame 0.35 wide, capsule on top; origin at the middle so the claw takes hold of a handle or the body
    b.box('sub_steel', (0.35, 0.028, 0.24), pos=(0, -0.105, 0), bevel=0.008)
    for sx in (-1, 1):
        for sz in (-1, 1):
            b.bolt((sx * 0.155, -0.091, sz * 0.10), (0, 1, 0), r=0.009)
            b.box('sub_rubber', (0.05, 0.016, 0.035), pos=(sx * 0.145, -0.127, sz * 0.092), bevel=0.005)
    b.lathe('sub_orange', [(0, -0.092), (0.108, -0.090), (0.118, -0.078), (0.118, 0.050), (0.108, 0.078), (0.075, 0.098), (0.030, 0.108), (0, 0.110)],
            seg=32, wear=[0, 1, 1, 0.4, 1, 0.6, 1, 0])
    for y in (-0.070, 0.042):
        b.ring('sub_orange', 0.117, 0.129, 0.018, seg=32)
        with b.at(T(0, y, 0)):
            b.ring('sub_orange', 0.117, 0.129, 0.016, seg=32)
    with b.glow(0.3):
        for y in (-0.040, 0.012):
            b.lathe('sub_decal', [(0.1186, y), (0.1186, y + 0.022)], seg=32, swatch=SW('sw_tape'))
    for a in np.arange(0, 360, 45):
        ar = math.radians(a + 22)
        b.bolt((0.124 * math.sin(ar), 0.060, 0.124 * math.cos(ar)), (math.sin(ar), 0, math.cos(ar)), r=0.007)
    # two loop handles
    for s in (-1, 1):
        x = s * 0.085
        b.sweep('sub_steel', [(x, 0.075, -0.06), (x * 1.45, 0.150, -0.048), (x * 1.45, 0.150, 0.048), (x, 0.075, 0.06)], 0.012, sides=8, fillet=0.03)
        b.sweep('sub_rubber', [(x * 1.45, 0.150, -0.022), (x * 1.45, 0.150, 0.022)], 0.0155, sides=10)
    # name plate front and back
    for yaw in (0, 180):
        with b.at(RY(yaw), T(0, -0.0, 0.1215)):
            w, h = atlas.size('rec_tag'); k = 0.82
            b.box('sub_steel', (w * k + 0.012, h * k + 0.012, 0.014), pos=(0, -0.004, 0.009), bevel=0.002)
            b.quad('sub_decal', w * k, h * k, atlas.uv('rec_tag'), pos=(0, -0.004, 0.0166))
    # locator beacon
    b.cyl('sub_steel', 0.022, 0.022, pos=(0, 0.104, 0), seg=14)
    with b.glow(1.0):
        b.lathe('sub_decal', [(0.015, 0.126), (0.013, 0.140), (0, 0.146)], seg=14, swatch=SW('sw_amber'))

def piece():
    node('piece')
    L = 0.40
    def spine(s): return (0.030 * math.sin(math.pi * s) - 0.012, 0.018 * math.sin(2 * math.pi * s), (0.5 - s) * L)
    def radius(s):
        return 0.108 * (0.04 + 0.96 * math.sin(min(s / 0.68, 1.0) * math.pi / 2) ** 0.8) * (1 - 0.16 * max(0, s - 0.68) / 0.32)
    sh = Shard(spine, radius, twist=lambda s: 1.6 * s + 0.35, n=3, bulge=2.1)
    skin(b, sh, 44, 14)
    r1 = radius(1.0)
    break_end(b, sh, 1.0, 14, [(0.90, 0.0), (0.88, -0.014), (0.66, -0.014), (0.64, 0.006), (0.40, 0.006), (0.37, -0.030), (0.14, -0.030), (0.11, 0.018)],
              seam_w=0.0018, lit=(2, 4, 6))
    w = 0.0016
    for k in range(3):
        # three parallels 3 : 5 : 8 apart, the third jogging across to the next face
        for j, u in enumerate((0.16, 0.22, 0.32)):
            s_end = 0.80 - 0.09 * j
            seam(b, sh, [(0.16 + 0.05 * j, k + u), (s_end, k + u)], w * (1.0 if j else 1.5), step=0.02)
        seam(b, sh, [(0.80, k + 0.16), (0.80, k + 0.62), (0.90, k + 0.62), (0.90, k + 1.08), (0.985, k + 1.08)], w, step=0.015)
        seam(b, sh, [(0.42, k + 0.62), (0.62, k + 0.62), (0.62, k + 0.84), (0.50, k + 0.84), (0.50, k + 0.72), (0.56, k + 0.72)], w * 0.7, step=0.01)
        for i in range(k + 2):     # counting strokes: 2, 3, 4
            seam(b, sh, [(0.30 + 0.022 * i, k + 0.55), (0.30 + 0.022 * i, k + 0.78 + 0.04 * (i % 2))], w * 0.8, step=0.01)
    for s in (0.928, 0.946, 0.975):
        seam(b, sh, [(s, 0.0), (s, 3.0)], w * 0.7, step=0.02)
    # a hoop that goes most of the way round and touches nothing
    o, a, c, t = sh.frame(0.50)
    R = radius(0.50) + 0.020
    def hoop(s):
        x = math.radians(-35 + 250 * s)
        return o + a * R * math.cos(x) + c * R * math.sin(x)
    hp = Shard(hoop, lambda s: 0.0125 * math.sin(math.pi * (0.04 + 0.92 * s)) ** 0.5, twist=lambda s: 2.0 * s, n=3, bulge=1.3, up=t)
    skin(b, hp, 40, 4)
    break_end(b, hp, 0.0, 4, [(0.5, -0.002)], lit=(1,), seam_w=0.0012)
    break_end(b, hp, 1.0, 4, [(0.5, -0.002)], lit=(1,), seam_w=0.0012)
    seam(b, hp, [(0.08, 0.5), (0.92, 0.5)], 0.0011, step=0.012)

def hull_section(z):
    """half beam and draught along the 60 m hull; bow is -z."""
    t = z / 30.0
    if t < 0:
        half = 6.2 * max(0.0, 1 - (-t) ** 3.2) ** 0.75
        d = 3.6 * (1 - 0.25 * max(0, -t - 0.75) / 0.25)
    else:
        half = 6.2 - 1.7 * max(0, t - 0.55) / 0.45
        d = 3.6 - 2.4 * max(0, (t - 0.62) / 0.38) ** 1.6
    return max(half, 0.08), d

def ship():
    node('ship_hull')
    pool_x, pool_z = 2.0, 3.0
    zs = sorted(set(list(np.linspace(-30, 30, 49)) + [-pool_z, pool_z, -1.5, 1.5]))
    def section(z):
        h, d = hull_section(z)
        rb = min(1.6, h * 0.6, d * 0.8)
        pts = [(h, 0.6), (h, 0.0), (h, -d + rb)]
        for a in (20, 45, 70, 90):
            pts.append((h - rb + rb * math.cos(math.radians(a)), -d + rb - rb * math.sin(math.radians(a))))
        fx = h - rb
        inner = min(pool_x, fx * 0.9)
        pts += [(fx * 0.66 + inner * 0.34, -d), (inner, -d), (inner / 2, -d), (0, -d)]
        full = pts + [(-x, y) for x, y in pts[-2::-1]]
        return [(x, y, z) for x, y in full]
    S = [section(z) for z in zs]
    m = len(S[0])
    V = np.array([p for s in S for p in s])
    F = []; top = []
    for i in range(len(zs) - 1):
        zm = (zs[i] + zs[i + 1]) / 2
        for k in range(m - 1):
            q = [i * m + k, i * m + k + 1, (i + 1) * m + k + 1, (i + 1) * m + k]
            cen = V[q].mean(axis=0)
            if abs(zm) < pool_z and abs(cen[0]) < pool_x - 0.01 and cen[1] < -1:
                continue
            n = np.cross(V[q[2]] - V[q[0]], V[q[3]] - V[q[1]])
            if np.dot(n, cen - (0, 0.0, cen[2])) < 0:
                q = q[::-1]
            (top if k in (0, m - 2) else F).append(q)
    b.poly('sub_antifoul', V, F, smooth=45)
    b.poly('sub_white', V, top, smooth=45)
    for end in (0, len(zs) - 1):
        ring = list(range(end * m, end * m + m))
        cap = ring if end else ring[::-1]
        n = np.cross(V[cap[1]] - V[cap[0]], V[cap[3]] - V[cap[0]])
        tris = [[cap[0], cap[i], cap[i + 1]] for i in range(1, len(cap) - 1)]
        out = np.array((0, 0, 1.0 if end else -1.0))
        tris = [t if np.dot(np.cross(V[t[1]] - V[t[0]], V[t[2]] - V[t[0]]), out) > 0 else t[::-1] for t in tris]
        b.poly('sub_antifoul', V, tris, smooth=20)
    _, dp = hull_section(0)
    # moon pool: walls, coaming, a lit hatch above and lamps on the rim
    for sx, sz, w, dpth in ((1, 0, 0.12, pool_z * 2), (-1, 0, 0.12, pool_z * 2), (0, 1, pool_x * 2, 0.12), (0, -1, pool_x * 2, 0.12)):
        b.box('sub_steel', (w, dp, dpth), pos=(sx * (pool_x + 0.06), -dp / 2, sz * (pool_z + 0.06)), bevel=0.03)
        b.box('sub_orange', (w + 0.25 if sx else dpth * 0 + w + 0.4, 0.14, dpth + 0.4 if sx else 0.37),
              pos=(sx * (pool_x + 0.08), -dp - 0.04, sz * (pool_z + 0.08)), bevel=0.04)
    with b.glow(0.55):
        with b.at(T(0, -0.25, 0), RX(90)):
            b.quad('sub_decal', pool_x * 2, pool_z * 2, SW('sw_lampglass')[0])
    for x in (-1.0, 0.0, 1.0):
        b.box('sub_steel', (0.12, 0.12, pool_z * 2), pos=(x, -0.42, 0), bevel=0.02)
    for sx in (-1, 1):
        for z in (-2.2, 0, 2.2):
            with b.at(T(sx * (pool_x - 0.05), -dp + 0.35, z)):
                b.box('sub_steel', (0.14, 0.30, 0.42), bevel=0.03)
                with b.glow(1.0):
                    b.box('sub_decal', (0.04, 0.2, 0.3), pos=(-sx * 0.08, 0, 0), bevel=0.01, swatch=SW('sw_lampglass'), ring=False)
    # keel bar and bilge keels
    b.box('sub_antifoul', (0.35, 0.55, 17), pos=(0, -dp - 0.25, -13.5), bevel=0.08)
    b.box('sub_antifoul', (0.35, 0.55, 12), pos=(0, -dp - 0.25, 11.0), bevel=0.08)
    for s in (-1, 1):
        b.box('sub_antifoul', (0.14, 0.75, 22), pos=(s * 5.35, -3.35, -1), bevel=0.04)
    # bow thruster tunnel mouths
    for s in (-1, 1):
        h, d = hull_section(-21)
        with b.at(T(s * (h - 0.05), -2.2, -21), RZ(-90 * s)):
            b.ring('sub_steel', 0.62, 0.80, 0.14, seg=24)
            b.cyl('sub_dark', 0.63, 0.03, seg=24)
            b.box('sub_steel', (1.2, 0.05, 0.10), pos=(0, 0.07, 0))
            b.box('sub_steel', (0.10, 0.05, 1.2), pos=(0, 0.07, 0))
    # shafts, screws, rudders
    for s in (-1, 1):
        x = s * 2.6
        b.sweep('sub_steel', [(x * 0.8, -2.4, 17.0), (x, -3.1, 25.2)], 0.17, sides=10)
        for z in (22.0, 24.6):
            y = -2.4 - 0.7 * (z - 17) / 8.2
            b.sweep('sub_antifoul', [(x * 0.95, y, z), (x * 0.8, y + 1.4, z)], 0.13, sides=8)
        with b.at(T(x, -3.1, 25.6)):
            with b.at(RX(90)):
                b.lathe('sub_brass', [(0, -0.4), (0.30, -0.3), (0.32, 0.2), (0.18, 0.55), (0, 0.66)], seg=16, wear=[0, 1, 1, 1, 0])
            for k in range(4):
                with b.at(RZ(90 * k + 20 * s), T(0, 0.78, 0), RY(34)):
                    pts = [(-0.16, -0.55), (0.30, -0.45), (0.52, 0.0), (0.42, 0.42), (0.08, 0.60), (-0.26, 0.45), (-0.34, 0.0)]
                    b.prism('sub_brass', pts, 0.05, z0=-0.025, bevel=0.015)
        b.box('sub_antifoul', (0.22, 2.3, 1.25), pos=(x, -3.0, 27.3), bevel=0.09)
        b.sweep('sub_steel', [(x, -1.9, 27.0), (x, -1.0, 27.0)], 0.12, sides=8)
    for z in (-17, -9, 9, 16):
        for s in (-1, 1):
            b.box('sub_steel', (0.45, 0.10, 0.9), pos=(s * 3.2, -3.62, z), bevel=0.03)   # anodes
    node('ship_cable', T(0, -0.42, 0), parent='ship_hull')
    b.sweep('sub_dark', [(0, 0, 0), (0, -14.0, 0)], 0.045, sides=7)
    with b.at(T(0, -14.0, 0)):
        b.cyl('sub_orange', 0.22, 0.5, pos=(0, -0.5, 0), seg=14)
        b.sweep('sub_steel', [(0, -0.5, 0), (0, -0.75, 0), (0.18, -0.95, 0), (0.0, -1.1, 0), (-0.16, -0.95, 0)], 0.05, sides=8, fillet=0.08)
    b.node = 'static'

def main():
    recorder(); piece(); ship()
    data = glbout.collect(b)
    for names, dist, ns in ((('recorder', 'piece'), 0.1, 1.0), (('ship_hull', 'ship_cable'), 3.0, 0.03)):
        sub = {k: v for k, v in data.items() if k[0] in names}
        glbout.colours(b, sub, statics=('static',), ao_dist=dist, noise_scale=ns)
    counts = glbout.export('/home/claude/deep/sub/items.glb', {n: b.nodes[n] for n in b.nodes}, data)
    print('items', counts, 'total', sum(counts.values()))
    import pickle; pickle.dump(dict(nodes=b.nodes, data=data), open("build/items.pkl", "wb"))

if __name__ == '__main__':
    main()
