"""sub_meta.json"""
import json, pickle, math
import numpy as np
import bpy  # noqa
import build_sub as S

g = pickle.load(open('build/geo.pkl', 'rb'))
lm = json.load(open('build/lm.json')) if __import__('os').path.exists('build/lm.json') else dict(scale=1.0, normalise_gains={})
counts = json.load(open('build/counts.json'))
v = lambda p: [round(float(x), 4) for x in p]
nodes = {}
for name, n in g['nodes'].items():
    if name in ('static', 'ext'): continue
    M = n['world']
    nodes[name] = dict(position=v(M[:3, 3]), x_axis=v(M[:3, 0]), y_axis=v(M[:3, 1]), z_axis=v(M[:3, 2]), parent=n['parent'])
for name, M in g['points'].items():
    nodes[name] = dict(position=v(M[:3, 3]), x_axis=v(M[:3, 0]), y_axis=v(M[:3, 1]), z_axis=v(M[:3, 2]), parent=None)
P = np.concatenate([d['P'] for (n, m), d in g['data'].items() if n in ('static', 'ext')])
centre = np.array((0, 0.95, -0.45))
rad = float(np.linalg.norm(P - centre, axis=1).max())
eye = np.array((0, 1.6, 0))
drive_a = S.DRIVE_HOME + S.GRIP_LOW
claw_w = S.CLAW_HOME + np.array((0, -0.090, 0))
meta = dict(
    space='SUB: origin on the cabin floor under the seat, eyes at (0,1.6,0), -Z forward, metres. Axes are each node\'s basis columns in SUB space at rest.',
    nodes=nodes,
    controls=dict(
        mv_drive=dict(home=v(S.DRIVE_HOME), travel=0.12, grip_radius=0.017, grip_half_height=0.06, note='translate only'),
        mv_drive_stalk=dict(pivot=v(S.DRIVE_PIVOT), rest_length=round(float(np.linalg.norm(drive_a - S.DRIVE_PIVOT)), 4),
                            attach_offset_from_grip=v(S.GRIP_LOW),
                            note='each frame: +Y towards (drive position + offset); scale Y by distance / rest_length'),
        mv_claw_master=dict(home=v(S.CLAW_HOME), box=0.35, note='translate and rotate freely'),
        mv_claw_links=dict(shoulder=v(S.CLAW_SHOULDER), link_length=S.CLAW_L, wrist_offset_from_grip=[0, -0.09, 0], elbow_pole=[1.0, -0.6, 0.2],
                           note='two-bone IK; mv_claw_link1 origin = shoulder, +Y to elbow; mv_claw_link2 origin = elbow, +Y to wrist'),
        mv_light_pull=dict(home=v(S.PULL_HOME), travel=0.10, axis=[0, -1, 0], grip='horizontal bar along X, radius 0.017, length 0.10'),
        mv_ping=dict(home=v(S.KNOB_HOME), travel=0.025, axis='local -Y', radius=0.035),
    ),
    gauges=dict(
        mv_needle_depth=dict(rotate='about local Z', zero='rest pose', degrees_per_unit=-270.0 / 400.0, max=400, unit='m', formula='rz_deg = -270 * clamp(depth,0,400)/400'),
        mv_needle_air=dict(rotate='about local Z', zero='rest pose', degrees_per_unit=-270.0 / 100.0, max=100, unit='%', formula='rz_deg = -270 * clamp(air,0,100)/100'),
    ),
    screen=dict(node='scr_sonar', centre=v(S.SPOS), normal=v(S.NRM), up=v(S.UP), diameter=0.202, uv='0..1, u right, v down'),
    arm=dict(shoulder=[0.62, 0.55, -1.15], upper=0.95, fore=0.85, limb_axis='local -Z', hinge_axis='local X',
             hierarchy='arm_upper > arm_fore > arm_wrist > claw_1..3',
             wrist_grab_point=[0, 0, -0.27], claw_open='rotate each claw about its local +X by 0 (closed) .. +0.7 rad (open)'),
    basket=dict(centre=[0, 0.30, -1.75], size=[0.70, 0.45], floor_y=0.275, rim_y=0.385),
    lamps=dict(pt_lamp_l=[-0.62, 2.15, -0.75], pt_lamp_r=[0.62, 2.15, -0.75], forward='local -Z (10 deg down)'),
    bubble=dict(centre=v(S.C), radius=S.R, azimuth_deg=[-S.AZ_SIDE, S.AZ_SIDE], elevation_deg=[round(S.EL_SILL, 1), S.EL_TOP],
                glass_uv='u = 0.5 + azimuth/360, v = 0.5 - elevation/180'),
    collision=dict(centre=v(centre), radius=round(rad, 2), note='hull, skids, basket, lamps and thrusters; not the arm'),
    lightmap=dict(file='textures/sub_lightmap.png', scale=lm['scale'], uv='UV2', channels=dict(R='cabin lamp', G='instrument glow', B='daylight through the bubble'),
                  decode='light_c = tex.c * tex.c * scale', normalise_gains=lm['normalise_gains'],
                  suggested_colours=dict(R=[1.0, 0.68, 0.40], G=[0.27, 0.60, 0.45], B=[0.45, 0.82, 1.0]),
                  exterior='static_ext_* share the atlas: R=G=0, B=sky visibility'),
    vertex_colour=dict(R='ambient occlusion', G='edge wear', B='random per part', A='emissive mask'),
    machine=dict(iris=dict(blades='iris_blade_1..9', rotate='about local +Y', closed_deg=0, open_deg=-42, note='at -42 the hole is about 17 m; blade tips reach 19.5 m radius'),
                 ring=dict(plane='XY, axis Z', radius=30.0, pieces='ring_seg_00..23 (two shared meshes)'),
                 rib=dict(origin='foot', height=18, leans='towards -Z'),
                 seeker=dict(forward='-Z', segments='seeker_head, seeker_seg_1..12 are all children of seeker (flat, not chained); each origin at its front joint',
                             joint_z=[round(float(g_), 3) for g_ in np.cumsum([0] + [1.22 - 0.035 * i for i in range(11)])])),
    items=dict(recorder='origin at body centre, 0.35 wide', piece='origin at centre, 0.4 long', ship_hull='origin on the waterline above the moon pool, bow -Z, keel at y -3.6',
               ship_cable='child of ship_hull at y -0.42, hangs 14 m down; scale Y to length'),
    triangles=counts['totals'],
)
json.dump(meta, open('/home/claude/deep/sub/sub_meta.json', 'w'), indent=1)
print('collision radius', rad)
