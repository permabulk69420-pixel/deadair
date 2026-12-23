"""2048 decal/lettering atlas: albedo (RGBA), ORM and GL normal. Items are laid out once; geometry asks uv()."""
import math, random, os
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops
from scipy.ndimage import gaussian_filter

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, 'fonts')
SIZE = 2048
PPM = 1600.0
HI = 1900.0
R = random.Random(11)
NPR = np.random.default_rng(12)

def noise(w, h, sigma):
    a = gaussian_filter(NPR.standard_normal((h, w)), sigma, mode='wrap')
    return a / (a.std() + 1e-9)

def font(name, cap_px, weight=None):
    path = os.path.join(FONTS, name)
    f = ImageFont.truetype(path, 100)
    if weight:
        try: f.set_variation_by_axes([weight])
        except Exception: pass
    bb = f.getbbox('H')
    size = max(6, int(round(100 * cap_px / (bb[3] - bb[1]))))
    f = ImageFont.truetype(path, size)
    if weight:
        try: f.set_variation_by_axes([weight])
        except Exception: pass
    return f

def centred(d, xy, text, f, fill, max_w=None, img=None):
    """Draw text centred on xy (cap-height centred); squeeze horizontally if wider than max_w."""
    bb = f.getbbox(text); hb = f.getbbox('H')
    w = bb[2] - bb[0]; cap = hb[3] - hb[1]
    x = xy[0] - w / 2 - bb[0]; y = xy[1] - cap / 2 - hb[1]
    if max_w and w > max_w:
        tmp = Image.new('L', (w + 8, int(f.size * 1.8)), 0)
        ImageDraw.Draw(tmp).text((4 - bb[0], f.size * 0.3), text, font=f, fill=255)
        tmp = tmp.resize((int(max_w), tmp.height), Image.LANCZOS)
        img.paste(Image.new('RGBA', tmp.size, fill), (int(xy[0] - max_w / 2), int(y - f.size * 0.3)), tmp)
    else:
        d.text((x, y), text, font=f, fill=fill)

class Item:
    def __init__(self, name, w, h, fn, ppm=PPM):
        self.name, self.w, self.h, self.fn = name, w, h, fn
        self.px = (max(8, int(round(w * ppm))), max(8, int(round(h * ppm))))
        self.rect = None

ITEMS = {}
def item(name, w, h, ppm=PPM):
    def deco(fn):
        ITEMS[name] = Item(name, w, h, fn, ppm)
        return fn
    return deco

def layers(w, h, col, rough=0.5, metal=0.0):
    return dict(img=Image.new('RGBA', (w, h), col), rough=np.full((h, w), rough, np.float32),
                metal=np.full((h, w), metal, np.float32), height=np.zeros((h, w), np.float32))

def age(L, amount=1.0, scratches=30):
    img = np.asarray(L['img']).astype(np.float32)
    h, w = img.shape[:2]
    n = noise(w, h, 9) * 0.6 + noise(w, h, 2.5) * 0.4
    mul = 1.0 + 0.055 * amount * n[..., None]
    yy, xx = np.mgrid[0:h, 0:w]
    edge = np.minimum(np.minimum(xx, w - 1 - xx), np.minimum(yy, h - 1 - yy)).astype(np.float32)
    grime = np.exp(-edge / 10.0) * (0.6 + 0.4 * np.clip(noise(w, h, 4), -1, 1))
    mul *= 1.0 - 0.30 * amount * grime[..., None]
    img[..., :3] = np.clip(img[..., :3] * mul, 0, 255)
    out = Image.fromarray(img.astype(np.uint8), 'RGBA')
    d = ImageDraw.Draw(out, 'RGBA')
    for _ in range(int(min(scratches, w * h / 1500.0) * amount)):
        x, y = R.uniform(0, w), R.uniform(0, h); a = R.uniform(0, 6.28); l = R.uniform(4, 26)
        c = R.choice([(255, 250, 230, 40), (30, 20, 10, 55)])
        d.line([x, y, x + l * math.cos(a), y + l * math.sin(a)], fill=c, width=1)
    out.putalpha(L['img'].getchannel('A'))
    L['img'] = out
    L['rough'] = np.clip(L['rough'] + 0.06 * n, 0.05, 1)
    return L

def engrave(L, mask_img, colour, depth=1.0):
    m = np.asarray(mask_img).astype(np.float32) / 255.0
    L['img'].paste(Image.new('RGBA', mask_img.size, colour), (0, 0), mask_img)
    L['height'] -= gaussian_filter(m, 1.0) * depth

def plate(w, h, lines, style='ivory', font_name='BarlowCondensed-SemiBold.ttf'):
    """lines: list of (text, cap_m, ycentre_fraction)."""
    cols = {'ivory': ((196, 188, 160, 255), (22, 20, 16, 255), 0.42, 0.0),
            'black': ((26, 27, 25, 255), (214, 204, 170, 255), 0.35, 0.0),
            'brass': ((150, 118, 62, 255), (28, 20, 10, 255), 0.36, 0.9),
            'red': ((128, 30, 24, 255), (232, 222, 196, 255), 0.4, 0.0),
            'yellow': ((198, 158, 40, 255), (24, 20, 10, 255), 0.45, 0.0)}[style]
    def fn(W, H):
        L = layers(W, H, cols[0], cols[2], cols[3])
        mask = Image.new('L', (W, H), 0); d = ImageDraw.Draw(mask)
        inset = max(3, int(min(W, H) * 0.07))
        d.rectangle([inset, inset, W - 1 - inset, H - 1 - inset], outline=200, width=max(1, int(min(W, H) * 0.018)))
        rgba = Image.new('RGBA', (W, H), (0, 0, 0, 0)); dd = ImageDraw.Draw(rgba)
        for text, cap, fy in lines:
            f = font(font_name, cap * W / w)
            centred(dd, (W / 2, H * fy), text, f, (255, 255, 255, 255), max_w=W - 2.6 * inset, img=rgba)
        mask = ImageChops.lighter(mask, rgba.getchannel('A'))
        engrave(L, mask, cols[1])
        return age(L, 0.8)
    return fn

def add_plate(name, w, h, lines, style='ivory', **kw):
    ITEMS[name] = Item(name, w, h, plate(w, h, lines, style, **kw))

def dial_face(name, dia, labels, ticks, title, red=None, red_from=None):
    """labels: [(angle_deg_clockwise_from_12, text)], ticks: [(angle, major)], red: (a0,a1)"""
    def fn(W, H):
        L = layers(W, H, (0, 0, 0, 0), 0.55)
        img = L['img']; d = ImageDraw.Draw(img); cx, cy = W / 2, H / 2; rad = W / 2
        d.ellipse([0, 0, W - 1, H - 1], fill=(206, 197, 166, 255))
        def pt(a, r):
            a = math.radians(a); return (cx + r * math.sin(a), cy - r * math.cos(a))
        if red:
            d.arc([cx - rad * 0.90, cy - rad * 0.90, cx + rad * 0.90, cy + rad * 0.90], red[0] - 90, red[1] - 90, fill=(150, 32, 24, 255), width=int(rad * 0.13))
        for a, major in ticks:
            r0 = rad * (0.77 if major else 0.82)
            d.line([pt(a, r0), pt(a, rad * 0.90)], fill=(24, 22, 18, 255), width=max(2, int(rad * (0.028 if major else 0.012))))
        big = len(labels) > 8
        f = font('Oswald.ttf', W * (0.068 if big else 0.074), 600)
        for a, t in labels:
            centred(d, pt(a, rad * (0.62 if not big else 0.63)), t, f, (20, 18, 14, 255))
        if title:
            centred(d, (cx, cy + rad * 0.40), title, font('BarlowCondensed-SemiBold.ttf', W * 0.060), (30, 26, 20, 255))
        centred(d, (cx, cy - rad * 0.30), '\u0410\u041a-9' if name == 'clock' else '', font('BarlowCondensed-SemiBold.ttf', 14), (60, 50, 40, 255))
        return age(L, 0.7, 12)
    ITEMS[name] = Item(name, dia, dia, fn, HI)


# ---------------- labels: few and large
def label(name, w, h, text, cap, style='ivory'):
    add_plate(name, w, h, [(text, cap, 0.5)], style, font_name='BarlowSemiCondensed-Bold.ttf')
label('drive', 0.100, 0.034, 'DRIVE', 0.018)
label('claw', 0.092, 0.034, 'CLAW', 0.018)
label('lights', 0.096, 0.030, 'LIGHTS', 0.016)
label('sonar', 0.088, 0.026, 'SONAR', 0.014)
label('depth', 0.090, 0.024, 'DEPTH m', 0.0125)
label('air', 0.060, 0.024, 'AIR', 0.0135)
label('rec_tag', 0.200, 0.060, 'DATA RECORDER', 0.022, 'yellow')
add_plate('maker', 0.090, 0.040, [('TINY TERN  II', 0.0115, 0.35), ('rated 350 m  \u00b7  1 crew', 0.008, 0.72)], 'brass')

def lin_angle(v, vmax):
    return -135.0 + 270.0 * v / vmax
dial_face('dial_depth', 0.100, [(lin_angle(v, 400), str(v)) for v in (0, 100, 200, 300, 400)],
          [(lin_angle(v, 400), v % 100 == 0) for v in range(0, 401, 20)], 'm', red=(lin_angle(300, 400), 135.0))
dial_face('dial_air', 0.100, [(lin_angle(v, 100), str(v)) for v in (0, 25, 50, 75, 100)],
          [(lin_angle(v, 100), v % 25 == 0) for v in range(0, 101, 5)], '%', red=(-135.0, lin_angle(25, 100)))
def swatch(name, col, rough, metal=0.0, size=256, var=0.08, chips=False):
    def fn(W, H):
        L = layers(W, H, col + (255,), rough, metal)
        img = np.asarray(L['img']).astype(np.float32)
        n = noise(W, H, 14) * 0.7 + noise(W, H, 3) * 0.4
        img[..., :3] *= 1 + var * n[..., None]
        if chips:
            m = np.clip((noise(W, H, 4) * 0.7 + noise(W, H, 1.5) * 0.5 - 1.9) * 3, 0, 1)
            img[..., :3] = img[..., :3] * (1 - m[..., None]) + np.array((70, 52, 40)) * m[..., None]
            L['height'] -= m.astype(np.float32) * 0.5
        L['img'] = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), 'RGBA')
        return L
    ITEMS[name] = Item(name, size / PPM, size / PPM, fn)


swatch('sw_red', (168, 40, 26), 0.35, chips=True)
swatch('sw_orange', (226, 100, 22), 0.4, chips=True)
swatch('sw_white', (206, 202, 188), 0.35)
swatch('sw_black', (20, 19, 18), 0.45)
swatch('sw_needle', (16, 12, 10), 0.45, size=64)
swatch('sw_needlered', (170, 34, 20), 0.4, size=64)
swatch('sw_warmglass', (255, 196, 122), 0.1)
swatch('sw_lampglass', (232, 240, 236), 0.05)
swatch('sw_green', (60, 190, 110), 0.15, size=64)
swatch('sw_amber', (230, 150, 36), 0.15, size=64)
swatch('sw_cable_y', (196, 156, 30), 0.55, size=64)
swatch('sw_cable_b', (40, 74, 112), 0.55, size=64)
swatch('sw_cable_r', (130, 34, 28), 0.55, size=64)
swatch('sw_paper', (214, 204, 176), 0.85, var=0.05)
swatch('sw_olive', (84, 90, 66), 0.45, chips=True)
# small parts of movables draw from here, so each movable stays one or two draws
swatch('sw_m_steel', (118, 114, 106), 0.42, metal=0.85, var=0.14, chips=True)
swatch('sw_m_brass', (170, 132, 70), 0.34, metal=0.9, var=0.14)
swatch('sw_m_rubber', (30, 30, 30), 0.62, var=0.18)
swatch('sw_m_dark', (36, 35, 33), 0.42, var=0.12)
swatch('sw_m_orange', (222, 96, 24), 0.36, var=0.07, chips=True, size=384)

@item('sw_tape', 0.10, 0.03)
def _tape(W, H):
    L = layers(W, H, (200, 206, 204, 255), 0.18, 0.6)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    cell = ((xx + yy) // 9 + (xx - yy) // 9) % 2
    img = np.asarray(L['img']).astype(np.float32)
    img[..., :3] *= (0.9 + 0.14 * cell + 0.05 * noise(W, H, 1.0))[..., None]
    scuff = np.clip(noise(W, H, 5) - 1.2, 0, 1)[..., None]
    img[..., :3] = img[..., :3] * (1 - scuff * 0.5) + np.array((90, 84, 70)) * scuff * 0.5
    L['img'] = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), 'RGBA')
    return L

@item('photo', 0.130, 0.100, ppm=2600)
def _photo(W, H):
    """A snapshot in a white border: a small boat, a jetty, a dog, an evening sea."""
    L = layers(W, H, (232, 228, 214, 255), 0.25)
    img = L['img']; m = int(W * 0.055); w, h = W - 2 * m, int(H * 0.78)
    sky = np.zeros((h, w, 3), np.float32)
    t = np.linspace(0, 1, h)[:, None]
    hz = 0.52
    top = np.array((88, 126, 170)); low = np.array((246, 182, 118))
    sea0 = np.array((150, 138, 126)); sea1 = np.array((30, 62, 78))
    k = np.clip(t / hz, 0, 1); s = np.clip((t - hz) / (1 - hz), 0, 1)
    col = np.where((t < hz)[..., None], top + (low - top) * k[..., None] ** 1.6, sea0 + (sea1 - sea0) * s[..., None] ** 0.7)
    sky[:] = col
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    sun = np.hypot(xx - w * 0.7, yy - h * 0.43)
    sky += np.exp(-(sun / (h * 0.07)) ** 4)[..., None] * np.array((80, 70, 40)) + np.exp(-sun / (h * 0.2))[..., None] * np.array((40, 24, 0))
    gl = gaussian_filter(NPR.standard_normal((h, w)), (0.8, 5)); gl /= gl.std()
    sea = (yy > h * hz)
    sky += (np.clip(gl - 1.0, 0, 2) * sea * np.exp(-((xx - w * 0.7) / (w * 0.12)) ** 2))[..., None] * np.array((90, 70, 30))
    sky += (gl * sea * 7)[..., None]
    pic = Image.fromarray(np.clip(sky, 0, 255).astype(np.uint8), 'RGB').convert('RGBA')
    d = ImageDraw.Draw(pic)
    # jetty
    d.polygon([(0, h * 0.80), (w * 0.62, h * 0.74), (w * 0.66, h * 0.79), (0, h * 0.98)], fill=(92, 62, 40, 255))
    for i in range(5):
        x = w * (0.08 + 0.13 * i); d.rectangle([x, h * 0.86 - i * h * 0.018, x + w * 0.018, h], fill=(52, 36, 26, 255))
    # little orange sub on the water
    cx, cy = w * 0.78, h * 0.68
    d.ellipse([cx - w * .11, cy - h * .06, cx + w * .11, cy + h * .075], fill=(222, 104, 30, 255))
    d.ellipse([cx - w * .055, cy - h * .11, cx + w * .055, cy + h * .01], fill=(232, 236, 230, 255))
    d.ellipse([cx - w * .032, cy - h * .09, cx + w * .032, cy - h * .015], fill=(70, 110, 130, 255))
    d.rectangle([cx - w * .12, cy + h * .045, cx + w * .12, cy + h * .075], fill=(40, 34, 30, 255))
    # a sitting dog and a person with an arm round it, from behind
    ink = (34, 24, 22, 255)
    d.ellipse([w * .23, h * .44, w * .31, h * .56], fill=ink)
    d.polygon([(w * .20, h * .80), (w * .215, h * .57), (w * .27, h * .54), (w * .325, h * .57), (w * .34, h * .80)], fill=ink)
    d.line([(w * .31, h * .62), (w * .40, h * .66)], fill=ink, width=int(w * .028))
    d.ellipse([w * .37, h * .55, w * .45, h * .66], fill=ink)
    d.ellipse([w * .36, h * .53, w * .39, h * .62], fill=ink); d.ellipse([w * .43, h * .53, w * .46, h * .62], fill=ink)
    d.ellipse([w * .355, h * .63, w * .475, h * .80], fill=ink)
    img.paste(pic, (m, m))
    d = ImageDraw.Draw(img)
    centred(d, (W / 2, H * 0.90), 'first dive!  me + Biscuit', font('ReenieBeanie.ttf', H * 0.075), (36, 40, 90, 255), max_w=W * 0.9, img=img)
    return age(L, 0.5, 10)

@item('sticker', 0.120, 0.120, ppm=2000)
def _sticker(W, H):
    L = layers(W, H, (0, 0, 0, 0), 0.3)
    img = L['img']; d = ImageDraw.Draw(img); c = W / 2
    d.ellipse([2, 2, W - 3, H - 3], fill=(236, 232, 214, 255))
    d.ellipse([W * .045, H * .045, W * .955, H * .955], fill=(24, 108, 128, 255))
    # octopus
    o = (240, 120, 70, 255)
    d.ellipse([c - W * .16, H * .26, c + W * .16, H * .56], fill=o)
    for i, x in enumerate((-.19, -.12, -.04, .04, .12, .19)):
        pts = [(c + x * W * (1 + 0.5 * t) + math.sin(t * 6 + i) * W * .022, H * (.50 + .2 * t)) for t in np.linspace(0, 1, 12)]
        for k in range(11):
            d.line([pts[k], pts[k + 1]], fill=o, width=int(W * (.05 - .0028 * k)))
    for x in (-.06, .06):
        d.ellipse([c + x * W - W * .035, H * .37, c + x * W + W * .035, H * .45], fill=(250, 248, 236, 255))
        d.ellipse([c + x * W - W * .016, H * .395, c + x * W + W * .016, H * .435], fill=(20, 20, 30, 255))
    for r, y in ((.02, .25), (.012, .19), (.016, .31)):
        d.ellipse([c + W * .24 - W * r, H * y - W * r, c + W * .24 + W * r, H * y + W * r], outline=(220, 240, 240, 255), width=3)
    centred(d, (c, H * .15), 'STAY CURIOUS', font('Oswald.ttf', H * .078, 700), (240, 236, 214, 255))
    centred(d, (c, H * .83), 'DIVE CLUB \u00b7 87', font('Oswald.ttf', H * .065, 600), (240, 236, 214, 255))
    return age(L, 0.6, 14)

def pack():
    order = sorted(ITEMS.values(), key=lambda i: (-i.px[1], -i.px[0]))
    pad = 8
    free_y = pad; shelves = []
    for it in order:
        w, h = it.px
        for s in shelves:
            if h <= s[1] and s[2] + w + pad <= SIZE:
                it.rect = (s[2], s[0], w, h); s[2] += w + pad; break
        else:
            assert free_y + h + pad <= SIZE and w + 2 * pad <= SIZE, ('atlas full', it.name, w, h, free_y)
            shelves.append([free_y, h, pad + w + pad]); it.rect = (pad, free_y, w, h); free_y += h + pad
    return free_y

USED = pack()

def uv(name, inset=0.5):
    x, y, w, h = ITEMS[name].rect
    return ((x + inset) / SIZE, (y + inset) / SIZE, (x + w - inset) / SIZE, (y + h - inset) / SIZE)

def size(name):
    it = ITEMS[name]; return it.w, it.h

def build(outdir):
    alb = Image.new('RGBA', (SIZE, SIZE), (90, 86, 76, 0))
    orm = np.zeros((SIZE, SIZE, 3), np.float32); orm[..., 0] = 1; orm[..., 1] = 0.6
    height = np.zeros((SIZE, SIZE), np.float32)
    for it in ITEMS.values():
        x, y, w, h = it.rect
        L = it.fn(w, h)
        g = 4
        def bleed(a):
            return np.pad(a, [(g, g), (g, g)] + [(0, 0)] * (a.ndim - 2), mode='edge')
        a = bleed(np.asarray(L['img']))
        alb.paste(Image.fromarray(a, 'RGBA'), (x - g, y - g))
        orm[y - g:y + h + g, x - g:x + w + g, 1] = bleed(L['rough'])
        orm[y - g:y + h + g, x - g:x + w + g, 2] = bleed(L['metal'])
        height[y - g:y + h + g, x - g:x + w + g] = bleed(L['height'])
    gx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * 0.5
    gy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * 0.5
    n = np.stack([-gx * 2.0, gy * 2.0, np.ones_like(gx)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    alb.save(os.path.join(outdir, 'sub_decal_albedo.png'))
    Image.fromarray((np.clip(n * 0.5 + 0.5, 0, 1) * 255).astype(np.uint8)).save(os.path.join(outdir, 'sub_decal_normal.png'))
    Image.fromarray((np.clip(orm, 0, 1) * 255).astype(np.uint8)).save(os.path.join(outdir, 'sub_decal_orm.png'))

if __name__ == '__main__':
    build('/home/claude/deep/textures'); print('atlas used height', USED)
