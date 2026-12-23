"""Tileable 1024 sets sub_*: <name>_albedo.png (sRGB), _normal.png (GL), _orm.png. CC0 ambientCG scans + periodic noise."""
import sys, numpy as np
from scipy.ndimage import gaussian_filter
import textures as T
from textures import scan, scan_normal, fbm, noise, smooth01, highpass, mix, rgb, flat, normal_from_height, blend_normals, save, N
T.OUT = '/home/claude/deep/textures'

def enamel(name, col, seed_off=0, chips=1.0, dirt=(150, 120, 90), dirt_amt=0.5, rough=0.4, under=(112, 62, 44)):
    mott = fbm(90, 4)
    base = flat(col) * (1 + 0.05 * mott)[..., None]
    grain = highpass(scan('Metal032', 'Roughness', True), 6)
    base *= (1 + 0.18 * grain)[..., None]
    chipn = fbm(10, 5, 0.62) + 0.6 * noise(60)
    t = 3.0 - 0.25 * chips
    chip = smooth01(chipn, t, t + 0.1); halo = smooth01(chipn, t - 0.5, t - 0.1) * (1 - chip)
    core = smooth01(chipn, t + 0.3, t + 0.45)
    alb = mix(base, base * rgb(205, 190, 160) * 1.15, halo * 0.45)
    alb = mix(alb, mix(flat(under), scan('Rust007'), np.full((N, N), 0.3, np.float32)), chip)
    alb = mix(alb, flat((100, 98, 92)) * (1 + 0.1 * noise(2))[..., None], core)
    g = smooth01(fbm(50, 5, 0.62), 0.5, 2.6)
    alb = mix(alb, alb * rgb(*dirt) * 1.25, g * dirt_amt)
    sc = scan('PaintedMetal004')
    scr = smooth01(sc[..., 1], 0.45, 0.8) * smooth01(noise(45), 0.2, 1.5)
    alb = mix(alb, alb * 0.5 + 0.35, scr * 0.5)
    h = -chip * 1.4 - core * 0.4 + 0.08 * noise(3.0) + 0.04 * noise(1.2) - scr * 0.3
    nrm = normal_from_height(gaussian_filter(h, 0.7, mode='wrap'), 1.0)
    r = rough + 0.06 * mott + 0.3 * chip - 0.1 * core + 0.18 * g + 0.2 * grain - 0.08 * scr
    save(name, alb, nrm, 1 - 0.2 * chip, np.clip(r, 0.2, 0.95), core * 0.7)

def paint():   # interior: aged oyster-grey blue, hand-repainted
    enamel('sub_paint', (104, 116, 116), chips=0.8, dirt=(150, 125, 95), dirt_amt=0.55, rough=0.42)
def white():
    enamel('sub_white', (218, 214, 200), chips=0.7, dirt=(150, 150, 105), dirt_amt=0.45, rough=0.34)
def orange():
    enamel('sub_orange', (224, 96, 24), chips=0.9, dirt=(140, 110, 80), dirt_amt=0.4, rough=0.36, under=(150, 146, 134))
def antifoul():
    mott = fbm(120, 4); g = smooth01(fbm(35, 6, 0.65), 0.2, 2.2)
    alb = flat((112, 40, 32)) * (1 + 0.12 * mott + 0.06 * fbm(12, 3))[..., None]
    alb = mix(alb, flat((62, 74, 50)) * (1 + 0.3 * noise(1.5))[..., None], g * 0.8)
    barn = smooth01(noise(2.2) + 0.9 * noise(40) , 3.1, 3.6)
    alb = mix(alb, flat((168, 160, 138)), barn)
    nrm = normal_from_height(barn * 2.0 + g * 0.4 * noise(2) + 0.1 * noise(3), 1.0)
    save('sub_antifoul', alb, nrm, 1 - 0.2 * barn, np.clip(0.6 + 0.25 * g, 0.2, 0.95), np.zeros((N, N)))
def pad():     # worn brown-olive leatherette
    lum = scan('Leather037').mean(-1)
    worn = smooth01(fbm(70, 5, 0.6), 0.6, 2.4)
    alb = flat((82, 64, 47)) * (1 + 1.6 * highpass(lum, 30) + 0.08 * fbm(80, 3))[..., None]
    alb = mix(alb, flat((140, 112, 80)), worn * 0.55)
    nrm = scan_normal('Leather037')
    rough = 0.55 - 0.18 * worn + 0.08 * fbm(40)
    save('sub_pad', alb, nrm, np.ones((N, N)), np.clip(rough, 0.25, 0.9), np.zeros((N, N)))
def rubber():
    lum = scan('Rubber004').mean(-1)
    alb = flat((30, 30, 30)) * (1 + 1.5 * highpass(lum, 30) + 0.1 * fbm(70))[..., None]
    alb = mix(alb, flat((88, 80, 68)), smooth01(fbm(40, 5, 0.65), 1.3, 2.8) * 0.5)
    save('sub_rubber', alb, scan_normal('Rubber004'), np.ones((N, N)), np.clip(0.62 + 0.08 * fbm(50), 0.3, 0.9), np.zeros((N, N)))
def _copy(src, dst, gain=1.0):
    from PIL import Image
    import os
    T.OUT = '/home/claude/deep/textures'
def dark():
    T.dark(); ren('dark')
def steel():
    T.steel(); ren('steel')
def brass():
    T.brass(); ren('brass')
def ren(n):
    import os
    for k in ('albedo', 'normal', 'orm'):
        os.replace(f'{T.OUT}/{n}_{k}.png', f'{T.OUT}/sub_{n}_{k}.png')

def alien():
    """Near-black metal: faint machined lay, a ghost of a hexagonal order, mirror-smooth."""
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) / N
    def stripes(k, l): return np.cos(2 * np.pi * (k * xx + l * yy))
    hexa = (stripes(12, 0) + stripes(6, 10) + stripes(-6, 10)) / 3
    fine = gaussian_filter(np.random.default_rng(3).standard_normal((N, N)).astype(np.float32), (0.6, 30), mode='wrap')
    fine /= fine.std()
    line = smooth01(-hexa, 0.43, 0.49)
    tone = fbm(150, 3)
    alb = flat((19, 21, 24)) * (1 + 0.10 * tone + 0.05 * fine - 0.25 * line)[..., None]
    nrm = normal_from_height(gaussian_filter(-line * 0.5, 1.0, mode='wrap') + 0.03 * fine, 1.0)
    rough = 0.22 + 0.04 * fine + 0.06 * tone + 0.15 * line
    save('sub_alien', alb, nrm, np.ones((N, N)), np.clip(rough, 0.12, 0.6), np.full((N, N), 0.9))

ALL = [paint, white, orange, antifoul, pad, rubber, dark, steel, brass, alien]
if __name__ == '__main__':
    for f in ALL:
        if len(sys.argv) > 1 and f.__name__ not in sys.argv[1:]: continue
        f(); print('tex', f.__name__, flush=True)
