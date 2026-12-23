"""Build all props -> props.glb (+ colliders for arches/big rocks in cache)."""
import os, json, pickle
import numpy as np
from common import *
from meshlib import Model
import rocks, life, things

def rock_ao(m):
    m.bake_ao(0.45, rays=12)
    return m

def builders():
    B = {}
    for n in rocks.ROCKS:
        B[n] = (lambda n: lambda l: rock_ao(rocks.rock(n, l)))(n)
    for n in rocks.ARCHES:
        B[n] = (lambda n: lambda l: rock_ao(rocks.arch(n, l)[0]))(n)
    for n, f in life.LIFE.items():
        if n.startswith('kelp') or n in ('seagrass', 'urchin'):
            B[n] = f
        else:
            B[n] = (lambda f: lambda l: (lambda m: (m.bake_ao(0.55, rays=12), m)[1])(f(l)))(f)
    B.update(things.THINGS)
    return B

def build(only=None):
    B = builders()
    os.makedirs(os.path.join(CACHE, 'props'), exist_ok=True)
    for n, f in B.items():
        path = os.path.join(CACHE, 'props', n + '.pkl')
        if only is not None and n not in only and os.path.exists(path):
            continue
        a = f(0); b = f(1)
        pickle.dump((a.merged(), b.merged()), open(path, 'wb'))
        print(n, a.tris(), b.tris(), flush=True)
    g = GLB()
    info = {}
    for n in B:
        a, b = pickle.load(open(os.path.join(CACHE, 'props', n + '.pkl'), 'rb'))
        g.add(n, a); g.add(n + '_lod1', b)
        V = np.concatenate([p['P'] for p in a])
        info[n] = dict(tris=sum(len(p['F']) for p in a), lod1=sum(len(p['F']) for p in b), lo=V.min(0).round(2).tolist(), hi=V.max(0).round(2).tolist(),
                       mats=sorted({p['mat'] for p in a}))
    g.save(os.path.join(OUT, 'props.glb'))
    json.dump(info, open(os.path.join(CACHE, 'props_info.json'), 'w'), indent=1)
    print('props.glb', os.path.getsize(os.path.join(OUT, 'props.glb')) / 1e6, 'MB')

if __name__ == '__main__':
    import sys
    build(sys.argv[1:] or None)
