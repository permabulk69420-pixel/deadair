"""Tileable 1024 sets: <name>_albedo.png (sRGB), <name>_normal.png (GL), <name>_orm.png (AO, roughness, metallic).
Built from CC0 ambientCG scans (dl_tex/, fetched on demand) plus periodic noise."""
import os, io, zipfile, urllib.request
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
DL = os.path.join(HERE, 'dl_tex')
OUT = '/home/claude/deadair/textures'
N = 1024
rng = np.random.default_rng(7)

def scan(aid, kind='Color', gray=False):
    d = os.path.join(DL, aid)
    p = os.path.join(d, f'{aid}_1K-JPG_{kind}.jpg')
    if not os.path.exists(p):
        req = urllib.request.Request(f'https://ambientcg.com/get?file={aid}_1K-JPG.zip', headers={'User-Agent': 'deadair-art/1.0'})
        os.makedirs(d, exist_ok=True)
        zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(req).read())).extractall(d)
    im = Image.open(p).convert('L' if gray else 'RGB').resize((N, N), Image.LANCZOS)
    return np.asarray(im).astype(np.float32) / 255.0

def noise(sigma):
    a = gaussian_filter(rng.standard_normal((N, N)).astype(np.float32), sigma, mode='wrap')
    return a / (a.std() + 1e-9)

def fbm(base, octaves=4, gain=0.55):
    s = 0; amp = 1
    for i in range(octaves):
        s = s + noise(base / (2 ** i)) * amp; amp *= gain
    return s / np.std(s)

def smooth01(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)

def highpass(a, sigma=40):
    return a - gaussian_filter(a, sigma, mode='wrap')

def normal_from_height(h, strength):
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5 * strength
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 0.5 * strength
    n = np.stack([-dx, dy, np.ones_like(h)], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True)

def blend_normals(a, b):
    n = np.stack([a[..., 0] + b[..., 0], a[..., 1] + b[..., 1], a[..., 2] * b[..., 2]], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True)

def save(name, alb, nrm, ao, rough, metal):
    Image.fromarray((np.clip(alb, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(OUT, name + '_albedo.png'))
    Image.fromarray((np.clip(nrm * 0.5 + 0.5, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(OUT, name + '_normal.png'))
    orm = np.stack([ao, rough, metal], -1)
    Image.fromarray((np.clip(orm, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(OUT, name + '_orm.png'))

def rgb(r, g, b):
    return np.array((r, g, b), np.float32) / 255.0

def mix(a, b, m):
    return a * (1 - m[..., None]) + b * m[..., None]

def scan_normal(aid):
    return scan(aid, 'NormalGL') * 2 - 1

def flat(c):
    return np.ones((N, N, 3), np.float32) * rgb(*c)

def paint():
    """Pale grey-green marine enamel, orange peel, sparse chips through red-oxide primer to steel."""
    mott = fbm(90, 4)
    base = flat((128, 140, 123)) * (1 + 0.045 * mott)[..., None] + (0.012 * fbm(160, 2))[..., None] * rgb(255, 230, 150)
    grain = highpass(scan('Metal032', 'Roughness', True), 6)
    base *= (1 + 0.25 * grain)[..., None]
    chipn = fbm(12, 5, 0.62) + 0.6 * noise(70)
    chip = smooth01(chipn, 2.75, 2.85)
    halo = smooth01(chipn, 2.25, 2.65) * (1 - chip)
    core = smooth01(chipn, 3.05, 3.2)
    alb = mix(base, base * rgb(205, 190, 160) * 1.15, halo * 0.5)
    primer = mix(flat((112, 62, 44)), scan('Rust007'), np.full((N, N), 0.35, np.float32))
    alb = mix(alb, primer, chip)
    steel_ = flat((92, 88, 82)) * (1 + 0.1 * noise(2))[..., None]
    alb = mix(alb, steel_, core)
    acc = chip.copy()
    for i in range(1, 90, 2):
        acc = np.maximum(acc, np.roll(chip, i, 0) * (1 - i / 90.0))
    streak = np.clip(acc - chip, 0, 1) * np.clip(gaussian_filter(rng.standard_normal((N, N)), (30, 1.2), mode='wrap') * 6 + 0.6, 0, 1)
    alb = mix(alb, alb * rgb(190, 130, 80) * 1.1, np.clip(streak * 0.38, 0, 1))
    sc = scan('PaintedMetal004')
    scr = smooth01(sc[..., 1], 0.42, 0.75) * smooth01(noise(50), 0.3, 1.5)
    alb = mix(alb, flat((176, 180, 168)), scr * 0.45)
    speck = smooth01(noise(0.8), 2.9, 3.4)
    alb = mix(alb, flat((70, 52, 36)), speck * 0.7)
    h = -chip * 1.6 - core * 0.5 + 0.10 * noise(3.0) + 0.05 * noise(1.2) - scr * 0.3
    nrm = normal_from_height(gaussian_filter(h, 0.7, mode='wrap'), 1.0)
    rough = 0.42 + 0.06 * mott + 0.3 * chip - 0.12 * core + 0.1 * streak + 0.2 * grain
    save('paint', alb, nrm, 1 - 0.25 * chip, np.clip(rough, 0.2, 0.95), core * 0.75)

def steel():
    """Worn dark mill steel with rust bloom."""
    lum = scan('Metal063').mean(-1)
    alb = flat((118, 114, 108)) * (1 + 1.4 * highpass(lum, 60) + 0.07 * fbm(80))[..., None]
    rustm = smooth01(fbm(45, 5, 0.6), 0.9, 2.1)
    alb = mix(alb, scan('Rust009') * rgb(225, 215, 205) * 0.8, rustm * 0.85)
    scr = smooth01(scan('PaintedMetal004')[..., 1], 0.45, 0.8)
    alb = mix(alb, flat((182, 178, 168)), scr * 0.5 * (1 - rustm))
    nrm = blend_normals(scan_normal('Metal063'), normal_from_height(rustm * 0.8 + 0.12 * noise(1.5) * (0.4 + rustm) - scr * 0.4, 1.0))
    rough = 0.40 + 0.38 * rustm + 0.08 * noise(30) - 0.12 * scr
    metal = 0.9 - 0.65 * rustm
    save('steel', alb, nrm, np.ones((N, N)), np.clip(rough, 0.2, 0.95), np.clip(metal, 0, 1))

def dark():
    """Black crackle enamel / bakelite, scuffed."""
    cells = 90
    pts = (np.stack(np.meshgrid(np.arange(cells), np.arange(cells)), -1) + rng.random((cells, cells, 2))) * (N / cells)
    P = pts.reshape(-1, 2)
    P = np.concatenate([P + np.array((dx, dy)) * N for dx in (-1, 0, 1) for dy in (-1, 0, 1)])
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32)
    xx += noise(5) * 2.2; yy += noise(5) * 2.2
    d, _ = cKDTree(P).query(np.stack([xx.ravel(), yy.ravel()], -1), k=2)
    edge = (d[:, 1] - d[:, 0]).reshape(N, N)
    ridge = 1 - smooth01(edge, 0.0, 4.0)
    mott = fbm(60, 4)
    alb = flat((34, 34, 32)) * (1 + 0.16 * mott)[..., None] * (1 - 0.30 * ridge[..., None])
    scr = smooth01(scan('PaintedMetal004')[..., 1], 0.45, 0.8) * smooth01(noise(40), 0, 1.4)
    alb = mix(alb, flat((104, 98, 86)), scr * 0.55)
    dust = smooth01(fbm(30, 5, 0.65), 1.2, 2.8)
    alb = mix(alb, flat((82, 74, 60)), dust * 0.4)
    nrm = normal_from_height(gaussian_filter(-ridge * 1.0 + 0.08 * noise(1.0) - scr * 0.5, 0.8, mode='wrap'), 0.9)
    rough = 0.38 + 0.25 * dust + 0.08 * mott + 0.1 * ridge - 0.08 * scr
    save('dark', alb, nrm, 1 - 0.2 * ridge, np.clip(rough, 0.2, 0.9), scr * 0.3)

def floor():
    """Rusty, oily, trodden steel for grating and bilge."""
    base = scan('Rust007').mean(-1)
    alb = flat((78, 72, 64)) * (1 + 1.1 * highpass(base, 50) + 0.1 * fbm(70))[..., None]
    rustm = smooth01(fbm(55, 5, 0.6), 0.6, 2.1)
    alb = mix(alb, scan('Rust009') * rgb(190, 170, 160) * 0.75, rustm * 0.8)
    worn = smooth01(fbm(35, 5, 0.6), 0.8, 2.2) * (1 - rustm)
    alb = mix(alb, flat((128, 122, 112)), worn * 0.7)
    oil = smooth01(fbm(100, 3), 0.9, 1.8)
    alb *= (1 - 0.35 * oil)[..., None]
    nrm = blend_normals(scan_normal('Rust007'), normal_from_height(0.15 * noise(1.4) + rustm * 0.6, 1.0))
    rough = 0.55 + 0.25 * rustm - 0.15 * worn - 0.3 * oil
    metal = 0.75 - 0.5 * rustm + 0.15 * worn
    save('floor', alb, nrm, np.ones((N, N)), np.clip(rough, 0.18, 0.95), np.clip(metal, 0, 1))

def brass():
    """Tarnished brass."""
    lum = scan('Metal041A', 'Color', True)
    alb = flat((172, 134, 70)) * (1 + 0.9 * highpass(lum, 30) + 0.06 * fbm(70))[..., None]
    tarn = smooth01(fbm(50, 5, 0.6), -0.1, 1.7)
    alb = mix(alb, alb * rgb(150, 130, 105), tarn * 0.8)
    verd = smooth01(fbm(20, 5, 0.65), 2.0, 3.0)
    alb = mix(alb, flat((72, 108, 88)), verd * 0.6)
    scr = smooth01(scan('PaintedMetal004')[..., 1], 0.45, 0.8)
    alb = mix(alb, flat((222, 190, 122)), scr * 0.45)
    nrm = normal_from_height(0.10 * noise(1.3) - scr * 0.35 + verd * 0.4, 1.0)
    rough = 0.30 + 0.22 * tarn + 0.35 * verd - 0.08 * scr
    save('brass', alb, nrm, np.ones((N, N)), np.clip(rough, 0.15, 0.9), 0.95 - 0.5 * verd)

def build():
    os.makedirs(OUT, exist_ok=True)
    for f in (paint, steel, dark, floor, brass):
        f(); print('tex', f.__name__, flush=True)

if __name__ == '__main__':
    build()
