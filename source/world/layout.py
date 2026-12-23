"""World composition: the height grid (0.5 m) and material fields. All places are authored here."""
import os, math
import numpy as np
from numba import njit
from scipy.ndimage import gaussian_filter, map_coordinates
from common import *

X0, X1, Z0, Z1 = -200.0, 200.0, 60.0, -520.0     # z decreases with row index
RES = 0.5
PAD = 4.0
GX = np.arange(X0 - PAD, X1 + PAD + 0.01, RES)
GZ = np.arange(Z0 + PAD, Z1 - PAD - 0.01, -RES)

# ---- places ----------------------------------------------------------------
BUOYS = [(0, -14, -25), (9, -20, -60), (-6, -23, -97), (-12, -28.5, -132), (3, -32, -164),
         (8, -43, -184), (13, -62, -201), (17, -81, -217), (21, -97, -235), (27, -104, -258)]
CHANNEL = [(0, 30), (0, -4), (-3, -25), (7, -52), (6, -68), (1, -80), (-8, -100), (-14, -125),
           (-4, -146), (2, -158), (6, -172), (10, -190)]
PIN_URCHIN = (-11.0, -99.5, -21.6)        # x, z, top y
PINNACLES = [(32, -40, -13, 4.5), (-37, -57, -11, 5), (-41, -140, -18, 5), (44, -150, -15, 6), (-62, -98, -14, 6),
             (58, -72, -16, 5), PIN_URCHIN[:2] + (PIN_URCHIN[2], 2.6), (-30, 4, -13, 3.5), (27, -105, -22, 3)]
# ridge segments on the shelf: x1,z1,x2,z2,height,width
RIDGES = [(-27, 18, -19, -22, 8, 7), (24, 20, 21, -16, 7, 7), (-24, 36, 22, 38, 11, 9),
          (-17, -42, -24, -68, 9, 7), (25, -36, 19, -66, 8, 6), (-13, -79, -30, -76, 8, 6), (17, -78, 34, -84, 7, 6),
          (20, -94, 32, -122, 11, 8), (-30, -84, -38, -112, 8, 8), (-13, -157, -34, -163, 9, 7), (17, -153, 36, -160, 10, 7),
          (46, -30, 70, -55, 9, 10), (-52, -20, -80, -50, 10, 11), (-24, -118, -36, -132, 5, 6),
          (60, -115, 90, -135, 10, 12), (-70, -130, -100, -150, 11, 12)]
# rock outcrops on the plain and teeth round the sinkhole (x,z,height,radius)
OUTCROPS = [(-32, -243, 7, 8), (56, -300, 10, 10), (-56, -338, 11, 9), (12, -368, 6, 7), (62, -252, 7, 9),
            (-95, -290, 14, 14), (80, -345, 12, 14), (-10, -228, 5, 7), (44, -232, 8, 9)]
for _a, _h, _r, _d in ((35, 9, 4, 60), (62, 15, 5, 62), (98, 8, 4, 58), (140, 17, 6, 64), (176, 11, 5, 58), (214, 19, 6, 62),
                       (250, 10, 4, 57), (292, 14, 5, 61), (322, 7, 4, 59)):
    OUTCROPS.append((-35 + _d * math.sin(math.radians(_a)), -450 + _d * math.cos(math.radians(_a)), _h, _r))
SINK = (-35.0, -450.0, 48.0)
WHALE = (-70.0, -265.0)
STERN = (25.0, -290.0, 200.0)       # x, z, heading
BOWP = (-12.0, -318.0, 252.0)
ARCH1 = (2.5, -79.0)
ARCH2 = (1.0, -155.0)

def seg_dist(X, Z, x1, z1, x2, z2):
    dx, dz = x2 - x1, z2 - z1
    t = np.clip(((X - x1) * dx + (Z - z1) * dz) / (dx * dx + dz * dz), 0, 1)
    return np.hypot(X - x1 - t * dx, Z - z1 - t * dz), t

def channel_dist(X, Z):
    d = np.full(X.shape, 1e9)
    for (a, b), (c, e) in zip(CHANNEL[:-1], CHANNEL[1:]):
        d = np.minimum(d, seg_dist(X, Z, a, b, c, e)[0])
    return d

@njit(cache=True)
def _erode(H, mask, n, seed):
    """Droplet erosion on a 1 m grid; returns eroded copy."""
    np.random.seed(seed)
    h = H.copy(); R, C = h.shape
    for it in range(n):
        x = np.random.random() * (C - 3) + 1; z = np.random.random() * (R - 3) + 1
        if mask[int(z), int(x)] < np.random.random():
            continue
        dx = 0.0; dz = 0.0; v = 1.0; w = 1.0; sed = 0.0
        for s in range(48):
            i = int(x); j = int(z); fx = x - i; fz = z - j
            a = h[j, i]; b = h[j, i + 1]; c = h[j + 1, i]; d = h[j + 1, i + 1]
            gx = (b - a) * (1 - fz) + (d - c) * fz
            gz = (c - a) * (1 - fx) + (d - b) * fx
            old = a * (1 - fx) * (1 - fz) + b * fx * (1 - fz) + c * (1 - fx) * fz + d * fx * fz
            dx = dx * 0.25 - gx * 0.75; dz = dz * 0.25 - gz * 0.75
            l = math_sqrt(dx * dx + dz * dz)
            if l < 1e-6:
                break
            dx /= l; dz /= l; x += dx; z += dz
            if x < 1 or x >= C - 2 or z < 1 or z >= R - 2:
                break
            ni = int(x); nj = int(z); gx2 = x - ni; gz2 = z - nj
            new = h[nj, ni] * (1 - gx2) * (1 - gz2) + h[nj, ni + 1] * gx2 * (1 - gz2) + h[nj + 1, ni] * (1 - gx2) * gz2 + h[nj + 1, ni + 1] * gx2 * gz2
            dh = new - old
            cap = max(-dh, 0.02) * v * w * 3.0
            if sed > cap or dh > 0:
                amt = min(dh, sed) if dh > 0 else (sed - cap) * 0.3
                sed -= amt
            else:
                amt = -min((cap - sed) * 0.3, -dh)
                sed -= amt
            h[j, i] += amt * (1 - fx) * (1 - fz); h[j, i + 1] += amt * fx * (1 - fz)
            h[j + 1, i] += amt * (1 - fx) * fz; h[j + 1, i + 1] += amt * fx * fz
            v = math_sqrt(max(v * v - dh * 1.5, 0.05)); v = min(v, 4.0)
            w *= 0.97
    return h

from numpy import sqrt as math_sqrt

def build():
    X, Z = np.meshgrid(GX, GZ)
    n_big = fbm2(X, Z, 1 / 45, 4, 0.5, 1)
    n_mid = fbm2(X, Z, 1 / 14, 4, 0.5, 2)
    n_fine = fbm2(X, Z, 1 / 5, 3, 0.5, 3)
    # domain warp for organic outlines
    WX = X + 5 * fbm2(X, Z, 1 / 18, 3, 0.5, 4)
    WZ = Z + 5 * fbm2(X, Z, 1 / 18, 3, 0.5, 5)

    # ---- shelf ----
    shelf = np.interp(-Z, [-60, -40, -10, 30, 80, 150, 175, 600], [-20, -21, -23.0, -27, -31, -36.5, -37.5, -37.5])
    shelf = shelf + 2.6 * n_big + 0.8 * n_mid + 0.15 * n_fine
    rock = np.zeros_like(X); living = np.zeros_like(X)
    lobe_x = fbm2(X, Z, 1 / 8, 3, 0.55, 13) * 1.6; lobe_z = fbm2(X, Z, 1 / 8, 3, 0.55, 14) * 1.6
    groove = (fbm2(X * 1.3, Z, 1 / 6.5, 2, 0.5, 15, ridged=True) - 0.62) * 3.0
    for x1, z1, x2, z2, hh, w in RIDGES:
        d, t = seg_dist(WX + 3.5 * lobe_x, WZ + 3.5 * lobe_z, x1, z1, x2, z2)
        d = d * (1 + 0.55 * n_mid) + 3.2 * np.clip(groove, 0, 1) * (d > w * 0.25)
        hh = hh * (0.72 + 0.6 * np.clip(fbm2(X, Z, 1 / 11, 3, 0.55, 12) + 0.45, 0, 1))
        prof = np.clip(1 - (d / w) ** 2, 0, 1)
        crest = 1 + 0.35 * fbm2(X, Z, 1 / 7, 3, 0.55, 11)
        bump = hh * prof ** 0.8 * crest
        shelf = np.maximum(shelf, shelf * (prof <= 0) + (shelf + bump) * (prof > 0))
        rock = np.maximum(rock, smooth(0.02, 0.3, prof))
    d_ch = channel_dist(X + 2.2 * n_mid, Z)
    wch = 5.5 + 2.0 * fbm2(X, Z, 1 / 30, 2, 0.5, 6)
    ch = 1 - smooth(wch * 0.55, wch * 1.55, d_ch)
    shelf = shelf - 2.2 * ch * smooth(30, 5, Z) * (rock < 0.5)
    for px, pz, top, r in PINNACLES:
        d = np.hypot(X - px + 1.2 * n_fine * min(1, r / 4), Z - pz + 1.2 * fbm2(X, Z, 1 / 4, 3, 0.5, 8) * min(1, r / 4))
        s = 1 - smooth(r * 0.6, r * 1.7, d)
        flare = 1 - smooth(r, r * 3.4, d)
        base = shelf.copy()
        ph = base + (top - base) * (0.84 * s + 0.16 * flare) + 0.5 * n_fine * s * min(1, r / 5)
        shelf = np.where(d < r * 3.4, np.maximum(base, ph), base)
        rock = np.maximum(rock, smooth(0.0, 0.25, flare))
    # flat start basin and flat pads under the arches
    for (cx, cz, r0, r1, level) in ((0, -6, 9, 17, -24.0), (ARCH1[0], ARCH1[1], 4, 9, -30.0), (ARCH2[0], ARCH2[1], 5, 10, -38.0)):
        k = 1 - smooth(r0, r1, np.hypot(X - cx, Z - cz))
        shelf = shelf * (1 - k) + (level + 0.25 * n_mid) * k
        rock *= 1 - 0.9 * k

    # ---- drop-off and plain ----
    path_x = np.interp(-Z, [150, 175, 200, 220, 240, 275], [1, 7, 13, 18, 22, 27])
    lip = -173 + 6 * fbm2(X, Z * 0, 1 / 38, 4, 0.55, 20) + 2.5 * fbm2(X, Z * 0, 1 / 9, 3, 0.55, 21)
    bx = X - np.interp(-Z, [150, 230], [3, 16])
    lip = lip + 11 * np.exp(-(bx / 11.0) ** 2)                       # canyon: lip recessed toward player
    lip = lip - 16 * np.exp(-((X + 27) / 10.0) ** 2) - 14 * np.exp(-((X - 40) / 12.0) ** 2)   # buttresses
    for gx_, dep, wid in ((-78, 14, 6), (84, 12, 8), (-135, 16, 10), (138, 10, 9)):
        lip = lip + dep * np.exp(-((X - gx_ - 3 * n_mid) / wid) ** 2)
    d = lip - (Z + 3.0 * fbm2(X, Z, 1 / 16, 3, 0.5, 22))
    drop = np.interp(d, [-4, 0, 3, 9, 15, 19, 27, 31, 39, 43, 52, 66, 90], [0, -0.6, -5, -20, -23, -38, -43, -58, -63, -73, -76.5, -79.5, -81])
    base_deep = -81.0
    k_drop = smooth(-2, 4, d)
    plain = -117 + 1.6 * n_big + 0.5 * n_mid + 0.1 * n_fine + 1.2 * np.sin((X * 0.35 + Z * 0.9) / 9 + 3 * n_big) * 0.35
    H = np.where(d < -2, shelf, np.where(d > 66, plain, 0.0))
    mid = (d >= -2) & (d <= 66)
    t_pl = smooth(48, 66, d)
    face = (shelf * (1 - k_drop) + (-37.0 + drop) * k_drop)
    face = face + (fbm2(X, Z, 1 / 11, 4, 0.55, 23) * 4.0) * smooth(2, 12, d) * smooth(60, 40, d)
    H = np.where(mid, face * (1 - t_pl) + plain * t_pl, H)
    # erosion gullies down the face
    gul = np.clip(fbm2(WX * 2.6, WZ * 0.35, 1 / 22, 3, 0.5, 24, ridged=True) - 0.55, 0, 1) * 2.2
    H -= 7 * gul * smooth(3, 14, d) * smooth(58, 36, d) * (1 - np.exp(-(bx / 9.0) ** 2))
    wallzone = smooth(-1, 4, d) * smooth(60, 46, d)
    rock = np.maximum(rock, wallzone)
    # talus fans at the foot
    fan = smooth(34, 48, d) * smooth(78, 54, d) * np.clip(fbm2(X, Z * 0.3, 1 / 13, 3, 0.5, 25) * 1.6 + 0.35, 0, 1)
    H += fan * (3.5 + 1.1 * np.abs(fbm2(X, Z, 1 / 2.6, 3, 0.6, 26)))
    rock = np.maximum(rock * (1 - 0.5 * smooth(46, 56, d)), 0.75 * fan)
    deep = d > 40

    # ---- plain features ----
    for px, pz, hh, r in OUTCROPS:
        dd = np.hypot(WX - px, WZ - pz) * (1 + 0.45 * n_mid)
        s = 1 - smooth(r * 0.25, r * 1.15, dd)
        crest = 1 + 0.55 * fbm2(X, Z, 1 / 5.5, 3, 0.6, 30)
        H += np.where(deep, hh * s ** 1.3 * crest, 0)
        rock = np.maximum(rock, smooth(0.02, 0.25, s) * deep)
    # drag scar behind the stern half, with berms
    ds, ts = seg_dist(X + 1.5 * n_mid, Z, 62, -352, 30, -296)
    H += -3.2 * (1 - smooth(3, 9, ds)) * smooth(0, 0.35, ts) + 1.6 * np.exp(-((ds - 11) / 3.0) ** 2) * smooth(0, 0.35, ts)
    # seats for the wreck halves
    for (cx, cz, hd, level, hl, hw) in ((STERN[0], STERN[1], STERN[2], -117.6, 27, 9), (BOWP[0], BOWP[1], BOWP[2], -117.2, 24, 9)):
        a = math.radians(hd); fx, fz = math.sin(a), -math.cos(a)
        dd = seg_dist(X, Z, cx - fx * (hl - hw), cz - fz * (hl - hw), cx + fx * (hl - hw), cz + fz * (hl - hw))[0]
        k = 1 - smooth(hw, hw + 8, dd)
        H = H * (1 - k) + (level + 0.8 * np.exp(-((dd - hw * 0.85 - 1.5 * n_fine) / 2.2) ** 2) * np.clip(0.6 + 2 * n_mid, 0, 1.4) + 0.2 * n_mid) * k
        rock *= 1 - k
    # whale fall hollow
    dw = np.hypot(X - WHALE[0], (Z - WHALE[1]) * 0.8)
    k = 1 - smooth(10, 24, dw)
    H = H * (1 - k) + (-119.0 + 0.15 * n_mid) * k + 1.6 * np.exp(-((dw - 21) / 4.0) ** 2) * (1 + n_mid)
    rock *= 1 - k

    # ---- sinkhole ----
    sx, sz, sr = SINK
    rx, rz = X - sx, Z - sz
    r = np.hypot(rx, rz)
    ang = np.arctan2(rx, rz)
    wob = 4.5 * fbm3(np.cos(ang) * 3, np.sin(ang) * 3, 0.0, 1.0, 4, 0.55, 40) + 1.2 * n_fine
    rr = r + wob * smooth(12, 40, r)
    # plain tilts down to the rim
    k = smooth(100, 58, r)
    H = H * (1 - k) + (-123.5 + 0.7 * n_mid + (H + 117) * 0.6) * k
    H = np.where(r < 60, np.minimum(H, H), H)
    lipk = np.exp(-((rr - 52) / 4.0) ** 2)
    H += 1.6 * lipk * (1 + 0.8 * n_mid)
    rock = np.maximum(rock, smooth(64, 52, rr))
    inner = np.interp(rr, [0, 20, 27, 31, 34, 36.5, 39, 41, 43.5, 45, 47, 49, 52], [-327, -325, -312, -272, -256, -215, -200, -168, -156, -136, -128.5, -125, -123])
    H = np.where(rr < 49, np.minimum(H, inner + 1.5 * n_mid), H)
    # radial cracks
    crack = np.zeros_like(X)
    for i, (a, ln) in enumerate(((0.05, 62), (0.75, 38), (1.5, 30), (2.35, 40), (3.4, 26), (4.2, 44), (4.9, 34), (5.6, 50))):
        da = np.angle(np.exp(1j * (ang + 0.09 * fbm2(X, Z, 1 / 11, 3, 0.55, 41 + i) * 2 - a))) * r
        t = np.clip((r - 47) / ln, 0, 1)
        wdt = 2.6 * (1 - t) + 0.3
        c = np.exp(-(da / wdt) ** 2) * (r > 44) * (t < 1)
        H -= 6.0 * c * (1 - t)
        crack = np.maximum(crack, c)
    rock = np.maximum(rock, crack)

    # ---- world edges ----
    ex = smooth(105, 190, np.abs(X) + 22 * n_big + 9 * n_mid)
    top = np.where(d < 20, -9.0, -68.0)
    top = gaussian_filter(top, 20)
    H = H + np.maximum(top - H, 0) * ex * (0.85 + 0.3 * fbm2(X, Z, 1 / 24, 4, 0.55, 50))
    rock = np.maximum(rock, smooth(0.05, 0.3, ex))
    eb = smooth(34, 62, Z + 6 * n_mid)
    H = H + np.maximum(-8 - H, 0) * eb
    rock = np.maximum(rock, eb)
    ef = smooth(-500, -522, Z + 5 * n_mid)
    H = H + np.maximum(-92 - H, 0) * ef
    rock = np.maximum(rock, ef)

    # ---- erosion (1 m), applied to the rocky slopes ----
    H1 = H[::2, ::2].copy()
    gz, gx = np.gradient(H1, 1.0)
    slope1 = np.hypot(gx, gz)
    mask = smooth(0.2, 0.7, gaussian_filter(slope1, 2))
    E = _erode(H1, mask, 220000, 3)
    delta = np.clip(gaussian_filter(E - H1, 0.8), -3.5, 1.5)
    ii, jj = np.meshgrid(np.arange(H.shape[1]) / 2.0, np.arange(H.shape[0]) / 2.0)
    delta2 = map_coordinates(delta, [jj, ii], order=1, mode='nearest')
    protect = smooth(8, 14, np.hypot(X - PIN_URCHIN[0], Z - PIN_URCHIN[1]))
    H = H + delta2 * 0.9 * protect

    # ---- ledges: partial terracing of rock ----
    warp = 1.3 * fbm2(X, Z, 1 / 23, 3, 0.5, 60) + 0.035 * X
    step = 3.1
    q = (H + warp) / step
    fq = q - np.floor(q)
    terr = (np.floor(q) + smooth(0.45, 0.95, fq)) * step - warp
    sm = gaussian_filter(rock, 3)
    H = H + (terr - H) * 0.62 * smooth(0.2, 0.8, sm) * protect

    # ---- fields ----
    gz, gx = np.gradient(H, RES)
    slope = np.hypot(gx, gz)
    sslope = gaussian_filter(slope, 1.6)
    wall = smooth(0.7, 1.8, sslope)
    rock = np.clip(np.maximum(gaussian_filter(rock, 1.5), smooth(0.45, 0.9, sslope)), 0, 1)
    sand = 1 - rock
    patches = fbm2(X, Z, 1 / 9, 4, 0.55, 70)
    rock = np.where((rock > 0.3) & (slope < 0.35) & (patches < -0.12), rock * 0.45, rock)
    # outcrop patches poking through the sand
    poke = smooth(0.28, 0.45, fbm2(X, Z, 1 / 7, 4, 0.55, 71)) * (1 - ch) * smooth(3, 7, np.hypot(X, Z + 6))
    rock = np.maximum(rock, 0.8 * poke * smooth(-4, -12, d))
    H = H + 0.45 * poke * smooth(-4, -12, d)
    living = smooth(-0.15, 0.25, fbm2(X, Z, 1 / 8, 4, 0.55, 72)) * smooth(0.3, 0.7, rock) * smooth(4, -3, d)
    living = np.maximum(living, 0.55 * smooth(0.05, 0.4, fbm2(X, Z, 1 / 6, 4, 0.55, 73)) * (1 - ch) * smooth(0, -6, d))
    living *= 1 - 0.85 * ch
    living = np.maximum(living, 0.35 * wallzone * smooth(30, 8, d) * smooth(-0.1, 0.3, patches))
    H = H + 0.25 * np.abs(fbm2(X, Z, 1 / 1.9, 2, 0.5, 74)) * living
    gz, gx = np.gradient(H, RES)
    sslope = gaussian_filter(np.hypot(gx, gz), 1.6)
    np.savez_compressed(os.path.join(CACHE, 'grid.npz'), H=H.astype(np.float32), G=sslope.astype(np.float32),
                        W=smooth(0.7, 1.8, sslope).astype(np.float32), R=rock.astype(np.float32), L=living.astype(np.float32),
                        C=np.maximum(crack, 0).astype(np.float32))
    print('grid', H.shape, H.min(), H.max())

_G = None
def grid():
    global _G
    if _G is None:
        _G = dict(np.load(os.path.join(CACHE, 'grid.npz')))
    return _G

def sample(name, x, z):
    A = grid()[name]
    x = np.asarray(x, float); z = np.asarray(z, float)
    return map_coordinates(A, [(Z0 + PAD - z) / RES, (x - (X0 - PAD)) / RES], order=1, mode='nearest')

def height(x, z):
    return sample('H', x, z)

if __name__ == '__main__':
    build()
