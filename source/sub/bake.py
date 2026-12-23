"""Resumable Cycles bake of textures/sub_lightmap.png.  R = cabin lamp, G = instrument glow, B = daylight through the bubble.
Stored = sqrt(irradiance / scale).   usage: bake.py R|G|B|finish|all [--samples 64]"""
import os, sys, time, argparse, json, pickle, hashlib, math
import numpy as np
from scipy.ndimage import distance_transform_edt
import bpy
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import bl
from bl import B
import build_sub as S

BUILD = os.path.join(HERE, 'build')
OUT = '/home/claude/deep/textures/sub_lightmap.png'
RES = 2048
SCALE = 1.0
ALBEDO = dict(sub_paint=0.20, sub_white=0.6, sub_orange=0.3, sub_antifoul=0.1, sub_pad=0.10, sub_rubber=0.03, sub_dark=0.04,
              sub_steel=0.2, sub_brass=0.25, sub_decal=0.35, sub_alien=0.02)

def geo_load():
    g = pickle.load(open(os.path.join(BUILD, 'geo.pkl'), 'rb'))
    h = hashlib.md5()
    for k in sorted(g['data']):
        if k[0] in ('static', 'ext'):
            h.update(np.round(g['data'][k]['UV1'] * 4096).astype(np.int32).tobytes()); h.update(np.round(g['data'][k]['P'] * 1000).astype(np.int32).tobytes())
    return g, h.hexdigest()[:12]

def diffuse(name, img, v):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial'); d = nt.nodes.new('ShaderNodeBsdfDiffuse')
    d.inputs['Color'].default_value = (v, v, v, 1); nt.links.new(d.outputs[0], out.inputs['Surface'])
    t = nt.nodes.new('ShaderNodeTexImage'); t.image = img
    for n in nt.nodes: n.select = False
    t.select = True; nt.nodes.active = t
    return m

def scene_for(g):
    sc = bl.reset()
    img = bpy.data.images.new('lm', RES, RES, alpha=True, float_buffer=True)
    img.colorspace_settings.name = 'Non-Color'
    mats = {m: diffuse(m, img, v) for m, v in ALBEDO.items()}
    objs = {}
    for group in ('static', 'ext'):
        sel = [(m, d) for (n, m), d in g['data'].items() if n == group]
        for kind in ('solid', 'decal', 'emit'):
            P, N, UV, idx, used = [], [], [], [], []
            for m, d in sel:
                e = d['E'].reshape(-1, 3)[:, 0] > 0
                pick = (~e) & (m != 'sub_decal') if kind == 'solid' else ((~e) & (m == 'sub_decal') if kind == 'decal' else e)
                if not np.any(pick): continue
                c = np.repeat(pick, 3)
                P.append(d['P'][c]); N.append(d['N'][c]); UV.append(d['UV1'][c]); idx += [len(used)] * int(pick.sum()); used.append(m)
            if not P: continue
            ob = bl.mesh_object(group + '_' + kind, np.concatenate(P), UV1=np.concatenate(UV), N=np.concatenate(N))
            for m in used: ob.data.materials.append(mats[m])
            ob.data.polygons.foreach_set('material_index', np.array(idx, np.int32))
            ob.data.uv_layers['LM'].active = True; ob.data.uv_layers['LM'].active_render = True
            if kind != 'solid':
                ob.visible_shadow = False; ob.visible_diffuse = False
            objs[group, kind] = ob
    return sc, img, objs

def area(name, pos, direction, watts, size):
    l = bpy.data.lights.new(name, 'AREA'); l.energy = watts; l.shape = 'DISK'; l.size = size
    o = bpy.data.objects.new(name, l); o.location = B(pos); o.rotation_euler = B(direction).to_track_quat('-Z', 'Y').to_euler()
    bpy.context.scene.collection.objects.link(o)
    return o

def lights_lamp(g):
    p = g['points']['pt_cabin_lamp'][:3, 3]
    bl.point_light('lamp', p + np.array((0.01, -0.025, -0.005)), 7.0, (1, 1, 1), 0.035)
    # a little of it bounced off an unseen reading lamp by the clipboard, so the right side is not dead
    bl.point_light('reading', (0.52, 1.30, 0.16), 0.7, (1, 1, 1), 0.04)

def lights_instruments(g):
    M = S.DASH
    def w(p): return (M @ np.array((*p, 1.0)))[:3]
    n = M[:3, 2]
    area('scope', w((0, 0, 0.035)), n, 0.30, 0.19)
    for gx, gy in (S.G_DEPTH, S.G_AIR):
        area('gauge', w((gx, gy + 0.040, 0.040)), -M[:3, 1] * 0.8 - n * 0.6, 0.012, 0.03)
    for x, k in ((-0.180, 1.0), (-0.146, 0.7)):
        bl.point_light('pilot', w((x, -0.004, 0.022)), 0.004 * k, (1, 1, 1), 0.006)
    bl.point_light('knobglow', w((0, -0.159, 0.055)), 0.012, (1, 1, 1), 0.02)

def sky_dome():
    """Emissive shell exactly where the glass is: daylight only gets in that way."""
    azs = np.linspace(-S.AZ_SIDE, S.AZ_SIDE, 43); els = np.linspace(S.EL_SILL, S.EL_TOP, 21)
    P = []
    for j in range(20):
        for i in range(42):
            q = [S.sph(azs[i], els[j], 1.072), S.sph(azs[i + 1], els[j], 1.072), S.sph(azs[i + 1], els[j + 1], 1.072), S.sph(azs[i], els[j + 1], 1.072)]
            for t in ((0, 1, 2), (0, 2, 3)):
                tri = [q[k] for k in t]
                if np.dot(np.cross(tri[1] - tri[0], tri[2] - tri[0]), S.C - tri[0]) < 0: tri = tri[::-1]
                P += tri
    m = bpy.data.materials.new('sky'); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial'); em = nt.nodes.new('ShaderNodeEmission')
    ge = nt.nodes.new('ShaderNodeNewGeometry')
    dot = nt.nodes.new('ShaderNodeVectorMath'); dot.operation = 'DOT_PRODUCT'
    # emitter normals point in: light from above has a downward normal; front has a normal toward +z (blender -y)
    dot.inputs[1].default_value = tuple(B((0, -0.85, 0.52)))
    nt.links.new(ge.outputs['Normal'], dot.inputs[0])
    mr = nt.nodes.new('ShaderNodeMapRange'); mr.inputs['From Min'].default_value = -0.4; mr.inputs['From Max'].default_value = 1.0
    mr.inputs['To Min'].default_value = 0.25; mr.inputs['To Max'].default_value = 1.6
    nt.links.new(dot.outputs['Value'], mr.inputs['Value']); nt.links.new(mr.outputs[0], em.inputs['Strength'])
    nt.links.new(em.outputs[0], out.inputs['Surface'])
    return bl.mesh_object('skydome', np.array(P), mat=m)

def world_sky():
    w = bpy.context.scene.world; nt = w.node_tree; nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputWorld'); bg = nt.nodes.new('ShaderNodeBackground')
    tc = nt.nodes.new('ShaderNodeTexCoord'); sep = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(tc.outputs['Generated'], sep.inputs[0])
    mr = nt.nodes.new('ShaderNodeMapRange'); mr.inputs['From Min'].default_value = -1; mr.inputs['From Max'].default_value = 1
    mr.inputs['To Min'].default_value = 0.12; mr.inputs['To Max'].default_value = 1.3
    nt.links.new(sep.outputs['Z'], mr.inputs['Value']); nt.links.new(mr.outputs[0], bg.inputs['Strength'])
    bg.inputs['Color'].default_value = (1, 1, 1, 1); nt.links.new(bg.outputs[0], out.inputs['Surface'])

def select(objs):
    bpy.ops.object.select_all(action='DESELECT')

def read(img):
    a = np.empty(img.size[0] * img.size[1] * 4, np.float32)
    img.pixels.foreach_get(a)
    return a.reshape(img.size[1], img.size[0], 4)[::-1]      # top row first

def bake_one(sc, img, objs):
    for i, ob in enumerate(objs):
        bpy.ops.object.select_all(action='DESELECT')
        ob.select_set(True); bpy.context.view_layer.objects.active = ob
        bpy.ops.object.bake(type='DIFFUSE', pass_filter={'DIRECT', 'INDIRECT'}, margin=0, use_clear=(i == 0))
    return read(img).copy()

def dilate(rgb, mask, px):
    dist, (iy, ix) = distance_transform_edt(~mask, return_indices=True)
    out = rgb[iy, ix]
    out[dist > px] = 0
    return out

def denoise(rgb):
    """OpenImageDenoise through the compositor."""
    h, w = rgb.shape[:2]
    src = bpy.data.images.new('dn_in', w, h, alpha=True, float_buffer=True)
    src.colorspace_settings.name = 'Non-Color'
    a = np.ones((h, w, 4), np.float32); a[..., :3] = rgb[::-1]
    src.pixels.foreach_set(a.ravel()); src.update()
    sc = bpy.data.scenes.new('dn')
    sc.render.engine = 'CYCLES'; sc.cycles.samples = 1
    sc.render.resolution_x, sc.render.resolution_y = w, h
    cam = bpy.data.cameras.new('dc'); co = bpy.data.objects.new('dc', cam); sc.collection.objects.link(co); sc.camera = co
    tree = bpy.data.node_groups.new('dn', 'CompositorNodeTree')
    sc.compositing_node_group = tree
    tree.interface.new_socket(name='Image', in_out='OUTPUT', socket_type='NodeSocketColor')
    n_img = tree.nodes.new('CompositorNodeImage'); n_img.image = src
    n_dn = tree.nodes.new('CompositorNodeDenoise')
    n_out = tree.nodes.new('NodeGroupOutput')
    tree.links.new(n_img.outputs['Image'], n_dn.inputs['Image'])
    tree.links.new(n_dn.outputs['Image'], n_out.inputs['Image'])
    sc.render.image_settings.file_format = 'OPEN_EXR'
    sc.render.image_settings.color_depth = '32'
    path = os.path.join(BUILD, 'dn.exr')
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True, scene=sc.name)
    res = bpy.data.images.load(path)
    res.colorspace_settings.name = 'Non-Color'
    out = read(res)[..., :3].copy()
    bpy.data.images.remove(res); bpy.data.images.remove(src); bpy.data.scenes.remove(sc); bpy.data.node_groups.remove(tree)
    return out


def channel(ch, samples):
    g, h = geo_load()
    path = os.path.join(BUILD, f'raw_{ch}.npz')
    if os.path.exists(path):
        z = np.load(path)
        if str(z['hash']) == h and int(z['samples']) == samples:
            print(ch, 'up to date'); return
    t = time.time()
    sc, img, objs = scene_for(g)
    sc.cycles.samples = samples
    sc.cycles.max_bounces = 3; sc.cycles.diffuse_bounces = 2
    sc.cycles.sample_clamp_indirect = 4.0
    sc.render.bake.margin = 0
    inner = [o for (grp, k), o in objs.items() if grp == 'static']
    outer = [o for (grp, k), o in objs.items() if grp == 'ext']
    if ch in 'RG':
        for o in outer: o.hide_render = True
        (lights_lamp if ch == 'R' else lights_instruments)(g)
        raw = bake_one(sc, img, inner)
    else:
        for o in outer: o.hide_render = True
        dome = sky_dome()
        raw = bake_one(sc, img, inner)
        bpy.data.objects.remove(dome)
        for o in outer: o.hide_render = False
        world_sky()
        raw2 = bake_one(sc, img, outer)
        m2 = raw2[..., 3] > 0.5
        raw[m2] = raw2[m2]
        np.save(os.path.join(BUILD, 'extmask.npy'), m2)
    mask = raw[..., 3] > 0.5
    lum = raw[..., 0]
    np.savez(path, lum=lum.astype(np.float32), mask=mask, hash=h, samples=samples)
    print('baked %s %.0fs coverage %.2f p50 %.4f p99 %.3f max %.1f' % (ch, time.time() - t, mask.mean(),
          np.percentile(lum[mask], 50), np.percentile(lum[mask], 99), lum.max()), flush=True)

def finish():
    g, h = geo_load()
    from PIL import Image
    zs = {c: np.load(os.path.join(BUILD, f'raw_{c}.npz')) for c in 'RGB'}
    assert all(str(z['hash']) == h for z in zs.values()), 'stale bake'
    mask = zs['R']['mask'] | zs['G']['mask'] | zs['B']['mask']
    ext = np.load(os.path.join(BUILD, 'extmask.npy'))
    out = np.zeros((RES, RES, 3), np.float32); gains = {}
    for i, c in enumerate('RGB'):
        z = zs[c]; lum = z['lum'].copy(); own = z['mask']
        ref = own & ~ext
        p = float(np.percentile(lum[ref], dict(R=99.4, G=99.85, B=99.6)[c])); gains[c] = 1.0 / p
        lum *= gains[c]
        lum[~own] = 0
        t = time.time()
        rgb = np.repeat(np.minimum(lum, 1.5)[..., None], 3, axis=2)
        d = denoise(dilate(rgb, mask, 12))[..., 0]
        print('denoised %s %.0fs gain %.3f' % (c, time.time() - t, gains[c]), flush=True)
        if c in 'RG':
            d[ext] = 0
        out[..., i] = d
    out = dilate(out, mask, 8)
    enc = np.sqrt(np.clip(out / SCALE, 0, 1))
    Image.fromarray((enc * 255 + 0.5).astype(np.uint8), 'RGB').save(OUT)
    json.dump(dict(scale=SCALE, normalise_gains=gains), open(os.path.join(BUILD, 'lm.json'), 'w'))
    print('saved', OUT)

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('what'); ap.add_argument('--samples', type=int, default=64)
    a = ap.parse_args()
    if a.what == 'finish': finish()
    else: channel(a.what, a.samples)
