"""Blender helpers. Godot (x,y,z) -> Blender (x,-z,y)."""
import numpy as np
import bpy
from mathutils import Vector

TEX = '/home/claude/deep/textures'
CM = np.array(((1, 0, 0), (0, 0, -1), (0, 1, 0)), float)

def B(p):
    return Vector((float(p[0]), float(-p[2]), float(p[1])))

def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'
    sc.render.threads_mode = 'FIXED'; sc.render.threads = 2
    w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
    w.node_tree.nodes['Background'].inputs['Color'].default_value = (0, 0, 0, 1)
    return sc

def mesh_object(name, P, UV=None, UV1=None, N=None, mat=None, M=None, C=None):
    """P: per-corner triangle soup, Godot space (node-local if M given)."""
    P = np.asarray(P, float)
    if M is not None:
        P = P @ M[:3, :3].T + M[:3, 3]
        if N is not None:
            N = N @ M[:3, :3].T
    P = P @ CM.T
    n = len(P)
    me = bpy.data.meshes.new(name)
    me.vertices.add(n); me.loops.add(n); me.polygons.add(n // 3)
    me.vertices.foreach_set('co', P.astype(np.float32).ravel())
    me.loops.foreach_set('vertex_index', np.arange(n, dtype=np.int32))
    me.polygons.foreach_set('loop_start', np.arange(0, n, 3, dtype=np.int32))
    for uvname, arr in (('UVMap', UV), ('LM', UV1)):
        if arr is None: continue
        layer = me.uv_layers.new(name=uvname)
        a = np.array(arr, np.float32); a[:, 1] = 1 - a[:, 1]
        layer.data.foreach_set('uv', a.ravel())
    me.update()
    if C is not None:
        at = me.attributes.new('col', 'FLOAT_COLOR', 'POINT')
        at.data.foreach_set('color', (np.asarray(C, np.float32) / 255.0).ravel())
    if N is not None:
        me.polygons.foreach_set('use_smooth', np.ones(n // 3, bool))
        me.normals_split_custom_set((np.asarray(N) @ CM.T).astype(np.float32).tolist())
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if mat is not None:
        me.materials.append(mat)
    return ob

def image(path, colour=True):
    img = bpy.data.images.load(path, check_existing=True)
    img.colorspace_settings.name = 'sRGB' if colour else 'Non-Color'
    return img

def point_light(name, pos, energy, colour=(1, 1, 1), radius=0.03):
    l = bpy.data.lights.new(name, 'POINT'); l.energy = energy; l.color = colour; l.shadow_soft_size = radius
    o = bpy.data.objects.new(name, l); o.location = B(pos)
    bpy.context.scene.collection.objects.link(o)
    return o
