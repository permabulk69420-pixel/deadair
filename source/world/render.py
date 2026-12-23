"""render.py name|all [size]: screenshots of the built world through a stand-in underwater look -> cache/shots/<set>.jpg"""
import sys, os, json, math, subprocess
from PIL import Image, ImageDraw
from common import *

def p(name, pos, look):
    return [name, *pos, *look]

SETS = {}
def path_shots():
    import layout as L
    # the sub's route: start -> buoys -> wreck -> sinkhole, a view about every 30 m
    pts = [(0, -10, 0)] + [(x, y + 1.5, z) for x, y, z in L.BUOYS] + [(30, -103, -268), (8, -100, -290), (-16, -94, -322), (-30, -108, -358), (-35, -114, -400)]
    out = []; acc = 0; cur = np.array(pts[0], float); i = 0
    route = []
    for a, b in zip(pts[:-1], pts[1:]):
        a = np.array(a, float); b = np.array(b, float)
        n = max(1, int(np.linalg.norm(b - a) / 2))
        route += [a + (b - a) * t / n for t in range(n)]
    route.append(np.array(pts[-1], float))
    last = None
    for k, q in enumerate(route):
        if last is None or np.linalg.norm(q - last) >= 30:
            ahead = route[min(k + 10, len(route) - 1)]
            if np.linalg.norm(ahead - q) < 2:
                ahead = np.array((-35, -130, -450.0))
            d = ahead - q; d /= np.linalg.norm(d)
            look = q + d * 10 + np.array((0, -1.2, 0))
            out.append(p('path%02d' % len(out), q.tolist(), look.tolist()))
            last = q
    return out

def shots(name):
    if name == 'path':
        return path_shots()
    return json.load(open(os.path.join(HERE, 'views.json')))[name]

def run(name, size=700, cols=4):
    s = shots(name)
    d = os.path.join(CACHE, 'shots', name); os.makedirs(d, exist_ok=True)
    js = os.path.join(d, 'shots.json'); json.dump(s, open(js, 'w'))
    r = subprocess.run(['nice', 'xvfb-run', '-a', 'godot', '--path', os.path.join(HERE, 'godot'), '--xr-mode', 'off', '--rendering-driver', 'opengl3',
                        '--audio-driver', 'Dummy', '-s', 'shot.gd', '--', js, d, str(size)], capture_output=True, text=True, timeout=590)
    for line in (r.stdout + r.stderr).splitlines():
        if (('ERROR' in line and 'leaked' not in line and 'never freed' not in line and 'in use at exit' not in line) or 'SHADER' in line or line.startswith('STATS')) and 'ALSA' not in line:
            print(line[:900])
    ims = []
    for e in s:
        im = Image.open(os.path.join(d, e[0] + '.png')).convert('RGB')
        ImageDraw.Draw(im).text((6, 6), e[0], fill=(255, 255, 0))
        ims.append(im)
    cols = min(cols, len(ims)); rows = math.ceil(len(ims) / cols)
    W = Image.new('RGB', (cols * size, rows * size))
    for i, im in enumerate(ims):
        W.paste(im, ((i % cols) * size, (i // cols) * size))
    k = min(1, 2000 / max(W.size))
    out = os.path.join(CACHE, 'shots', name + '.jpg')
    W.resize((int(W.width * k), int(W.height * k)), Image.LANCZOS).save(out, quality=88)
    print(out)

if __name__ == '__main__':
    run(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 600)
