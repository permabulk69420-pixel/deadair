"""look.py build/items.pkl out.png NODEPREFIX[:az:el:dist:dark] ...  -> contact sheet of single objects."""
import sys, math, pickle, os
import numpy as np
import bpy
import bl
from bl import B
from preview import material, flat_mat
pk, out = sys.argv[1], sys.argv[2]
G = pickle.load(open(pk, 'rb'))
tiles = []
for spec in sys.argv[3:]:
    parts = spec.split(':'); pre, az, el, dk, zoom = parts + ['30', '25', '0', '1'][len(parts) - 1:]
    az, el, dk, zoom = float(az), float(el), int(dk), float(zoom)
    sc = bl.reset()
    mats = {}; pts = []
    for (node, mat), d in G['data'].items():
        if not any(node.startswith(p) for p in pre.split('+')): continue
        if mat not in mats: mats[mat] = material(mat, 'lit', 1.0)
        M = G['nodes'][node]['world']
        bl.mesh_object(node + mat, d['P'], d['UV'], None, d['N'], mats[mat], M, d['C'])
        pts.append(d['P'] @ M[:3, :3].T + M[:3, 3])
    for node, mesh_node, M in G.get('instances', []):
        if pre != 'RING': continue
        for (n, mat), d in G['data'].items():
            if n != mesh_node: continue
            bl.mesh_object(node + mat, d['P'], d['UV'], None, d['N'], mats.setdefault(mat, material(mat, 'lit', 1.0)), M, d['C'])
            pts.append(d['P'] @ M[:3, :3].T + M[:3, 3])
    P = np.concatenate(pts); c = (P.max(0) + P.min(0)) / 2; rad = np.linalg.norm(P - c, axis=1).max()
    w = sc.world.node_tree.nodes['Background']
    w.inputs['Color'].default_value = (0.012, 0.05, 0.07, 1) if dk else (0.2, 0.42, 0.5, 1)
    for i, (dirn, e, col) in enumerate((((-0.5, 0.8, 0.5), 3.0, (1, 0.97, 0.9)), ((0.8, -0.2, -0.3), 1.2, (0.4, 0.7, 1.0)), ((0.3, 0.2, 0.9), 0.8, (1, 1, 1)))):
        l = bpy.data.lights.new('s%d' % i, 'SUN'); l.energy = e * (0.35 if dk else 1); l.color = col; l.angle = 0.3
        o = bpy.data.objects.new('s%d' % i, l); sc.collection.objects.link(o)
        o.rotation_euler = B(-np.array(dirn)).to_track_quat('-Z', 'Y').to_euler()
    cam = bpy.data.cameras.new('c'); co = bpy.data.objects.new('c', cam); sc.collection.objects.link(co); sc.camera = co
    a, e = math.radians(az), math.radians(el)
    d = np.array((math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e)))
    cam.angle = math.radians(35); dist = rad / math.sin(cam.angle / 2) * zoom
    co.location = B(c + d * dist); co.rotation_euler = B(-d).to_track_quat('-Z', 'Y').to_euler()
    cam.clip_start = dist * 0.01; cam.clip_end = dist * 10
    sc.view_settings.view_transform = 'Standard'
    sc.cycles.samples = 12; sc.cycles.use_denoising = True; sc.cycles.max_bounces = 3
    sc.render.resolution_x = sc.render.resolution_y = 500
    sc.render.filepath = os.path.abspath('previews/_tile%d.png' % len(tiles)); bpy.ops.render.render(write_still=True)
    tiles.append(sc.render.filepath)
from PIL import Image
n = len(tiles); c = min(n, 3); r = math.ceil(n / c); sheet = Image.new('RGB', (c * 500, r * 500))
for i, t in enumerate(tiles):
    sheet.paste(Image.open(t).convert('RGB'), ((i % c) * 500, (i // c) * 500))
sheet.save(out, quality=92)
