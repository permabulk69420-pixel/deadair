"""Submersible: geometry -> vertex-colour masks, lightmap UVs -> build/geo.pkl and sub.glb.  SUB space, metres, -Z front."""
import math, pickle, random, json, sys
import bpy  # noqa: F401  (provides mathutils)
import numpy as np
from kit import *
import atlas_sub as atlas
import glbout

OUT = '/home/claude/deep/sub'
C = np.array((0, 1.42, -0.10))        # bubble centre
R = 1.05
SILL_Y = 0.62
EL_SILL = math.degrees(math.asin((SILL_Y - C[1]) / R))
EL_TOP = 60.0
AZ_SIDE = 105.0
ZB = 0.55                              # rear bulkhead
EYE = np.array((0, 1.60, 0))
ZAXIS = RX(90)                         # local +Y -> +Z
RND = random.Random(4)

b = Builder()
SCREENS = {}
POINTS = {}

def sph(az, el, r=R):
    a, e = math.radians(az), math.radians(el)
    return C + r * np.array((math.cos(e) * math.sin(a), math.sin(e), -math.cos(e) * math.cos(a)))

def uvr(n):
    return atlas.uv(n)

def SW(n):
    r = atlas.ITEMS[n].rect
    return ((r[0] + r[2] * 0.25) / atlas.SIZE, (r[1] + r[3] * 0.25) / atlas.SIZE,
            (r[0] + r[2] * 0.75) / atlas.SIZE, (r[1] + r[3] * 0.75) / atlas.SIZE), atlas.PPM

def grid(mat, P, facing, smooth=70, uvscale=1.0, wear=None, **kw):
    """P: (nv, nu, 3) points; facing(p) -> direction the surface must face."""
    nv, nu, _ = P.shape
    V = P.reshape(-1, 3)
    tile = TILE.get(mat, 1.0)
    du = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P[nv // 2], axis=0), axis=1))]
    dv = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P[:, nu // 2], axis=0), axis=1))]
    F, UV = [], []
    for j in range(nv - 1):
        for i in range(nu - 1):
            f = [j * nu + i, j * nu + i + 1, (j + 1) * nu + i + 1, (j + 1) * nu + i]
            uv = [(du[i], -dv[j]), (du[i + 1], -dv[j]), (du[i + 1], -dv[j + 1]), (du[i], -dv[j + 1])]
            p = V[f]
            n = np.cross(p, np.roll(p, -1, axis=0)).sum(axis=0)
            if np.linalg.norm(n) < 1e-10:
                continue
            if np.dot(n, facing(p.mean(axis=0))) < 0:
                f = f[::-1]; uv = uv[::-1]
            F.append(f); UV.append(uv)
    if kw.get('swatch') is not None:
        UV = None
    b.poly(mat, V, F, smooth=smooth, uvs=UV, wear=wear, **kw)

def inward(p):
    return C - p

def patch(mat, az0, az1, el0, el1, r=R, naz=12, nel=8, zclip=ZB, **kw):
    P = np.array([[sph(a, e, r) for a in np.linspace(az0, az1, naz + 1)] for e in np.linspace(el0, el1, nel + 1)])
    P[..., 2] = np.minimum(P[..., 2], zclip)
    grid(mat, P, inward, **kw)

def pillow(mat, fn, facing, nu=7, nv=7, puff=0.035, smooth=75):
    """fn(u, v, lift) -> point; lift is metres off the backing."""
    def lift(u, v):
        s = max(0.0, math.sin(math.pi * u)) * max(0.0, math.sin(math.pi * v))
        return puff * s ** 0.22
    us = [0, .03, .1, .25, .5, .75, .9, .97, 1]
    P = np.array([[fn(u, v, lift(u, v)) for u in us] for v in us])
    W = np.array([[1.0 if (min(u, 1 - u) < .11 or min(v, 1 - v) < .11) else 0.0 for u in us] for v in us]).ravel()
    grid(mat, P, facing, smooth=smooth, wear=W * 0.9)

def ring_frame(mat, pts, ups, section, closed=False, **kw):
    """Loft a section along pts; axis a = toward bubble centre, b = ups."""
    frames = []
    for p, u in zip(pts, ups):
        a = norm(C - p)
        u = norm(u - a * np.dot(a, u))
        frames.append((p, a, u))
    b.loft(mat, section, frames, closed=closed, smooth=35, **kw)

def rect_section(a0, a1, hw, c=0.004):
    return [(a0, -hw + c), (a0, hw - c), (a0 + c, hw), (a1 - c, hw), (a1, hw - c), (a1, -hw + c), (a1 - c, -hw), (a0 + c, -hw)]

def tube(mat, pts, r, sides=8, fillet=None, caps=True):
    b.sweep(mat, pts, r, sides=sides, fillet=r * 2.5 if fillet is None else fillet, fseg=4, smooth=70, caps=caps)

def rod(mat, p0, p1, r, sides=8):
    b.sweep(mat, [p0, p1], r, sides=sides, smooth=70)

def cylz(mat, r, h, pos=(0, 0, 0), seg=20, **kw):
    """Cylinder along +Z of the current frame."""
    with b.at(T(pos), ZAXIS):
        b.cyl(mat, r, h, seg=seg, **kw)

def label(name, pos=(0, 0, 0), back='sub_brass', screws=True, t=0.004):
    """Plate lying in the current XY plane, facing +Z, back face at pos.z."""
    w, h = atlas.size(name)
    x, y, z = pos
    mx = 0.012 if screws else 0.003
    b.box(back, (w + 2 * mx, h + 0.006, t), pos=(x, y, z + t / 2), bevel=0.0015, ring=False)
    b.quad('sub_decal', w, h, uvr(name), pos=(x, y, z + t + 0.0006))
    if screws:
        for sx in (-1, 1):
            b.screw((x + sx * (w / 2 + mx / 2), y, z + t), (0, 0, 1), r=0.0038)

def facing_frame(pos, target=EYE):
    return look_z(pos, np.asarray(target) - np.asarray(pos))

# ====================================================================== bubble frames
def frames():
    # sill ring
    rs = math.sqrt(R * R - (SILL_Y - C[1]) ** 2)
    zc = math.degrees(math.acos(-(ZB - C[2]) / rs))
    azs = np.linspace(-zc, zc, 90)
    pts = [sph(a, EL_SILL, R) for a in azs]
    ring_frame('sub_paint', pts, [np.array((0, 1.0, 0))] * len(pts), rect_section(-0.016, 0.030, 0.022, 0.006))
    ring_frame('sub_rubber', [sph(a, EL_SILL + 1.45, R) for a in azs], [np.array((0, 1.0, 0))] * len(pts),
               rect_section(-0.004, 0.008, 0.006, 0.002))
    for a in np.arange(-150, 151, 12.0):
        p = sph(a, EL_SILL, R - 0.030)
        b.bolt(p, norm(C - p), r=0.0065)
    # top collar
    azs = np.linspace(0, 360, 73)[:-1]
    pts = [sph(a, EL_TOP, R) for a in azs]
    ring_frame('sub_paint', pts, [np.array((0, 1.0, 0))] * len(pts), rect_section(-0.016, 0.030, 0.022, 0.006), closed=True)
    ring_frame('sub_rubber', [sph(a, EL_TOP - 1.45, R) for a in azs], [np.array((0, 1.0, 0))] * len(pts),
               rect_section(-0.004, 0.008, 0.006, 0.002), closed=True)
    for a in np.arange(0, 360, 15.0):
        p = sph(a, EL_TOP, R - 0.030)
        b.bolt(p, norm(C - p), r=0.0065)
    # side meridians
    for s in (-1, 1):
        els = np.linspace(EL_SILL, EL_TOP, 30)
        tang = np.array((math.cos(math.radians(s * AZ_SIDE)), 0, math.sin(math.radians(s * AZ_SIDE))))
        ring_frame('sub_paint', [sph(s * AZ_SIDE, e) for e in els], [tang] * len(els), rect_section(-0.016, 0.028, 0.024, 0.006))
        ring_frame('sub_rubber', [sph(s * (AZ_SIDE - 1.7), e) for e in els], [tang] * len(els), rect_section(-0.004, 0.008, 0.006, 0.002))
        for e in np.arange(-42, 56, 12.0):
            p = sph(s * AZ_SIDE, e, R - 0.028)
            b.bolt(p, norm(C - p), r=0.0065)

# ====================================================================== cap and hatch
def cap():
    patch('sub_paint', 0, 360, EL_TOP, 89.9, R + 0.004, naz=48, nel=8, zclip=9)
    ytop = C[1] + R
    with b.at(T(0, ytop - 0.040, C[2])):
        b.ring('sub_paint', 0.215, 0.262, 0.030, seg=40, bevel=0.006)
        b.ring('sub_rubber', 0.200, 0.217, 0.022, seg=40, bevel=0.004)
        with b.at(T(0, 0.012, 0)):
            b.lathe('sub_paint', [(0, 0.000), (0.09, 0.002), (0.20, 0.010)], seg=32)
        for k in range(6):
            a = math.radians(30 + 60 * k)
            with b.at(RY(30 + 60 * k)):
                b.box('sub_steel', (0.030, 0.014, 0.060), pos=(0, -0.004, 0.215), bevel=0.004)
                b.bolt((0, -0.011, 0.232), (0, -1, 0), r=0.008)
        b.box('sub_steel', (0.14, 0.028, 0.030), pos=(0, 0.000, 0.262), bevel=0.008)
    # two ribs across the cap
    for az in (58, -58, 122, -122):
        els = np.linspace(EL_TOP + 1, 75, 8)
        t = np.array((math.cos(math.radians(az)), 0, math.sin(math.radians(az))))
        ring_frame('sub_paint', [sph(az, e) for e in els], [t] * len(els), rect_section(-0.012, 0.018, 0.012, 0.004))
    # pipes round the cap, one either side, dropping behind the side frames
    for s, mat, r, el in ((1, 'sub_brass', 0.011, 64.5), (-1, 'sub_steel', 0.014, 64.5), (1, 'sub_steel', 0.007, 68.0)):
        pts = [sph(s * a, el, R - 0.030) for a in np.linspace(18, 112, 14)]
        pts += [sph(s * 113, e, R - 0.032) for e in np.linspace(el - 8, -40, 12)]
        tube(mat, pts, r, sides=8, fillet=0.03)
        for a in (32, 62, 92):
            p = sph(s * a, el, R - 0.030)
            with b.at(look_z(p, C - p)):
                b.box('sub_dark', (0.030, 0.036, 0.020), pos=(0, 0, -0.004), bevel=0.004)

# ====================================================================== rear: side shell, bulkhead
def rear():
    for s in (-1, 1):
        patch('sub_paint', s * AZ_SIDE, s * 180, EL_SILL, EL_TOP, R + 0.010, naz=16, nel=14)
        # quilted pads between the side frame and the bulkhead
        for el0, el1 in ((-47, -16), (-13, 20), (23, 56)):
            def fn(u, v, lift, el0=el0, el1=el1, s=s):
                az = s * (108.5 + u * 19.5); el = el0 + v * (el1 - el0)
                p = sph(az, el, R + 0.006 - lift)
                p[2] = min(p[2], ZB - 0.004 - lift)
                return p
            pillow('sub_pad', fn, inward, puff=0.034)
    # bulkhead disc
    rc = math.sqrt(R * R - (ZB - C[2]) ** 2) + 0.012
    ang = np.linspace(0, 2 * math.pi, 65)[:-1]
    pts = [(rc * math.cos(a), max(C[1] + rc * math.sin(a), SILL_Y - 0.02), ZB) for a in ang]
    V = [(0, 1.42, ZB - 0.003)] + [(x, y, ZB - 0.003) for x, y, _ in pts]
    F = [[0, 1 + (i + 1) % 64, 1 + i] for i in range(64)]
    b.poly('sub_paint', V, F, smooth=30)
    b.box('sub_paint', (0.72, SILL_Y, 0.02), pos=(0, SILL_Y / 2, ZB + 0.012))
    # flanged edge
    with b.at(T(0, 1.42, ZB - 0.011), ZAXIS):
        b.ring('sub_steel', rc - 0.085, rc - 0.055, 0.008, seg=64)
    for a in np.arange(15, 360, 18):
        x, y = (rc - 0.07) * math.cos(math.radians(a)), 1.42 + (rc - 0.07) * math.sin(math.radians(a))
        if y > SILL_Y:
            b.bolt((x, y, ZB - 0.009), (0, 0, -1), r=0.008)
    # padding, head height
    for ix in (-1, 0, 1):
        for y0, y1 in ((1.34, 1.64), (1.67, 1.97)):
            def fn(u, v, lift, ix=ix, y0=y0, y1=y1):
                return np.array((ix * 0.30 + (u - 0.5) * 0.27, y0 + v * (y1 - y0), ZB - 0.008 - lift))
            pillow('sub_pad', fn, lambda p: np.array((0, 0, -1.0)), puff=0.035)
    # locker
    with b.at(T(0, 1.14, ZB - 0.03)):
        b.box('sub_paint', (0.40, 0.30, 0.06), bevel=0.014)
        b.box('sub_paint', (0.35, 0.25, 0.012), pos=(0, 0, -0.033), bevel=0.005)
        for sx in (-1, 1):
            b.box('sub_steel', (0.03, 0.05, 0.016), pos=(sx * 0.13, 0.11, -0.045), bevel=0.004)
    # air cylinders
    for x in (-0.50, 0.50):
        with b.at(T(x, 0.58, ZB - 0.095)):
            b.lathe('sub_decal', [(0, 0), (0.06, 0.004), (0.078, 0.03), (0.078, 0.56), (0.066, 0.61), (0.028, 0.645), (0.028, 0.66), (0, 0.66)],
                    seg=18, swatch=SW('sw_olive'), wear=[0, 1, 1, 1, 1, 0, 0, 0])
            b.cyl('sub_brass', 0.022, 0.045, pos=(0, 0.66, 0), seg=10)
            b.cyl('sub_dark', 0.034, 0.014, pos=(0, 0.712, 0), seg=12)
            for y in (0.14, 0.47):
                with b.at(T(0, y, 0)):
                    b.ring('sub_steel', 0.079, 0.086, 0.030, seg=24)
                b.box('sub_steel', (0.05, 0.030, 0.03), pos=(0, y + 0.015, 0.082), bevel=0.004)
    for x in (-0.5, 0.5):
        tube('sub_brass', [(x, 1.27, ZB - 0.095), (x, 1.31, ZB - 0.095), (x * 0.5, 1.31, ZB - 0.03), (x * 0.45, 0.95, ZB - 0.02)], 0.008)
    # fire extinguisher
    with b.at(T(0.30, 0.50, ZB - 0.07)):
        b.lathe('sub_decal', [(0, 0), (0.05, 0.004), (0.055, 0.03), (0.055, 0.30), (0.02, 0.34), (0, 0.34)], seg=16,
                swatch=SW('sw_red'), wear=[0, 1, 1, 1, 0, 0])
        b.cyl('sub_dark', 0.018, 0.05, pos=(0, 0.34, 0), seg=10)
        b.box('sub_dark', (0.09, 0.014, 0.02), pos=(-0.02, 0.385, 0), bevel=0.004)

# ====================================================================== tub, floor, seat
def tub():
    rs = math.sqrt(R * R - (SILL_Y - C[1]) ** 2) + 0.004
    az = np.linspace(0, 2 * math.pi, 65)
    P = np.array([[(rs * math.sin(a), y, min(C[2] - rs * math.cos(a), ZB)) for a in az] for y in (0.0, 0.2, 0.45, 0.60)])
    grid('sub_paint', P, lambda p: np.array((0, 0.3, C[2])) - np.array((p[0], p[1], p[2])))
    V = [(0, 0.012, C[2])] + [(rs * math.sin(a), 0.012, min(C[2] - rs * math.cos(a), ZB)) for a in az[:-1]]
    F = [[0, 1 + i, 1 + (i + 1) % 64] for i in range(64)]
    for i, f in enumerate(F):
        p = np.array(V)[f]
        if np.cross(p[1] - p[0], p[2] - p[0])[1] < 0: F[i] = f[::-1]
    b.poly('sub_dark', V, F, smooth=30)
    # grating
    for x in np.arange(-0.56, 0.57, 0.08):
        half = math.sqrt(max(0, 0.62 ** 2 - x * x))
        z0, z1 = C[2] - half, min(C[2] + half, ZB - 0.02)
        with b.importance(0.5):
            b.box('sub_steel', (0.028, 0.016, z1 - z0), pos=(x, 0.040, (z0 + z1) / 2), bevel=0.004, ring=False)
    # cable runs around the tub
    for y, r, col in ((0.50, 0.012, 'sub_rubber'), (0.47, 0.008, 'cable_y'), (0.445, 0.008, 'cable_b'), (0.22, 0.020, 'sub_steel')):
        pts = [(( rs - 0.028) * math.sin(a), y, C[2] - (rs - 0.028) * math.cos(a)) for a in np.radians(np.linspace(-125, 125, 36))]
        if col.startswith('cable'):
            b.sweep('sub_decal', pts, r, sides=6, smooth=70, swatch=SW('sw_' + col))
        else:
            tube(col, pts, r, sides=8, fillet=0.02)
    for a in np.radians(np.arange(-110, 111, 27.5)):
        p = np.array(((rs - 0.02) * math.sin(a), 0.475, C[2] - (rs - 0.02) * math.cos(a)))
        with b.at(T(p), RY(-math.degrees(a))):
            b.box('sub_steel', (0.022, 0.095, 0.035), bevel=0.004)
    for a, w in ((-38, 0.20), (44, 0.15), (-95, 0.14)):
        ar = math.radians(a)
        p = np.array(((rs - 0.035) * math.sin(ar), 0.33, C[2] - (rs - 0.035) * math.cos(ar)))
        with b.at(look_z(p, (-math.sin(ar), 0, math.cos(ar)))):
            b.box('sub_paint', (w, 0.14, 0.06), bevel=0.012)
            b.screws4(w, 0.14, 0.031, inset=0.018)
            for i in range(3):
                cylz('sub_dark', 0.012, 0.02, pos=(-0.04 + i * 0.04, -0.035, 0.03), seg=10)
    # seat
    with b.at(T(0, 0, 0.16)):
        b.box('sub_steel', (0.07, 0.42, 0.07), pos=(0, 0.21, 0), bevel=0.01)
        b.box('sub_paint', (0.30, 0.04, 0.30), pos=(0, 0.45, 0), bevel=0.01)
        def seat(u, v, lift):
            return np.array(((u - 0.5) * 0.42, 0.48 + lift, -0.19 + v * 0.38))
        pillow('sub_pad', seat, lambda p: np.array((0, 1.0, 0)), puff=0.075)
        with b.at(T(0, 0.55, 0.20), RX(8)):
            b.box('sub_paint', (0.40, 0.64, 0.05), pos=(0, 0.33, 0.03), bevel=0.018)
            for x0, x1 in ((-0.195, -0.095), (-0.095, 0.095), (0.095, 0.195)):
                def back(u, v, lift, x0=x0, x1=x1):
                    return np.array((x0 + u * (x1 - x0), 0.02 + v * 0.62, 0.003 - lift))
                pillow('sub_pad', back, lambda p: np.array((0, 0, -1.0)), puff=0.055)
    # harness straps
    for x in (-0.13, 0.13):
        b.sweep('sub_dark', [(x, 1.19, 0.33), (x * 1.05, 1.00, 0.285), (x * 1.2, 0.72, 0.225), (x * 1.6, 0.56, 0.12)], 0.012, sides=5, fillet=0.05)
        b.box('sub_steel', (0.05, 0.065, 0.02), pos=(x * 1.1, 0.86, 0.247), bevel=0.006)

# ====================================================================== dash
SPOS = np.array((0, 0.98, -0.60))
TILT = math.radians(50)
NRM = np.array((0, math.sin(TILT), math.cos(TILT)))
UP = np.array((0, math.cos(TILT), -math.sin(TILT)))
DASH = basis((1, 0, 0), UP, NRM, SPOS)
KNOB_HOME = np.array((0, 0.90, -0.46))
G_DEPTH = (-0.155, -0.122)
G_AIR = (0.155, -0.122)

def dash():
    outline = [(-0.090, 0.075), (0.090, 0.075), (0.228, 0.028), (0.232, -0.188), (0.130, -0.252), (-0.130, -0.252), (-0.232, -0.188), (-0.228, 0.028)]
    with b.at(DASH):
        with b.importance(1.6):
            b.prism('sub_paint', outline, 0.034, z0=-0.034, bevel=0.008)
        # padded lip along the edges, not across the top
        lip = [(-0.228, 0.034), (-0.238, -0.19), (-0.133, -0.258), (0.133, -0.258), (0.238, -0.19), (0.228, 0.034)]
        tube('sub_rubber', [(x, y, -0.006) for x, y in lip], 0.012, sides=10, fillet=0.03)
        for x, y in ((-0.214, 0.012), (0.214, 0.012), (-0.214, -0.182), (0.214, -0.182), (-0.115, -0.232), (0.115, -0.232)):
            b.screw((x, y, 0.0005), (0, 0, 1), r=0.0065)
        # screen surround
        with b.at(ZAXIS):
            with b.at(T(0, -0.028, 0)):
                b.cyl('sub_dark', 0.108, 0.028, seg=48)
            b.lathe('sub_dark', [(0.1005, 0.0), (0.118, 0.0), (0.117, 0.014), (0.110, 0.019), (0.101, 0.009)], seg=48,
                    closed_profile=True, wear=[0, 1, 1, 1, 0], smooth=35)
        for k in range(6):
            a = math.radians(30 + 60 * k)
            b.screw((0.1095 * math.cos(a), 0.1095 * math.sin(a), 0.0185), (0, 0, 1), r=0.0042)
        for gx, gy, name, mv in ((*G_DEPTH, 'dial_depth', 'mv_needle_depth'), (*G_AIR, 'dial_air', 'mv_needle_air')):
            with b.at(T(gx, gy, 0)):
                with b.at(ZAXIS):
                    b.lathe('sub_brass', [(0.0485, 0.0), (0.060, 0.0), (0.059, 0.014), (0.054, 0.019), (0.049, 0.010)], seg=36,
                            closed_profile=True, wear=[0, 1, 1, 1, 0], smooth=35)
                with b.importance(2.0):
                    b.disc('sub_decal', 0.0495, uvr(name), z=0.0045, seg=36)
                with b.mover(mv, T(0, 0, 0.0085) @ RZ(135)):
                    b.prism('sub_decal', [(-0.0032, -0.010), (0.0032, -0.010), (0.0009, 0.041), (-0.0009, 0.041)], 0.0016, bevel=0.0004,
                            swatch=SW('sw_needlered'))
                    cylz('sub_dark', 0.0075, 0.005, pos=(0, 0, 0.001), seg=12)
        label('depth', (-0.158, -0.046, 0), screws=False)
        label('air', (0.158, -0.046, 0), screws=False)
        label('sonar', (0, -0.224, 0), screws=True)
        label('maker', (0.166, 0.006, 0), screws=False) if False else None
        # two pilot lamps, upper left; a fuse cover upper right
        for x, col in ((-0.180, 'sw_green'), (-0.146, 'sw_amber')):
            with b.at(T(x, -0.004, 0), ZAXIS):
                b.ring('sub_brass', 0.0085, 0.013, 0.008, seg=16)
                with b.glow(0.8):
                    b.lathe('sub_decal', [(0.0088, 0.002), (0.007, 0.010), (0, 0.012)], seg=14, swatch=SW(col))
        with b.at(T(0.165, -0.004, 0)):
            b.box('sub_dark', (0.066, 0.036, 0.014), pos=(0, 0, 0.007), bevel=0.005)
            for i in range(3):
                cylz('sub_brass', 0.0065, 0.007, pos=(-0.019 + 0.019 * i, 0, 0.013), seg=10)
        # knob collar
        ky = -0.159
        with b.at(T(0, ky, 0), ZAXIS):
            b.lathe('sub_steel', [(0.0365, 0.0), (0.050, 0.0), (0.049, 0.008), (0.044, 0.012), (0.0368, 0.010)], seg=32,
                    closed_profile=True, wear=[0, 1, 1, 1, 0], smooth=35)
    # ping knob
    KF = basis((1, 0, 0), NRM, -UP, KNOB_HOME)
    with b.mover('mv_ping', KF):
        b.lathe('sub_decal', [(0, -0.050), (0.0352, -0.050), (0.0352, -0.012), (0.0345, -0.006)], seg=32, swatch=SW('sw_black'), wear=[0, 0, 1, 1])
        b.lathe('sub_orange', [(0.0348, -0.010), (0.0345, -0.001), (0.031, 0.005), (0.022, 0.009), (0, 0.011)], seg=32, wear=[0.2, 1, 1, 0.4, 0])
        for k in range(24):
            with b.at(RY(k * 15)):
                b.box('sub_dark', (0.004, 0.026, 0.004), pos=(0, -0.022, 0.0352), bevel=0.001, ring=False)
    # screen
    n = 56
    V = [(0, 0, 0)] + [(0.101 * math.cos(2 * math.pi * i / n), 0.101 * math.sin(2 * math.pi * i / n), 0) for i in range(n)]
    UVS = [(0.5 + x / 0.202, 0.5 - y / 0.202) for x, y, _ in V]
    I = [q for i in range(n) for q in (0, 1 + i, 1 + (i + 1) % n)]
    SCREENS['scr_sonar'] = dict(matrix=DASH @ T(0, 0, 0.0065), verts=np.array(V, np.float32), uvs=np.array(UVS, np.float32),
                               tris=np.array(I, np.uint32), normals=np.array([(0, 0, 1)] * (n + 1), np.float32))
    # pedestal under the panel
    b.box('sub_paint', (0.20, 0.76, 0.12), pos=(0, 0.38, -0.665), bevel=0.02)
    b.box('sub_steel', (0.27, 0.025, 0.19), pos=(0, 0.015, -0.665), bevel=0.006)
    b.box('sub_paint', (0.30, 0.09, 0.09), pos=(0, 0.79, -0.625), bevel=0.02)
    for x, col in ((-0.055, 'cable_r'), (-0.025, 'cable_y'), (0.03, 'cable_b')):
        b.sweep('sub_decal', [(x, 0.80, -0.55), (x, 0.62, -0.58), (x * 1.8, 0.30, -0.56), (x * 3, 0.06, -0.62)], 0.008, sides=6, fillet=0.08, swatch=SW('sw_' + col))
    tube('sub_rubber', [(0.06, 0.80, -0.55), (0.085, 0.55, -0.55), (0.07, 0.20, -0.58), (0.2, 0.05, -0.70)], 0.018, sides=8, fillet=0.08)
    for sx in (-1, 1):
        for y in (0.2, 0.62):
            b.bolt((sx * 0.07, y, -0.604), (0, 0, 1), r=0.01)

# ====================================================================== consoles, grips
DRIVE_HOME = np.array((-0.27, 1.10, -0.42))
CLAW_HOME = np.array((0.27, 1.10, -0.42))
DRIVE_PIVOT = np.array((-0.31, 0.775, -0.33))
CLAW_SHOULDER = np.array((0.445, 0.765, -0.13))
CLAW_L = 0.28
GRIP_LOW = np.array((0, -0.068, 0))

def consoles():
    for s in (-1, 1):
        x = s * 0.435
        b.box('sub_paint', (0.17, 0.13, 0.62), pos=(x, 0.685, 0.02), bevel=0.028)
        b.box('sub_steel', (0.182, 0.020, 0.632), pos=(x, 0.617, 0.02), bevel=0.006)
        def arm(u, v, lift, x=x):
            return np.array((x + (u - 0.5) * 0.14, 0.749 + lift, 0.02 + v * 0.29))
        pillow('sub_pad', arm, lambda p: np.array((0, 1.0, 0)), puff=0.028)
        for z in (-0.20, 0.24):
            b.box('sub_paint', (0.06, 0.60, 0.06), pos=(s * 0.45, 0.31, z), bevel=0.012)
        for z in (-0.22, -0.10, 0.02, 0.14, 0.26):
            b.screw((x + s * 0.0855, 0.685, z), (s, 0, 0), r=0.006)
        # gimbal / shoulder pod
        p = DRIVE_PIVOT if s < 0 else CLAW_SHOULDER
        with b.at(T(p[0], 0.70, p[2])):
            b.cyl('sub_paint', 0.068, p[1] - 0.735, seg=28)
            with b.at(T(0, p[1] - 0.737, 0)):
                b.ring('sub_steel', 0.040, 0.064, 0.016, seg=28)
                for k in range(6):
                    a = math.radians(30 + 60 * k)
                    b.bolt((0.053 * math.cos(a), 0.016, 0.053 * math.sin(a)), (0, 1, 0), r=0.0055)
        tube('sub_paint', [(s * 0.39, 0.66, -0.22), (p[0], 0.70, p[2])], 0.035, sides=10)
    # name plates on little tabs in front of each handle
    for s, name in ((-1, 'drive'), (1, 'claw')):
        pos = np.array((s * 0.435, 0.955, -0.550))
        tube('sub_steel', [(s * 0.40, 0.72, -0.28), (s * 0.43, 0.75, -0.55), pos + (0, -0.01, -0.012)], 0.010, sides=8, fillet=0.04)
        with b.at(facing_frame(pos)), b.importance(2.0):
            label(name, (0, 0, -0.002), screws=True, t=0.007)

def grip_common(cap_mat, cap_sw=None):
    prof = [(0, -0.062), (0.0165, -0.060)]
    y = -0.052
    while y < 0.040:
        prof += [(0.0170, y), (0.0170, y + 0.009), (0.0148, y + 0.0115), (0.0148, y + 0.0135)]
        y += 0.0175
    prof += [(0.0172, 0.048), (0.0172, 0.058)]
    b.lathe('sub_rubber', prof, seg=20, smooth=45, wear=[0.3] * len(prof))
    with b.at(T(0, -0.072, 0)):
        b.cyl('sub_steel', 0.0215, 0.012, seg=20)
    b.cyl('sub_steel', 0.0195, 0.006, pos=(0, 0.056, 0), seg=20)
    b.lathe(cap_mat, [(0.0182, 0.062), (0.0182, 0.070), (0.014, 0.077), (0.007, 0.080), (0, 0.081)], seg=20, wear=[0.3, 1, 1, 0.3, 0],
            **({'swatch': SW(cap_sw)} if cap_sw else {}))

def grips():
    with b.mover('mv_drive', T(DRIVE_HOME)):
        grip_common('sub_orange')
    with b.mover('mv_claw_master', T(CLAW_HOME)):
        grip_common('sub_decal', 'sw_white')
        # little thumb paddle and a pincer yoke under the grip
        b.box('sub_orange', (0.012, 0.034, 0.010), pos=(-0.020, 0.040, 0.004), bevel=0.003)
        for sx in (-1, 1):
            b.box('sub_steel', (0.008, 0.038, 0.016), pos=(sx * 0.022, -0.078, 0), bevel=0.002)
        with b.at(T(-0.029, -0.090, 0), RZ(-90)):
            b.cyl('sub_brass', 0.008, 0.058, seg=10)
    # drive stalk: pivot at the gimbal, +Y towards the grip, stretched by the game
    A = DRIVE_HOME + GRIP_LOW
    L = float(np.linalg.norm(A - DRIVE_PIVOT))
    with b.mover('mv_drive_stalk', look_y(DRIVE_PIVOT, A - DRIVE_PIVOT)):
        prof = [(0, -0.01), (0.045, -0.008)]
        for i in range(7):
            y = 0.004 + i * 0.019
            r = 0.043 - i * 0.0038
            prof += [(r, y), (r * 0.72, y + 0.0095)]
        prof += [(0.0135, 0.14), (0.0135, 0.15), (0, 0.15)]
        b.lathe('sub_rubber', prof, seg=20, smooth=30, wear=[0.4] * len(prof))
        b.cyl('sub_steel', 0.0095, L - 0.13, pos=(0, 0.13, 0), seg=12)
        b.cyl('sub_brass', 0.013, 0.016, pos=(0, L - 0.020, 0), seg=14)
    # claw master linkage: two equal links, game solves the elbow
    S = CLAW_SHOULDER; W = CLAW_HOME + np.array((0, -0.090, 0))
    E = ik(S, W, CLAW_L)
    for name, a, c in (('mv_claw_link1', S, E), ('mv_claw_link2', E, W)):
        with b.mover(name, look_y(a, c - a)):
            for sx in (-1, 1):
                b.box('sub_paint', (0.008, CLAW_L, 0.024), pos=(sx * 0.013, CLAW_L / 2, 0), bevel=0.003)
            for y in (0.0, CLAW_L):
                with b.at(T(-0.024, y, 0), RZ(-90)):
                    b.cyl('sub_steel', 0.019 if y == 0 else 0.015, 0.048, seg=14)
            b.cyl('sub_steel', 0.006, CLAW_L - 0.07, pos=(0, 0.035, 0), seg=8)
    return E

def ik(S, W, L):
    d = W - S; D = np.linalg.norm(d); u = d / D
    pole = np.array((1.0, -0.6, 0.2)); pole -= u * np.dot(pole, u); pole = norm(pole)
    h = math.sqrt(max(L * L - (D / 2) ** 2, 0))
    return S + u * D / 2 + pole * h

# ====================================================================== overhead pull, lamp, speaker
PULL_HOME = np.array((0.16, 1.98, -0.30))
CABIN_LAMP = np.array((-0.50, 2.02, 0.20))
SPEAKER = np.array((0.56, 1.86, 0.22))

def overhead():
    x, _, z = PULL_HOME
    ytop = C[1] + math.sqrt(R * R - x * x - (z - C[2]) ** 2)
    with b.at(T(x, 0, z)):
        with b.at(T(0, 2.13, 0)):
            b.ring('sub_paint', 0.0095, 0.022, ytop - 2.13 + 0.01, seg=20)
            b.ring('sub_brass', 0.0095, 0.027, 0.020, seg=20)
        with b.at(T(0, ytop - 0.020, 0)):
            b.cyl('sub_paint', 0.055, 0.030, seg=24)
    with b.at(facing_frame((x, 2.118, z + 0.040))), b.importance(2.0):
        label('lights', (0, 0, 0), screws=True, t=0.006)
    with b.mover('mv_light_pull', T(PULL_HOME)):
        with b.at(T(-0.052, 0, 0), RZ(-90)):
            b.cyl('sub_orange', 0.017, 0.104, seg=18, bevel=0.006)
        for sx in (-1, 1):
            with b.at(T(sx * 0.052 - 0.005, 0, 0), RZ(-90)):
                b.cyl('sub_steel', 0.019, 0.010, seg=18)
        with b.at(T(0, 0, 0), RZ(-90)):
            with b.at(T(0, -0.012, 0)):
                b.cyl('sub_steel', 0.019, 0.024, seg=18)
        b.cyl('sub_steel', 0.0065, 0.30, pos=(0, 0.012, 0), seg=10)

def lamp_and_speaker():
    p = CABIN_LAMP
    wall = C + norm(p - C) * (R + 0.01)
    tube('sub_steel', [wall, p + (-0.0, 0.085, 0.0) + norm(wall - p) * 0.08, p + (0, 0.075, 0)], 0.010, sides=8, fillet=0.04)
    with b.at(look_z(wall, C - wall)):
        cylz('sub_paint', 0.045, 0.02, seg=20)
    with b.at(T(p)):
        b.lathe('sub_brass', [(0.022, 0.038), (0.050, 0.042), (0.056, 0.055), (0.030, 0.085), (0, 0.090)], seg=24, wear=[0, 1, 1, 0.5, 0])
        with b.glow(1.0):
            b.lathe('sub_decal', [(0, -0.050), (0.022, -0.042), (0.033, -0.022), (0.034, 0.010), (0.028, 0.040)], seg=20, swatch=SW('sw_warmglass'))
        for k in range(6):
            a = 2 * math.pi * k / 6
            pts = [(r * math.cos(a), y, r * math.sin(a)) for r, y in ((0.048, 0.042), (0.050, -0.010), (0.038, -0.052), (0.001, -0.066))]
            b.sweep('sub_steel', pts, 0.0028, sides=5, fillet=0.02)
        with b.at(T(0, -0.012, 0), RX(90)):
            b.torus('sub_steel', 0.050, 0.003, seg=28, sides=6)
    with b.at(facing_frame(SPEAKER)):
        b.box('sub_paint', (0.135, 0.135, 0.055), pos=(0, 0, -0.030), bevel=0.018)
        cylz('sub_dark', 0.052, 0.006, pos=(0, 0, -0.004), seg=32)
        for k in range(-3, 4):
            h = 2 * math.sqrt(0.052 ** 2 - (k * 0.0135) ** 2)
            b.box('sub_steel', (h, 0.0055, 0.006), pos=(0, k * 0.0135, 0.004), bevel=0.0015, ring=False)
        with b.at(ZAXIS):
            b.ring('sub_steel', 0.050, 0.060, 0.008, seg=32)
        b.screws4(0.135, 0.135, -0.002, inset=0.015)
    wall = C + norm(SPEAKER - C) * (R + 0.01)
    tube('sub_steel', [SPEAKER + norm(wall - SPEAKER) * 0.05, wall], 0.018, sides=8)
    b.sweep('sub_rubber', [SPEAKER + (0.05, -0.05, 0.03), SPEAKER + (0.09, -0.2, 0.06), sph(114, 2, R - 0.02), sph(113, -40, R - 0.02)], 0.007, sides=6, fillet=0.1)

# ====================================================================== the few personal things
def personal():
    # thermos in its ring on the left console
    with b.at(T(-0.455, 0.750, -0.135)):
        b.ring('sub_steel', 0.047, 0.056, 0.030, seg=24)
        b.lathe('sub_orange', [(0, 0.004), (0.040, 0.006), (0.044, 0.02), (0.044, 0.165), (0.038, 0.182), (0, 0.182)], seg=24, wear=[0, 1, 0.5, 0.5, 1, 0])
        b.cyl('sub_steel', 0.039, 0.022, pos=(0, 0.180, 0), seg=24)
        b.lathe('sub_steel', [(0.033, 0.200), (0.034, 0.232), (0.028, 0.240), (0, 0.241)], seg=24, wear=[0, 1, 1, 0])
        b.sweep('sub_dark', [(-0.042, 0.155, 0), (-0.072, 0.140, 0), (-0.072, 0.060, 0), (-0.042, 0.045, 0)], 0.007, sides=6, fillet=0.02)
    # photograph, taped to a plate on the left side frame
    for name, az, el, roll, mount in (('photo', -101.5, 8.0, -4.0, True), ('sticker', 112.0, 11.0, 7.0, False)):
        p = sph(az, el, R - 0.050)
        with b.at(facing_frame(p), RZ(roll), np.diag((1.3, 1.3, 1.0, 1.0))), b.importance(2.2):
            w, h = atlas.size(name)
            if mount:
                b.box('sub_steel', (w + 0.02, h + 0.02, 0.004), pos=(0, 0, -0.003), bevel=0.0015)
                b.quad('sub_decal', w, h, uvr(name), pos=(0, 0, 0))
                for dx, dy, rz in ((-w / 2, h / 2, 45), (w / 2, h / 2, -45)):
                    with b.at(T(dx, dy, 0.001), RZ(rz)):
                        b.quad('sub_decal', 0.040, 0.014, SW('sw_paper')[0])
            else:
                b.box('sub_paint', (w + 0.03, h + 0.03, 0.012), pos=(0, 0, -0.008), bevel=0.006)
                b.screws4(w + 0.03, h + 0.03, -0.002, inset=0.011)
                b.disc('sub_decal', w / 2, uvr(name), z=0.0004, seg=36)
        wall = C + norm(p - C) * (R + 0.01)
        tube('sub_steel', [p + norm(wall - p) * 0.008, wall], 0.010, sides=6)
    # clipboard and pencil on the right console
    with b.at(T(0.470, 0.758, -0.060), RY(14)):
        b.box('sub_brass', (0.10, 0.008, 0.15), pos=(0, 0.006, 0), bevel=0.002)
        with b.at(T(0, 0.0112, 0.006), RX(-90)):
            b.quad('sub_decal', 0.085, 0.120, SW('sw_paper')[0])
        for k in range(6):
            b.box('sub_dark', (0.062 - 0.008 * (k % 3), 0.0006, 0.0025), pos=(-0.004 * (k % 3), 0.0118, -0.030 + 0.014 * k), bevel=0.0001, ring=False)
        b.box('sub_steel', (0.055, 0.016, 0.022), pos=(0, 0.016, -0.065), bevel=0.004)
        b.sweep('sub_decal', [(0.035, 0.017, -0.04), (0.012, 0.017, 0.075)], 0.0045, sides=6, swatch=SW('sw_cable_y'))
        b.sweep('sub_rubber', [(0.012, 0.017, 0.075), (0.010, 0.017, 0.086)], 0.0046, sides=6)

# ====================================================================== outside
def ring_h(mat, r, y, tube_r, a0=0, a1=360, sides=8, z=C[2], n=40):
    pts = [(r * math.sin(a), y, z - r * math.cos(a)) for a in np.radians(np.linspace(a0, a1, n))]
    b.sweep(mat, pts, tube_r, sides=sides, closed=(a1 - a0) >= 360, smooth=70)

def outside():
    b.node = 'ext'
    rs = math.sqrt(R * R - (SILL_Y - C[1]) ** 2)
    with b.at(T(0, 0, C[2])):
        b.lathe('sub_white', [(rs + 0.010, 0.625), (rs + 0.075, 0.610), (rs + 0.090, 0.575), (rs + 0.070, 0.535), (rs + 0.015, 0.515)], seg=56, smooth=50, wear=[0, 1, 1, 1, 0])
        b.lathe('sub_white', [(rs + 0.015, 0.515), (rs + 0.030, 0.30), (rs - 0.04, 0.02), (rs - 0.20, -0.07), (0, -0.09)], seg=56, smooth=50, wear=[0.5, 0, 1, 1, 0])
        b.lathe('sub_orange', [(rs + 0.031, 0.385), (rs + 0.042, 0.375), (rs + 0.038, 0.285), (rs + 0.027, 0.275)], seg=56, smooth=50, wear=[0, 1, 1, 0])
    for a in np.arange(0, 360, 12):
        ar = math.radians(a)
        p = ((rs + 0.088) * math.sin(ar), 0.575, C[2] - (rs + 0.088) * math.cos(ar))
        b.bolt(p, (math.sin(ar), 0.15, -math.cos(ar)), r=0.011)
    # skids
    for s in (-1, 1):
        x = s * 0.74
        tube('sub_orange', [(x, -0.01, -1.46), (x, -0.20, -1.22), (x, -0.20, 0.80), (x, -0.08, 0.98)], 0.048, sides=10, fillet=0.16)
        for z in (-0.75, 0.35):
            tube('sub_steel', [(x, -0.17, z), (x * 0.82, 0.10, z), (x * 0.62, 0.20, z)], 0.028, sides=8)
        tube('sub_steel', [(x, -0.17, -1.15), (s * 0.40, 0.21, -1.50), (s * 0.36, 0.28, -1.53)], 0.022, sides=8)
        tube('sub_steel', [(s * 0.55, 0.12, -0.55), (s * 0.36, 0.27, -1.52)], 0.022, sides=8)
    tube('sub_steel', [(-0.72, -0.19, -1.17), (0.72, -0.19, -1.17)], 0.025)
    # sample basket
    x0, x1, z0, z1, yb, yt = -0.35, 0.35, -1.975, -1.525, 0.27, 0.385
    for y, r, m in ((yt, 0.017, 'sub_orange'), (yb, 0.012, 'sub_steel')):
        b.sweep(m, [(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)], r, sides=8, closed=True, smooth=70)
    for x in (x0, x1):
        for z in (z0, z1):
            rod('sub_steel', (x, yb, z), (x, yt, z), 0.012)
    for x in np.linspace(x0, x1, 9)[1:-1]:
        b.sweep('sub_steel', [(x, yt, z0), (x, yb, z0 + 0.012), (x, yb, z1 - 0.012), (x, yt, z1)], 0.0055, sides=5, fillet=0.02)
    for z in np.linspace(z0, z1, 6)[1:-1]:
        b.sweep('sub_steel', [(x0, yt, z), (x0 + 0.012, yb, z), (x1 - 0.012, yb, z), (x1, yt, z)], 0.0055, sides=5, fillet=0.02)
    # arm mount
    S = np.array((0.62, 0.55, -1.15))
    tube('sub_steel', [(0.74, -0.18, -1.02), (0.68, 0.30, -1.08), S + (0, -0.11, 0)], 0.045, sides=10)
    tube('sub_steel', [(0.55, 0.45, -0.80), S + (0, -0.11, 0)], 0.035, sides=8)
    with b.at(T(S[0], S[1] - 0.125, S[2])):
        b.cyl('sub_orange', 0.095, 0.055, seg=24)
        b.cyl('sub_steel', 0.075, 0.020, pos=(0, 0.055, 0), seg=24)
        for k in range(8):
            a = math.radians(45 * k)
            b.bolt((0.082 * math.cos(a), 0.055, 0.082 * math.sin(a)), (0, 1, 0), r=0.01)
    # roll hoop behind the side frames, arms forward to the lamps
    hoop = [(-0.74, -0.18, 0.30), (-1.18, 0.55, 0.30), (-1.20, 1.55, 0.30), (-0.80, 2.42, 0.30), (0, 2.66, 0.30),
            (0.80, 2.42, 0.30), (1.20, 1.55, 0.30), (1.18, 0.55, 0.30), (0.74, -0.18, 0.30)]
    tube('sub_orange', hoop, 0.042, sides=10, fillet=0.34)
    for s in (-1, 1):
        lp = np.array((s * 0.62, 2.15, -0.75))
        tube('sub_orange', [(s * 0.80, 2.42, 0.30), (s * 0.70, 2.48, -0.20), lp + (s * 0.02, 0.135, -0.01)], 0.028, sides=8, fillet=0.14)
        with b.at(T(lp), RX(-10)):
            tube('sub_steel', [(0, 0.075, 0.0), (s * 0.02, 0.135, -0.01)], 0.022, sides=8)
            with b.at(RX(-90)):                      # local +Y points forward
                b.lathe('sub_white', [(0, -0.085), (0.050, -0.078), (0.078, -0.045), (0.082, 0.045), (0.092, 0.050)], seg=24, wear=[0, 1, 1, 0.5, 1])
                b.lathe('sub_orange', [(0.092, 0.050), (0.097, 0.062), (0.096, 0.092), (0.086, 0.094), (0.076, 0.075)], seg=24, wear=[0.5, 1, 1, 1, 0])
                with b.glow(1.0):
                    b.lathe('sub_decal', [(0.077, 0.072), (0.045, 0.084), (0, 0.088)], seg=24, swatch=SW('sw_lampglass'))
            tube('sub_rubber', [(0, 0.0, 0.085), (s * 0.02, 0.10, 0.14), (s * 0.06, 0.24, 0.36)], 0.014, sides=6, fillet=0.06)
    # ducted thrusters
    for s in (-1, 1):
        with b.at(T(s * 1.28, 0.95, -0.02)):
            with b.at(ZAXIS):
                b.lathe('sub_orange', [(0.150, -0.085), (0.172, -0.095), (0.192, -0.075), (0.186, 0.05), (0.166, 0.095), (0.152, 0.085), (0.146, 0.0)],
                        seg=32, closed_profile=True, wear=[0.6, 1, 1, 0.6, 1, 1, 0])
                b.lathe('sub_dark', [(0, -0.075), (0.025, -0.060), (0.040, -0.01), (0.040, 0.04), (0, 0.05)], seg=16)
            for k in range(4):
                with b.at(RZ(90 * k + 20)):
                    with b.at(T(0, 0.090, -0.010), RY(32)):
                        b.box('sub_brass', (0.062, 0.108, 0.007), bevel=0.0025, ring=False)
            for k in range(3):
                with b.at(RZ(120 * k)):
                    b.box('sub_steel', (0.014, 0.150, 0.012), pos=(0, 0.078, 0.055), bevel=0.003, ring=False)
        tube('sub_steel', [(s * 1.20, 1.00, 0.28), (s * 1.26, 0.96, 0.10), (s * 1.28, 0.95, 0.05)], 0.030)
        tube('sub_rubber', [(s * 1.22, 1.14, 0.05), (s * 1.22, 1.30, 0.20), (s * 0.98, 1.25, 0.50), (s * 0.60, 1.20, 0.75)], 0.018, sides=6, fillet=0.1)
    # pressure body aft of the bulkhead
    with b.at(T(0, 1.22, ZB + 0.04), RX(90)):
        b.lathe('sub_white', [(0, 0), (0.70, 0.0), (0.78, 0.06), (0.76, 0.28), (0.60, 0.55), (0.30, 0.72), (0, 0.76)], seg=40, smooth=55, wear=[0, 0, 1, 0.3, 0.3, 1, 0])
        with b.at(T(0, 0.14, 0)):
            b.ring('sub_orange', 0.765, 0.795, 0.10, seg=40, bevel=0.008)
    for s in (-1, 1):
        tube('sub_white', [(s * 0.42, 0.60, 0.55), (s * 0.42, 0.60, 1.20)], 0.11, sides=14)
    b.node = 'static'

# ====================================================================== arm
def arm():
    S = np.array((0.62, 0.55, -1.15))
    d1 = norm((-0.04, 0.34, -0.94))
    E = S + d1 * 0.95
    d2 = norm((-0.50, -0.66, -0.56))
    Wp = E + d2 * 0.85
    m1 = look_z(S, -d1)
    m2 = look_z(E, -d2)
    d3 = norm((-0.25, -0.45, -0.86))
    m3 = look_z(Wp, -d3)
    world = dict(arm_upper=m1, arm_fore=m2, arm_wrist=m3)

    def boss(r, w):
        with b.at(T(-w / 2, 0, 0), RZ(-90)):
            b.cyl('sub_steel', r, w, seg=18)
        for sx in (-1, 1):
            b.bolt((sx * w / 2, 0, 0), (sx, 0, 0), r=r * 0.42)

    def mover(name, parent=None):
        b.nodes[name] = dict(world=world[name], parent=parent)
        b.node = name

    mover('arm_upper')
    boss(0.072, 0.15)
    b.box('sub_orange', (0.085, 0.095, 0.82), pos=(0, 0, -0.465), bevel=0.022)
    for z in (-0.12, -0.80):
        b.box('sub_steel', (0.096, 0.106, 0.05), pos=(0, 0, z), bevel=0.008)
    rod('sub_steel', (0, 0.092, -0.10), (0, 0.092, -0.52), 0.028)
    rod('sub_brass', (0, 0.092, -0.52), (0, 0.075, -0.82), 0.015)
    for z, y in ((-0.10, 0.092), (-0.82, 0.075)):
        b.box('sub_steel', (0.05, y, 0.04), pos=(0, y / 2 + 0.01, z), bevel=0.006)
    tube('sub_rubber', [(0.052, 0.03, -0.05), (0.056, 0.05, -0.45), (0.052, 0.03, -0.86), (0.05, 0.06, -0.97)], 0.012, sides=6, fillet=0.06)
    for sx in (-1, 1):
        b.box('sub_steel', (0.022, 0.085, 0.13), pos=(sx * 0.052, 0, -0.915), bevel=0.008)
    mover('arm_fore', 'arm_upper')
    boss(0.050, 0.14)
    b.box('sub_white', (0.066, 0.075, 0.74), pos=(0, 0, -0.42), bevel=0.018)
    for z in (-0.09, -0.72):
        b.box('sub_steel', (0.076, 0.086, 0.04), pos=(0, 0, z), bevel=0.007)
    b.box('sub_orange', (0.072, 0.080, 0.06), pos=(0, 0, -0.34), bevel=0.01)
    rod('sub_steel', (0, -0.066, -0.10), (0, -0.066, -0.42), 0.020)
    rod('sub_brass', (0, -0.066, -0.42), (0, -0.055, -0.70), 0.011)
    for z in (-0.10, -0.70):
        b.box('sub_steel', (0.038, 0.066, 0.032), pos=(0, -0.038, z), bevel=0.005)
    tube('sub_rubber', [(-0.042, 0.02, 0.02), (-0.044, 0.04, -0.4), (-0.040, 0.02, -0.80)], 0.009, sides=6, fillet=0.06)
    with b.at(T(0, 0, -0.79), RX(-90)):
        b.cyl('sub_steel', 0.040, 0.06, seg=18)
    mover('arm_wrist', 'arm_fore')
    with b.at(RX(-90)):
        b.lathe('sub_rubber', [(0.036, 0.0), (0.050, 0.012), (0.038, 0.026), (0.050, 0.040), (0.038, 0.054)], seg=18, smooth=30)
        b.cyl('sub_orange', 0.046, 0.045, pos=(0, 0.052, 0), seg=20)
        b.cyl('sub_steel', 0.060, 0.022, pos=(0, 0.095, 0), seg=24)
    for i in range(3):
        a = math.radians(90 + 120 * i)
        radial = np.array((math.cos(a), math.sin(a), 0))
        hinge = radial * 0.048 + np.array((0, 0, -0.130))
        fm = basis(np.cross(radial, (0, 0, 1)), radial, (0, 0, 1), hinge)
        with b.at(fm):
            b.box('sub_steel', (0.034, 0.018, 0.030), pos=(0, 0, 0.008), bevel=0.005)
        name = 'claw_%d' % (i + 1)
        w = m3 @ fm
        b.nodes[name] = dict(world=w, parent='arm_wrist')
        b.node = name
        with b.at(RZ(-90)):
            pass
        with b.at(T(-0.016, 0, 0), RZ(-90)):
            b.cyl('sub_brass', 0.010, 0.032, seg=10)
        pts = [(0, 0, 0), (0, 0.028, -0.058), (0, 0.022, -0.130), (0, -0.026, -0.188)]
        b.sweep('sub_steel', pts, 0.0135, sides=8, fillet=0.05, fseg=5, rad_fn=None)
        b.sweep('sub_rubber', [(0, 0.000, -0.160), (0, -0.030, -0.193)], 0.0150, sides=8)
        b.node = 'arm_wrist'
    b.node = 'static'
    return dict(upper=0.95, fore=0.85, wrist_to_grip=0.27)

# ====================================================================== glass
def glass():
    naz, nel = 48, 22
    azs = np.linspace(-AZ_SIDE, AZ_SIDE, naz + 1); els = np.linspace(EL_SILL, EL_TOP, nel + 1)
    V = np.array([sph(a, e) for e in els for a in azs], np.float32)
    N = (C - V) / R
    UV = np.array([(0.5 + a / 360.0, 0.5 - e / 180.0) for e in els for a in azs], np.float32)
    I = []
    for j in range(nel):
        for i in range(naz):
            q = [j * (naz + 1) + i, j * (naz + 1) + i + 1, (j + 1) * (naz + 1) + i + 1, (j + 1) * (naz + 1) + i]
            for t in ((q[0], q[1], q[2]), (q[0], q[2], q[3])):
                n = np.cross(V[t[1]] - V[t[0]], V[t[2]] - V[t[0]])
                I += list(t) if np.dot(n, C - V[t[0]]) > 0 else [t[0], t[2], t[1]]
    SCREENS['glass'] = dict(verts=V, uvs=UV, normals=N.astype(np.float32), tris=np.array(I, np.uint32), material='glass', matrix=None)

# ======================================================================
def main():
    frames(); cap(); rear(); tub(); dash(); consoles()
    with b.importance(1.0):
        E = grips()
    overhead(); lamp_and_speaker(); personal()
    with b.importance(0.3):
        outside()
    arm_info = arm()
    glass()
    for name, p, rx in (('pt_lamp_l', (-0.62, 2.15, -0.75), -10), ('pt_lamp_r', (0.62, 2.15, -0.75), -10), ('pt_basket', (0, 0.30, -1.75), 0),
                        ('pt_speaker', SPEAKER, 0), ('pt_cabin_lamp', CABIN_LAMP, 0)):
        POINTS[name] = T(np.asarray(p, float)) @ RX(rx)

    data = glbout.collect(b)
    glbout.colours(b, data, statics=('static', 'ext'))
    def pick(node, mat):
        if node == 'static':
            return 'sw_m_orange' if mat == 'sub_orange' else ('sw_m_brass' if mat == 'sub_brass' else None)
        if node == 'ext':
            return glbout.SMALL[mat] if mat in ('sub_brass', 'sub_dark', 'sub_rubber') else None
        if mat == 'sub_orange' and not node.startswith('arm_'):
            return 'sw_m_orange'
        return glbout.SMALL.get(mat)
    glbout.fold_into_decal(data, pick)
    import uvpack
    info = uvpack.unwrap(data, [k for k in data if k[0] in ('static', 'ext')], 2048, 3)
    geo = dict(nodes=b.nodes, data=data, screens=SCREENS, points=POINTS, lm=info, elbow=E, arm=arm_info)
    pickle.dump(geo, open('build/geo.pkl', 'wb'), protocol=4)
    export(geo)

def export(geo):
    counts = glbout.export(OUT + '/sub.glb', geo['nodes'], geo['data'],
                           statics=[('static', 'static_', True), ('ext', 'static_ext_', True)], screens=geo['screens'], points=geo['points'])
    st = sum(v for k, v in counts.items() if k.startswith('static_') and not k.startswith('static_ext'))
    ext = sum(v for k, v in counts.items() if k.startswith('static_ext'))
    arm_ = sum(v for k, v in counts.items() if k.startswith(('arm_', 'claw_')))
    mv = sum(v for k, v in counts.items() if k.startswith('mv_'))
    tot = dict(interior_static=st, interior_movable=mv, glass=counts['glass'], screen=counts['scr_sonar'], exterior_static=ext, arm=arm_)
    print('tris', tot, flush=True)
    json.dump(dict(counts=counts, totals=tot), open('build/counts.json', 'w'), indent=1)

if __name__ == '__main__':
    main()
