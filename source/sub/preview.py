"""Renders from the eye. `preview.py lit NAME..` = Cycles real lights + stand-in water; `preview.py lm NAME..` = albedo x baked lightmap."""
import os, sys, math, time, pickle, json
import numpy as np
import bpy
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import bl
from bl import B, TEX, mesh_object, image

def material(mat, mode, scale, mv=False):
    m = bpy.data.materials.new(mat + mode); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    def tex(path, colour, uv='UVMap'):
        t = nt.nodes.new('ShaderNodeTexImage'); t.image = image(path, colour)
        u = nt.nodes.new('ShaderNodeUVMap'); u.uv_map = uv
        nt.links.new(u.outputs['UV'], t.inputs['Vector'])
        return t
    alb = tex(f'{TEX}/{mat}_albedo.png', True)
    col = nt.nodes.new('ShaderNodeAttribute'); col.attribute_name = 'col'
    sepc = nt.nodes.new('ShaderNodeSeparateColor'); nt.links.new(col.outputs['Color'], sepc.inputs['Color'])
    def math_(op, a, b_):
        n = nt.nodes.new('ShaderNodeMath'); n.operation = op
        for i, v in enumerate((a, b_)):
            if isinstance(v, (int, float)): n.inputs[i].default_value = v
            else: nt.links.new(v, n.inputs[i])
        return n.outputs[0]
    def vec(op, a, b_):
        n = nt.nodes.new('ShaderNodeVectorMath'); n.operation = op
        if op == 'SCALE':
            nt.links.new(a, n.inputs[0])
            if isinstance(b_, (int, float)): n.inputs['Scale'].default_value = b_
            else: nt.links.new(b_, n.inputs['Scale'])
        else:
            for i, v in enumerate((a, b_)):
                if isinstance(v, tuple): n.inputs[i].default_value = v
                else: nt.links.new(v, n.inputs[i])
        return n.outputs[0]
    ao = math_('ADD', math_('MULTIPLY', sepc.outputs[0], 0.55), 0.45)
    base = vec('SCALE', alb.outputs['Color'], ao)
    # edge wear lightens
    wear = math_('MULTIPLY', sepc.outputs[1], 0.45)
    mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'
    nt.links.new(wear, mx.inputs['Factor']); nt.links.new(base, mx.inputs['A']); mx.inputs['B'].default_value = (0.25, 0.22, 0.18, 1)
    base = mx.outputs['Result']
    emis = col.outputs['Alpha']
    if mode == 'lm' and not mv:
        lm = tex(f'{TEX}/sub_lightmap.png', False, 'LM')
        s = nt.nodes.new('ShaderNodeSeparateColor'); nt.links.new(lm.outputs['Color'], s.inputs['Color'])
        total = None
        for ch, c_, k in (('Red', (1.0, 0.68, 0.40), 1.0), ('Green', (0.27, 0.60, 0.45), 1.0), ('Blue', (0.45, 0.82, 1.0), float(os.environ.get('DAY', 1.0)))):
            sq = math_('MULTIPLY', s.outputs[ch], s.outputs[ch])
            cv = nt.nodes.new('ShaderNodeCombineXYZ'); cv.inputs[0].default_value = c_[0] * k; cv.inputs[1].default_value = c_[1] * k; cv.inputs[2].default_value = c_[2] * k
            v = vec('SCALE', cv.outputs[0], sq)
            total = v if total is None else vec('ADD', total, v)
        c = vec('MULTIPLY', vec('SCALE', total, scale), base)
        c = vec('ADD', c, vec('SCALE', alb.outputs['Color'], math_('MULTIPLY', emis, 2.0)))
        em = nt.nodes.new('ShaderNodeEmission'); nt.links.new(c, em.inputs['Color'])
        final = em.outputs[0]
    else:
        orm = tex(f'{TEX}/{mat}_orm.png', False)
        sep = nt.nodes.new('ShaderNodeSeparateColor'); nt.links.new(orm.outputs['Color'], sep.inputs['Color'])
        nrm = tex(f'{TEX}/{mat}_normal.png', False)
        nm = nt.nodes.new('ShaderNodeNormalMap'); nm.uv_map = 'UVMap'; nm.inputs['Strength'].default_value = 0.8
        nt.links.new(nrm.outputs['Color'], nm.inputs['Color'])
        bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
        nt.links.new(base, bsdf.inputs['Base Color'])
        nt.links.new(sep.outputs['Green'], bsdf.inputs['Roughness'])
        nt.links.new(sep.outputs['Blue'], bsdf.inputs['Metallic'])
        nt.links.new(nm.outputs['Normal'], bsdf.inputs['Normal'])
        if mat == 'sub_alien':
            bsdf.inputs['Emission Color'].default_value = (0.35, 0.85, 1.0, 1)
            nt.links.new(math_('MULTIPLY', emis, 1.4), bsdf.inputs['Emission Strength'])
        else:
            nt.links.new(alb.outputs['Color'], bsdf.inputs['Emission Color'])
            nt.links.new(math_('MULTIPLY', emis, 5.0), bsdf.inputs['Emission Strength'])
        final = bsdf.outputs[0]
    nt.links.new(final, out.inputs['Surface'])
    return m

def flat_mat(name, colour, emit=0.0, rough=0.8):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*colour, 1); b.inputs['Roughness'].default_value = rough
    if emit:
        b.inputs['Emission Color'].default_value = (*colour, 1); b.inputs['Emission Strength'].default_value = emit
    return m

def water_world():
    w = bpy.context.scene.world; nt = w.node_tree; nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputWorld'); bg = nt.nodes.new('ShaderNodeBackground')
    tc = nt.nodes.new('ShaderNodeTexCoord'); sep = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(tc.outputs['Generated'], sep.inputs[0])
    mr = nt.nodes.new('ShaderNodeMapRange'); mr.inputs['From Min'].default_value = -1; mr.inputs['From Max'].default_value = 1
    nt.links.new(sep.outputs['Z'], mr.inputs['Value'])
    ramp = nt.nodes.new('ShaderNodeValToRGB'); nt.links.new(mr.outputs[0], ramp.inputs[0])
    e = ramp.color_ramp.elements
    e[0].position = 0.0; e[0].color = (0.01, 0.06, 0.09, 1); e[1].position = 1.0; e[1].color = (0.75, 1.4, 1.5, 1)
    for p, c in ((0.42, (0.025, 0.17, 0.25, 1)), (0.56, (0.07, 0.36, 0.48, 1)), (0.75, (0.20, 0.65, 0.75, 1))):
        n = e.new(p); n.color = c
    nt.links.new(ramp.outputs[0], bg.inputs['Color']); nt.links.new(bg.outputs[0], out.inputs['Surface'])

def seabed():
    rng = np.random.default_rng(2)
    bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 30, -3.2))
    bpy.context.object.data.materials.append(flat_mat('sand', (0.22, 0.30, 0.22)))
    cols = [flat_mat('r%d' % i, c) for i, c in enumerate(((0.05, 0.1, 0.09), (0.35, 0.12, 0.09), (0.09, 0.2, 0.05), (0.3, 0.22, 0.08)))]
    for i in range(70):
        x, y = rng.uniform(-14, 14), rng.uniform(3, 30)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=rng.uniform(0.2, 1.1), location=(x, y, -3.1))
        o = bpy.context.object; o.scale = (1, 1, rng.uniform(0.4, 2.2)); o.data.materials.append(cols[i % 4])

def setup(mode):
    geo = pickle.load(open(os.path.join(HERE, 'build', 'geo.pkl'), 'rb'))
    sc = bl.reset()
    scale = 1.0
    if mode == 'lm':
        scale = json.load(open('/home/claude/deep/sub/sub_meta.json'))['lightmap']['scale']
    mats = {}
    for (node, mat), d in geo['data'].items():
        mv = node not in ('static', 'ext')
        key = (mat, mv and mode == 'lm')
        if key not in mats:
            mats[key] = material(mat, mode, scale, key[1])
        M = geo['nodes'][node]['world'] if mv else None
        mesh_object(f'{node}_{mat}', d['P'], d['UV'], None if mv else d['UV1'], d['N'], mats[key], M, d['C'])
    s = geo['screens']['scr_sonar']; I = s['tris']
    mesh_object('scr', s['verts'][I], s['uvs'][I], None, s['normals'][I], flat_mat('scr', (0.01, 0.12, 0.09), 1.0, 0.2), s['matrix'])
    water_world(); seabed()
    day = float(os.environ.get('DAY', 1.0))
    if day < 1:
        nt = sc.world.node_tree; bg = [n for n in nt.nodes if n.type == 'BACKGROUND'][0]; bg.inputs['Strength'].default_value = day * 0.6
    sun = bpy.data.lights.new('sun', 'SUN'); sun.energy = 2.2 * float(os.environ.get('DAY', 1.0)); sun.color = (0.7, 1.0, 1.0); sun.angle = 0.1
    so = bpy.data.objects.new('sun', sun); sc.collection.objects.link(so); so.rotation_euler = (math.radians(25), math.radians(15), 0)
    lamp = geo['points']['pt_cabin_lamp'][:3, 3]
    bl.point_light('lamp', lamp + np.array((0.02, -0.09, -0.01)), 6.0 if mode != 'lm' else 9.0, (1, 0.68, 0.4), 0.04)
    return geo

def views():
    V = {}
    eye = (0, 1.6, 0)
    def look(yaw, pitch):
        p = math.radians(pitch); a = math.radians(yaw)
        return np.array((math.sin(a) * math.cos(p), math.sin(p), -math.cos(a) * math.cos(p)))
    for n, yaw, pitch, fov in (('front', 0, -18, 95), ('l60', -60, -16, 90), ('r60', 60, -16, 90), ('l100', -100, -12, 90), ('r100', 100, -12, 90),
                               ('down', 0, -55, 95), ('up', 0, 52, 95), ('dash', 0, -42, 55), ('lh', -38, -48, 55), ('rh', 38, -48, 55),
                               ('pull', 24, 42, 60), ('back', 150, -5, 90), ('lpers', -103, 4, 50), ('rpers', 110, 10, 50)):
        V[n] = (eye, look(yaw, pitch), fov, (800, 800))
    def at(name, pos, tgt, fov=50):
        V[name] = (pos, np.array(tgt) - np.array(pos), fov, (800, 800))
    at('out', (2.6, 2.3, -3.4), (0, 0.8, -0.4), 55)
    at('arm', (0.1, 1.6, -0.2), (0.3, 0.6, -1.9), 70)
    return V

def render(names, mode, samples):
    setup(mode)
    sc = bpy.context.scene
    cam = bpy.data.cameras.new('c'); co = bpy.data.objects.new('c', cam); sc.collection.objects.link(co); sc.camera = co
    sc.view_settings.view_transform = 'Standard'
    sc.view_settings.exposure = 0.0
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 3
    sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = 0.05
    V = views()
    if names == ['all']:
        names = ['front', 'l60', 'r60', 'l100', 'r100', 'down', 'up', 'dash']
    for n in names:
        pos, d, fov, res = V[n]
        t = time.time()
        co.location = B(pos)
        co.rotation_euler = B(d).to_track_quat('-Z', 'Y').to_euler()
        cam.angle = math.radians(fov); cam.clip_start = 0.02
        res = tuple(int(os.environ.get('RES', res[0])) for _ in range(2))
        sc.render.resolution_x, sc.render.resolution_y = res
        sc.render.filepath = os.path.join(HERE, 'previews', n + '_' + mode + '.png')
        bpy.ops.render.render(write_still=True)
        print(n, '%.0fs' % (time.time() - t), flush=True)
    from PIL import Image, ImageDraw
    ims = [Image.open(os.path.join(HERE, 'previews', n + '_' + mode + '.png')).convert('RGB') for n in names]
    c = min(len(ims), 4 if len(ims) > 4 else 2); r = math.ceil(len(ims) / c); w = Image.new('RGB', (c * 500, r * 500))
    for i, (n, m) in enumerate(zip(names, ims)):
        m = m.resize((500, 500), Image.LANCZOS); ImageDraw.Draw(m).text((6, 4), n, fill=(255, 255, 0)); w.paste(m, ((i % c) * 500, (i // c) * 500))
    w.save(os.path.join(HERE, 'previews', 'sheet_' + mode + '.jpg'), quality=90)

if __name__ == '__main__':
    render(sys.argv[2:], sys.argv[1], int(os.environ.get('SPP', '14')))
