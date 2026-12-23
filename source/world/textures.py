"""Texture sets <name>_albedo / _normal (GL) / _orm, plus caustics.png. CC0 ambientCG scans + authored noise."""
import os, io, zipfile, urllib.request
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter, distance_transform_edt
from scipy.spatial import cKDTree
from common import HERE, TEX

N = 1024
DL = os.path.join(HERE, 'dl')
rng = np.random.default_rng(11)

def scan(aid, kind='Color', gray=False, size=N):
    d = os.path.join(DL, aid); p = os.path.join(d, f'{aid}_1K-JPG_{kind}.jpg')
    if not os.path.exists(p):
        req = urllib.request.Request(f'https://ambientcg.com/get?file={aid}_1K-JPG.zip', headers={'User-Agent': 'asset-fetch/1.0'})
        data = urllib.request.urlopen(req, timeout=60).read()
        os.makedirs(d, exist_ok=True)
        z = zipfile.ZipFile(io.BytesIO(data))
        for m in z.namelist():
            if m.endswith('.jpg'):
                open(os.path.join(d, os.path.basename(m)), 'wb').write(z.read(m))
    if not os.path.exists(p) and kind == 'AmbientOcclusion':
        return np.ones((size, size), np.float32)
    im = Image.open(p).convert('L' if gray else 'RGB').resize((size, size), Image.LANCZOS)
    return np.asarray(im).astype(np.float32) / 255.0

def noise(s, n=N):
    a = gaussian_filter(rng.standard_normal((n, n)).astype(np.float32), s, mode='wrap')
    return a / (a.std() + 1e-9)

def fbm(base, octs=4, gain=0.55, n=N):
    s = 0; amp = 1
    for i in range(octs):
        s = s + noise(base / 2 ** i, n) * amp; amp *= gain
    return s / np.std(s)

def sm(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)

def rgb(r, g, b):
    return np.array((r, g, b), np.float32) / 255.0

def mix(a, b, m):
    return a * (1 - m[..., None]) + b * m[..., None]

def nfh(h, s):
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5 * s
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 0.5 * s
    n = np.stack([-dx, dy, np.ones_like(h)], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True)

def nblend(a, b):
    n = np.stack([a[..., 0] + b[..., 0], a[..., 1] + b[..., 1], a[..., 2] * b[..., 2]], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True)

def cells(count, warp=0.0, n=N):
    """periodic Worley: returns (f1, f2, id) in pixels."""
    pts = rng.random((count, 2)) * n
    P = np.concatenate([pts + np.array((dx, dy)) * n for dx in (-1, 0, 1) for dy in (-1, 0, 1)])
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    if warp:
        xx += noise(9, n) * warp; yy += noise(9, n) * warp
    d, i = cKDTree(P).query(np.stack([xx.ravel(), yy.ravel()], -1), k=2)
    return d[:, 0].reshape(n, n), d[:, 1].reshape(n, n), (i[:, 0] % count).reshape(n, n)

def save(name, alb, nrm, ao, rough, metal, size=N, alpha=None):
    def u8(a): return (np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)
    imgs = [('albedo', u8(alb) if alpha is None else np.dstack([u8(alb), u8(alpha)])),
            ('normal', u8(nrm * 0.5 + 0.5)),
            ('orm', u8(np.stack([ao, np.broadcast_to(rough, ao.shape), np.broadcast_to(metal, ao.shape)], -1)))]
    for kind, a in imgs:
        im = Image.fromarray(a)
        if size != im.width:
            im = im.resize((size, size), Image.LANCZOS)
        im.save(os.path.join(TEX, f'{name}_{kind}.png'))
    print('tex', name, flush=True)

def sand():
    g = scan('Ground054'); lum = g.mean(-1)
    hp = lum - gaussian_filter(lum, 30, mode='wrap')
    yy, xx = np.mgrid[0:N, 0:N] / N
    # wave ripples: 9 crests per tile, meandering and forking
    ph = yy * 9 + 0.45 * fbm(70, 3) + 0.15 * fbm(30, 2)
    t = ph - np.floor(ph)
    rip = np.where(t < 0.68, sm(t, 0, 0.68), 1 - sm(t, 0.68, 1.0))
    rip = gaussian_filter(rip, 3, mode='wrap') * (0.65 + 0.35 * sm(noise(90), -1, 1))
    alb = rgb(196, 174, 134) * (1 + 0.9 * hp)[..., None] * (1 + 0.05 * fbm(110, 3))[..., None]
    alb = alb * (0.90 + 0.14 * rip)[..., None]
    # shell grit and dark grains
    sp = sm(noise(1.6), 2.3, 3.0); alb = mix(alb, rgb(238, 228, 206) * np.ones_like(alb), sp * 0.7)
    dk = sm(noise(1.2), 2.4, 3.1); alb = mix(alb, rgb(96, 80, 62) * np.ones_like(alb), dk * 0.6)
    nrm = nblend(nfh(rip * 16 + 0.35 * noise(1.1), 1.0), scan('Ground054', 'NormalGL') * 2 - 1)
    save('sand', alb, nrm, 0.85 + 0.15 * rip, 0.92, 0.0)

def rock():
    a = scan('Rock030'); lum = a.mean(-1)
    lum = (lum - lum.mean()) / lum.std()
    strata = gaussian_filter(rng.standard_normal((N, 1)).astype(np.float32), (7, 0), mode='wrap')
    strata = strata / strata.std()
    yy, xx = np.mgrid[0:N, 0:N]
    band = strata[((yy + 14 * fbm(60, 3)).astype(int)) % N, 0]
    alb = rgb(108, 98, 84) * (1 + 0.20 * lum + 0.09 * band + 0.08 * fbm(90, 3))[..., None]
    alb = mix(alb, alb * rgb(255, 214, 170) * 1.1, sm(fbm(70, 4), 0.3, 1.6))
    ao = scan('Rock030', 'AmbientOcclusion', True)
    alb = alb * (0.6 + 0.4 * ao)[..., None]
    pit = sm(noise(2.2), 1.9, 2.8); alb = alb * (1 - 0.4 * pit)[..., None]
    nrm = nblend(scan('Rock030', 'NormalGL') * 2 - 1, nfh(band * 2.0 - pit * 2 + 0.5 * noise(1.5), 0.8))
    save('rock', alb, nrm, ao, 0.88, 0.0)

def reef():
    a = scan('Rock030'); lum = a.mean(-1); lum = (lum - lum.mean()) / lum.std()
    alb = rgb(100, 90, 82) * (1 + 0.2 * lum)[..., None]
    h = lum * 1.2
    ao = scan('Rock030', 'AmbientOcclusion', True).copy()
    cols = [(188, 104, 126), (168, 76, 92), (214, 140, 66), (120, 142, 74), (132, 92, 150), (206, 176, 92), (84, 130, 118)]
    for k, c in enumerate(cols):
        m = sm(fbm(42 - 2 * k, 5, 0.68) + 0.25 * noise(3), 1.15, 1.5)
        f1, f2, _ = cells(1500, 3)
        knob = np.clip(1 - f1 / 16, 0, 1)
        colm = rgb(*c) * (0.72 + 0.55 * knob)[..., None]
        alb = mix(alb, colm, m * 0.92)
        h = h * (1 - m) + m * (2.2 + knob * 2.6)
    # barnacle / polyp rings
    f1, f2, i = cells(2600)
    on = (noise(30) > 0.7)
    ring = np.exp(-((f1 - 6) / 1.8) ** 2) * on
    hole = (f1 < 4) * on
    alb = mix(alb, rgb(204, 194, 170) * np.ones_like(alb), ring * 0.8)
    alb = alb * (1 - 0.5 * hole)[..., None]
    h = h + ring * 2.0 - hole * 1.5
    ao = np.clip(ao * (0.75 + 0.25 * sm(h - gaussian_filter(h, 10, mode='wrap'), -1.5, 0.8)), 0, 1)
    save('reef', alb * (0.65 + 0.35 * ao)[..., None], nfh(gaussian_filter(h, 0.8, mode='wrap'), 1.3), ao, 0.8, 0.0)

def rust():
    a = scan('Rust007'); b = scan('Rust009')
    m = sm(fbm(90, 4), -0.4, 0.8)
    alb = mix(a * rgb(235, 225, 215), b * rgb(200, 190, 180), m)
    alb = alb * (1 + 0.1 * fbm(40, 4))[..., None]
    silt = sm(fbm(60, 5, 0.65), 1.0, 2.4)
    alb = mix(alb, rgb(112, 104, 84) * np.ones_like(alb), silt * 0.6)
    drip = gaussian_filter(rng.standard_normal((N, N)).astype(np.float32), (40, 2), mode='wrap'); drip /= drip.std()
    alb = alb * (1 + 0.14 * drip)[..., None]
    nrm = nblend(scan('Rust007', 'NormalGL') * 2 - 1, nfh(silt * 1.5 + 0.4 * noise(2), 1.0))
    save('rust', alb, nrm, np.ones((N, N)), 0.78, 0.25 * (1 - m) * (1 - silt))

def paint(name, col, rust_amt=1.0, size=1024, streaks=True, plates=False, corr=0):
    lum = scan('Metal032', 'Roughness', True); hp = lum - gaussian_filter(lum, 6, mode='wrap')
    alb = rgb(*col) * (1 + 0.07 * fbm(90, 4) + 0.3 * hp)[..., None]
    rst = scan('Rust007')
    n = fbm(28, 5, 0.66) + 0.55 * noise(100)
    chip = sm(n, 2.3 - 0.9 * rust_amt, 2.45 - 0.9 * rust_amt)
    halo = sm(n, 1.7 - 0.9 * rust_amt, 2.35 - 0.9 * rust_amt) * (1 - chip)
    alb = mix(alb, alb * rgb(215, 160, 110) * 1.05, halo * 0.7)
    yy, xx = np.mgrid[0:N, 0:N]
    seam = np.zeros((N, N))
    if plates:        # 4 strakes x staggered plates per tile, riveted / welded seams
        row = (yy // 256); off = (row % 2) * 256
        dx = np.minimum((xx + off) % 512, 512 - (xx + off) % 512); dy = np.minimum(yy % 256, 256 - yy % 256)
        seam = np.maximum(np.exp(-(dx / 3.0) ** 2), np.exp(-(dy / 3.0) ** 2))
        riv = np.zeros((N, N))
        for dd, per in ((dy, xx), (dx, yy)):
            riv = np.maximum(riv, np.clip(1 - np.hypot(dd - 12, (per % 32) - 16) / 5, 0, 1))
        chip = np.maximum(chip, sm(riv * (noise(30) + 0.5), 0.3, 0.9))
    else:
        riv = 0
    alb = mix(alb, rst * rgb(225, 205, 190), chip)
    if streaks:
        acc = np.maximum(chip, seam * 0.7)
        st = acc.copy()
        for i in range(3, 150, 3):
            st = np.maximum(st, np.roll(acc, i, 0) * (1 - i / 150))
        fil = gaussian_filter(rng.standard_normal((N, N)).astype(np.float32), (40, 1.5), mode='wrap'); fil /= fil.std()
        streak = np.clip(st - chip, 0, 1) * np.clip(fil * 0.5 + 0.5, 0, 1)
        alb = mix(alb, rgb(140, 72, 34) * np.ones_like(alb), streak * 0.65 * rust_amt)
    alb = alb * (1 - 0.3 * seam)[..., None]
    silt = sm(fbm(45, 5, 0.65), 1.4, 2.8)
    alb = mix(alb, rgb(120, 116, 94) * np.ones_like(alb), silt * 0.45)
    h = -chip * 1.5 + 0.15 * noise(2) - seam * 2.0 + riv * 2.0
    if corr:
        w = np.sin(xx / N * 2 * np.pi * corr); h = h + np.clip(w * 2.2, -1, 1) * 7
        alb = alb * (0.88 + 0.12 * np.clip(w * 2, -1, 1))[..., None]
    nrm = nfh(gaussian_filter(h, 0.8, mode='wrap'), 1.0)
    save(name, alb, nrm, 1 - 0.25 * chip - 0.2 * seam, np.clip(0.5 + 0.35 * chip + 0.2 * silt, 0, 1), 0.1 * chip, size)

def wood():
    a = scan('Planks012'); lum = a.mean(-1); lum = (lum - lum.mean())
    alb = rgb(104, 82, 58) * (1 + 1.6 * lum + 0.1 * fbm(100, 3))[..., None]
    m = sm(fbm(40, 5, 0.65), 0.7, 2.0)
    alb = mix(alb, rgb(88, 100, 70) * np.ones_like(alb), m * 0.5)
    nrm = scan('Planks012', 'NormalGL') * 2 - 1
    save('wood', alb, nrm, scan('Planks012', 'AmbientOcclusion', True), 0.85, 0.0)

def plant():
    """atlas: u 0..0.5 = kelp blade (v along blade, stem at bottom), u 0.5..0.75 = sea grass blades (3), u 0.75..1 = stipe/opaque."""
    W = N
    yy, xx = np.mgrid[0:W, 0:W].astype(np.float32)
    v = 1 - yy / (W - 1)
    alb = np.zeros((W, W, 3), np.float32); alpha = np.zeros((W, W), np.float32); h = np.zeros((W, W), np.float32)
    mott = fbm(30, 5, 0.6); fine = noise(2)
    # kelp blade
    u = (xx / W) * 2                      # 0..1 across blade
    width = 0.44 * np.clip(np.sin(np.clip(v * 0.93 + 0.05, 0, 1) * np.pi), 0, 1) ** 0.55
    edge = width * (1 + 0.14 * np.sin(v * 70 + 3 * noise(12)) + 0.06 * noise(6))
    k = (xx < W // 2)
    d = np.abs(u - 0.5)
    alpha[k] = ((d < edge) | ((d < 0.02) & (v < 0.97)))[k]
    mid = np.exp(-(d / 0.025) ** 2)
    vein = np.abs(np.sin((v * 22 - d * 16 + 0.3 * noise(20)) * np.pi)) ** 8
    c = rgb(122, 116, 36) * (1 + 0.14 * mott + 0.04 * fine)[..., None]
    c = mix(c, rgb(170, 152, 52) * np.ones_like(c), np.clip(mid + 0.35 * vein * (d > 0.03), 0, 1))
    c = mix(c, rgb(86, 70, 26) * np.ones_like(c), sm(d / (edge + 1e-6), 0.65, 1.0) * 0.6)
    alb[k] = c[k]; h[k] = (mid * 3 + vein * 1.0 + 0.8 * np.sin(v * 45 + 2 * noise(18)) * d * 4)[k]
    # sea grass: three blades
    k = (xx >= W // 2) & (xx < 3 * W // 4)
    u3 = ((xx - W // 2) / (W // 4)) * 3
    bi = np.floor(u3); f = u3 - bi - 0.5
    wid = 0.40 * np.clip((1.02 - v) * 3.0, 0, 1) ** 0.6 * np.where(bi == 1, 1.0, 0.85)
    alpha[k] = (np.abs(f) < wid)[k]
    c = rgb(66, 138, 58) * (1 + 0.12 * mott)[..., None]
    c = mix(c, rgb(150, 176, 70) * np.ones_like(c), sm(v, 0.45, 1.0))
    lines = np.abs(np.sin(f * 40)) ** 4
    c = c * (0.9 + 0.2 * lines)[..., None]
    alb[k] = c[k]; h[k] = (lines * 0.8)[k]
    # stipe: opaque
    k = xx >= 3 * W // 4
    c = rgb(112, 92, 34) * (1 + 0.15 * mott + 0.2 * np.abs(np.sin(xx / 7 + 2 * noise(9))))[..., None]
    alb[k] = c[k] * 0.85; alpha[k] = 1; h[k] = (np.abs(np.sin(xx / 7 + 2 * noise(9))) * 2)[k]
    # bleed colour into transparent texels for clean mips
    ind = distance_transform_edt(alpha < 0.5, return_distances=False, return_indices=True)
    alb = alb[ind[0], ind[1]]
    save('plant', alb, nfh(gaussian_filter(h, 0.8), 0.8), np.ones((W, W)), 0.6, 0.0, alpha=alpha)

def coral(name, base, tip, size=512):
    f1, f2, i = cells(2200, 1.5)
    polyp = np.clip(1 - f1 / 12, 0, 1)
    hole = sm(polyp, 0.7, 0.95)
    mott = fbm(60, 4)
    alb = rgb(*base) * (1 + 0.14 * mott)[..., None]
    alb = mix(alb, rgb(*tip) * np.ones_like(alb), np.clip(polyp * 1.1 - 0.15, 0, 1) * 0.75)
    alb = alb * (1 - 0.3 * hole)[..., None]
    h = polyp * 4 - hole * 3 + 0.5 * noise(2)
    save(name, alb, nfh(gaussian_filter(h, 1, mode='wrap'), 0.9), 0.8 + 0.2 * polyp, 0.65, 0.0, size)

def sponge():
    f1, f2, i = cells(1300, 4)
    hole = 1 - sm(f1, 3, 10); web = 1 - sm(f2 - f1, 0, 6)
    alb = rgb(226, 222, 214) * (1 + 0.08 * fbm(60, 4) + 0.12 * web - 0.45 * hole)[..., None]
    save('sponge', alb, nfh(gaussian_filter(web * 3 - hole * 5, 1, mode='wrap'), 1.0), 1 - 0.4 * hole, 0.8, 0.0, 512)

def bone():
    f1, f2, i = cells(3000, 2)
    pore = 1 - sm(f1, 1.5, 5)
    pore *= sm(fbm(50, 4), -0.2, 1.0)
    alb = rgb(206, 194, 164) * (1 + 0.08 * fbm(100, 4) - 0.3 * pore)[..., None]
    stain = sm(fbm(60, 5, 0.6), 0.5, 2.0)
    alb = mix(alb, alb * rgb(170, 130, 84), stain * 0.8)
    g2 = gaussian_filter(rng.standard_normal((N, N)).astype(np.float32), (30, 2), mode='wrap'); g2 /= g2.std()
    crack = np.exp(-(g2 / 0.06) ** 2) * sm(noise(40), 0.2, 1.4)
    alb = alb * (1 - 0.4 * crack)[..., None]
    save('bone', alb, nfh(gaussian_filter(-pore * 3 - crack * 2 + 0.6 * g2, 0.8, mode='wrap'), 1.0), 1 - 0.3 * pore, 0.75, 0.0)

def dark_metal():
    g = fbm(40, 5, 0.6); f1, f2, i = cells(500, 9)
    rip = np.sin((g * 5 + f1 / 30))
    alb = rgb(30, 30, 36) * (1 + 0.18 * fbm(80, 4) + 0.12 * rip)[..., None]
    alb = mix(alb, rgb(58, 58, 66) * np.ones_like(alb), sm(fbm(60, 4), 0.6, 1.8) * 0.5)
    save('dark_metal', alb, nfh(gaussian_filter(rip * 3 + g * 2, 2, mode='wrap'), 0.7), np.ones((N, N)), 0.22, 0.7, 512)

def caustics():
    n = 512
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    out = np.zeros((n, n), np.float32)
    for k, (count, amp) in enumerate(((42, 1.0), (90, 0.45))):
        f1, f2, i = cells(count, 7, n)
        e = f2 - f1
        out += amp * np.exp(-e / (3.5 - k)) 
    out = gaussian_filter(out, 0.8, mode='wrap')
    out = np.clip((out - 0.08) / 1.05, 0, 1) ** 1.25
    Image.fromarray((out * 255).astype(np.uint8)).save(os.path.join(TEX, 'caustics.png'))

ALL = dict(sand=sand, rock=rock, reef=reef, rust=rust, wood=wood, plant=plant, sponge=sponge, bone=bone, dark_metal=dark_metal, caustics=caustics,
           hull_paint=lambda: paint('hull_paint', (46, 54, 60), 1.0, plates=True),
           hull_red=lambda: paint('hull_red', (118, 46, 36), 0.9, plates=True),
           paint_white=lambda: paint('paint_white', (196, 194, 182), 0.6, 512),
           paint_red=lambda: paint('paint_red', (150, 52, 36), 0.55, 512, corr=8),
           paint_blue=lambda: paint('paint_blue', (44, 92, 128), 0.55, 512, corr=8),
           paint_green=lambda: paint('paint_green', (62, 108, 84), 0.55, 512, corr=8),
           paint_yellow=lambda: paint('paint_yellow', (232, 176, 30), 0.25, 512),
           coral=lambda: coral('coral', (196, 92, 42), (250, 176, 96)),
           coral_pink=lambda: coral('coral_pink', (190, 62, 108), (252, 158, 178)),
           coral_violet=lambda: coral('coral_violet', (96, 62, 160), (176, 150, 240)),
           coral_yellow=lambda: coral('coral_yellow', (190, 152, 42), (246, 226, 120)),
           coral_teal=lambda: coral('coral_teal', (92, 112, 82), (176, 186, 132)))

if __name__ == '__main__':
    import sys
    for k in (sys.argv[1:] or ALL):
        ALL[k]()
