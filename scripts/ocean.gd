class_name Ocean
extends Node3D
## Puts the place together from its parts and only draws what's near.

const CHUNK := 40.0
const TERRAIN_LOD := 46.0
const TERRAIN_FAR := 112.0
const PROP_LOD := 26.0

## texture set, metallic, growth, roughness, emission colour, emission pulse
const LOOK := {
	"rock": [0.0, 0.45, 1.0, Vector3.ZERO, 0.0, 1.0], "reef": [0.0, 0.2, 1.0, Vector3.ZERO, 0.0, 1.2],
	"coral": [0.0, 0.0, 0.9, Vector3(0.05, 0.25, 0.35), 0.4, 1.9], "bone": [0.0, 0.35, 1.0, Vector3.ZERO, 0.0, 1.0],
	"sponge": [0.0, 0.0, 0.9, Vector3(0.12, 0.75, 0.95), 0.5, 1.5], "melt": [0.55, 0.0, 1.5, Vector3.ZERO, 0.0, 0.6],
	"rust": [0.35, 0.5, 1.0, Vector3.ZERO, 0.0, 1.0], "hull": [0.1, 0.6, 1.0, Vector3.ZERO, 0.0, 1.1],
	"wood": [0.0, 0.5, 1.0, Vector3.ZERO, 0.0, 1.0], "paint": [0.0, 0.35, 0.9, Vector3(5.5, 3.6, 0.7), 0.6, 1.2],
}

var bed: Seabed
var marks := {}
var urchins: Array[Node3D] = []
var buoy: Mesh = null
var _mats := {}
var _terrain := {}          ## Vector2i -> [near, far]
var _batches: Array = []    ## [MultiMeshInstance3D, centre, radius, near?]
var _schools: Array = []
var _follow: Node3D
var _surface: MeshInstance3D
var _t := 0.0


func build() -> void:
	bed = Seabed.open()
	_sky()
	_load_terrain()
	_load_wreck()
	_load_props()
	_snow()
	_fish()


func tex(n: String) -> Texture2D:
	var p := "res://textures/%s.png" % n
	return load(p) if ResourceLoader.exists(p) else null


## Material by texture-set name, e.g. coral_pink, hull_red. The family decides how it behaves.
func thing(kind: String) -> ShaderMaterial:
	var name_ := kind.to_lower()
	if _mats.has(name_):
		return _mats[name_]
	var set_ := name_ if ResourceLoader.exists("res://textures/%s_albedo.png" % name_) else "rock"
	var family := set_.get_slice("_", 0)
	var l: Array = LOOK.get(family, LOOK["rock"])
	var m := ShaderMaterial.new()
	m.shader = load("res://shaders/thing.gdshader")
	for s in ["albedo", "normal", "orm"]:
		m.set_shader_parameter(s + "_tex", tex("%s_%s" % [set_, s]))
	m.set_shader_parameter(&"caustics", tex("caustics"))
	m.set_shader_parameter(&"metallic", l[0])
	m.set_shader_parameter(&"growth_amt", l[1])
	m.set_shader_parameter(&"rough_mul", l[2])
	m.set_shader_parameter(&"emit", l[3])
	m.set_shader_parameter(&"emit_pulse", l[4])
	m.set_shader_parameter(&"vivid", l[5])
	if family == "rock" or family == "reef":
		m.set_shader_parameter(&"world_uv", 0.30)
	if family == "melt":
		m.set_shader_parameter(&"tint", Vector3(0.22, 0.23, 0.27))
	_mats[name_] = m
	return m


func blinker() -> ShaderMaterial:
	var m := thing("paint_yellow").duplicate() as ShaderMaterial
	m.set_shader_parameter(&"emit", Vector3(9.0, 5.5, 0.9))
	m.set_shader_parameter(&"emit_pulse", 1.0)
	return m


func frond(bend: float) -> ShaderMaterial:
	var k := "frond%.2f" % bend
	if not _mats.has(k):
		var m := ShaderMaterial.new()
		m.shader = load("res://shaders/frond.gdshader")
		m.set_shader_parameter(&"albedo_tex", tex("plant_albedo"))
		m.set_shader_parameter(&"bend", bend)
		_mats[k] = m
	return _mats[k]


func _mat_for(node: String, src: Material) -> ShaderMaterial:
	var label := src.resource_name if src else node
	if node.contains("kelp"):
		return frond(1.0)
	if node.contains("grass") or label.contains("plant"):
		return frond(0.12)
	return thing(label if label != "" else node)


func dress(mi: MeshInstance3D) -> void:
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	for i in mi.mesh.get_surface_count():
		mi.set_surface_override_material(i, _mat_for(mi.name, mi.mesh.surface_get_material(i)))


func _open(path: String) -> Node3D:
	if not ResourceLoader.exists(path):
		push_error("missing " + path)
		return Node3D.new()
	return (load(path) as PackedScene).instantiate() as Node3D


func _sky() -> void:
	_follow = Node3D.new()
	add_child(_follow)
	var ball := SphereMesh.new()
	ball.radius = 180.0
	ball.height = 360.0
	ball.radial_segments = 32
	ball.rings = 16
	ball.flip_faces = true
	var m := ShaderMaterial.new()
	m.shader = load("res://shaders/open_water.gdshader")
	m.render_priority = -100
	var mi := MeshInstance3D.new()
	mi.mesh = ball
	mi.material_override = m
	mi.extra_cull_margin = 400.0
	_follow.add_child(mi)
	var pl := PlaneMesh.new()
	pl.size = Vector2(320, 320)
	pl.subdivide_depth = 0
	_surface = MeshInstance3D.new()
	_surface.mesh = pl
	var sm := ShaderMaterial.new()
	sm.shader = load("res://shaders/surface.gdshader")
	sm.render_priority = -50
	_surface.material_override = sm
	add_child(_surface)


func _load_terrain() -> void:
	var root := _open("res://world/terrain.glb")
	add_child(root)
	var m := ShaderMaterial.new()
	m.shader = load("res://shaders/ground.gdshader")
	m.set_shader_parameter(&"sand_a", tex("sand_albedo"))
	m.set_shader_parameter(&"sand_n", tex("sand_normal"))
	m.set_shader_parameter(&"rock_a", tex("rock_albedo"))
	m.set_shader_parameter(&"rock_n", tex("rock_normal"))
	m.set_shader_parameter(&"reef_a", tex("reef_albedo"))
	m.set_shader_parameter(&"caustics", tex("caustics"))
	for mi: MeshInstance3D in root.find_children("terrain_*", "MeshInstance3D", true, false):
		var bits := String(mi.name).split("_")
		var k := Vector2i(int(bits[1]), int(bits[2]))
		mi.material_override = m
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		if not _terrain.has(k):
			_terrain[k] = [null, null, Vector3.ZERO]
		var far := String(mi.name).ends_with("lod1")
		_terrain[k][1 if far else 0] = mi
		if not far:
			_terrain[k][2] = mi.global_transform * mi.mesh.get_aabb().get_center()


func _load_wreck() -> void:
	var root := _open("res://world/wreck.glb")
	add_child(root)
	for mi: MeshInstance3D in root.find_children("*", "MeshInstance3D", true, false):
		dress(mi)
		mi.visibility_range_end = 95.0
	for n in root.find_children("pt_*", "Node3D", true, false):
		marks[String(n.name)] = (n as Node3D).global_position


## Copies are drawn in batches by neighbourhood, so whole patches can be skipped.
func _load_props() -> void:
	var root := _open("res://world/props.glb")
	var meshes := {}
	for mi: MeshInstance3D in root.find_children("*", "MeshInstance3D", true, false):
		meshes[String(mi.name)] = mi
	if not FileAccess.file_exists("res://world/placement.json"):
		return
	if meshes.has("buoy"):
		buoy = (meshes["buoy"] as MeshInstance3D).mesh.duplicate()
	var d: Variant = JSON.parse_string(FileAccess.get_file_as_string("res://world/placement.json"))
	if not d is Dictionary:
		return
	var mk: Variant = d.get("marks", {})
	if mk is Dictionary:
		for k in mk:
			marks[k] = mk[k]
	var places: Dictionary = d.get("props", d)
	for prop: String in places:
		if prop == "marks" or not meshes.has(prop) or not places[prop] is Array:
			continue
		var groups := {}
		for e: Array in places[prop]:
			var b := Basis(Quaternion(e[3], e[4], e[5], e[6]).normalized()).scaled(Vector3.ONE * float(e[7]))
			var t := Transform3D(b, Vector3(e[0], e[1], e[2]))
			if prop == "urchin":
				_urchin(meshes[prop], t)
				continue
			var k := Vector2i(floori(t.origin.x / CHUNK), floori(t.origin.z / CHUNK))
			if not groups.has(k):
				groups[k] = []
			groups[k].append(t)
		for k in groups:
			for lod in 2:
				var src: MeshInstance3D = meshes.get(prop + ("_lod1" if lod else ""), null)
				if src == null:
					if lod == 1:
						continue
					src = meshes[prop]
				_batch(prop, src, groups[k], lod, meshes.has(prop + "_lod1"))
	root.free()


func _batch(prop: String, src: MeshInstance3D, ts: Array, lod: int, has_far: bool) -> void:
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.mesh = src.mesh
	mm.instance_count = ts.size()
	var c := Vector3.ZERO
	for t: Transform3D in ts:
		c += t.origin
	c /= ts.size()
	var r := 0.0
	for i in ts.size():
		mm.set_instance_transform(i, Transform3D(ts[i].basis, ts[i].origin - c))
		r = maxf(r, ts[i].origin.distance_to(c) + src.mesh.get_aabb().size.length() * ts[i].basis.x.length() * 0.6)
	var mi := MultiMeshInstance3D.new()
	mi.multimesh = mm
	mi.position = c
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	if src.mesh.get_surface_count() == 1:
		mi.material_override = _mat_for(prop, src.mesh.surface_get_material(0))
	else:
		for i in src.mesh.get_surface_count():
			src.mesh.surface_set_material(i, _mat_for(prop, src.mesh.surface_get_material(i)) if not src.mesh.surface_get_material(i) is ShaderMaterial else src.mesh.surface_get_material(i))
	add_child(mi)
	_batches.append([mi, c, r, lod, has_far, 85.0 if src.mesh.get_aabb().size.length() > 5.0 else 48.0])


func _urchin(src: MeshInstance3D, t: Transform3D) -> void:
	var mi := MeshInstance3D.new()
	mi.mesh = src.mesh
	mi.name = "urchin%d" % urchins.size()
	for i in mi.mesh.get_surface_count():
		var m := thing("coral").duplicate() as ShaderMaterial
		m.set_shader_parameter(&"emit", Vector3(0.55, 1.9, 2.6))
		m.set_shader_parameter(&"emit_pulse", 0.55)
		mi.set_surface_override_material(i, m)
	mi.set_meta(&"size", 0.22)
	add_child(mi)
	mi.global_transform = t
	mi.visibility_range_end = 60.0
	urchins.append(mi)


func _snow() -> void:
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	var q := QuadMesh.new()
	q.size = Vector2(2, 2)
	mm.mesh = q
	mm.instance_count = 900
	var rng := RandomNumberGenerator.new()
	rng.seed = 3
	for i in 900:
		mm.set_instance_transform(i, Transform3D(Basis.IDENTITY, Vector3(rng.randf(), rng.randf(), rng.randf()) * 22.0))
	var mi := MultiMeshInstance3D.new()
	mi.multimesh = mm
	var m := ShaderMaterial.new()
	m.shader = load("res://shaders/snow.gdshader")
	mi.material_override = m
	mi.custom_aabb = AABB(Vector3(-9999, -9999, -9999), Vector3(19998, 19998, 19998))
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(mi)


## A small plain fish, nose along +Z, half a metre of body per unit.
static func fish_mesh() -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var prof := [[0.50, 0.0, 0.0], [0.42, 0.055, 0.035], [0.25, 0.115, 0.062], [0.05, 0.135, 0.066], [-0.18, 0.090, 0.042], [-0.34, 0.032, 0.014]]
	var n := 8
	for p in prof:
		for i in n:
			var a := TAU * i / n
			st.add_vertex(Vector3(cos(a) * p[2], sin(a) * p[1], p[0]))
	for r in prof.size() - 1:
		for i in n:
			var a := r * n + i
			var b := r * n + (i + 1) % n
			for v in [a, b, a + n, b, b + n, a + n]:
				st.add_index(v)
	var base := prof.size() * n
	for v in [Vector3(0, 0.02, -0.32), Vector3(0, 0.15, -0.52), Vector3(0, 0.0, -0.44), Vector3(0, -0.15, -0.52), Vector3(0, -0.02, -0.32),
			Vector3(0, 0.12, 0.14), Vector3(0, 0.21, -0.02), Vector3(0, 0.10, -0.16)]:
		st.add_vertex(v)
	for v in [0, 1, 2, 0, 2, 4, 4, 2, 3, 5, 6, 7]:
		st.add_index(base + v)
	st.generate_normals()
	return st.commit()


func _animal(file: String, node: String) -> Mesh:
	var p := "res://world/%s.glb" % file
	if not ResourceLoader.exists(p):
		return null
	var r := (load(p) as PackedScene).instantiate()
	var mi := r.find_child(node, true, false) as MeshInstance3D
	var m: Mesh = mi.mesh if mi else null
	r.free()
	return m


## Slow animals that go round and round: how = 0 manta, 1 turtle, 2 jelly, 3 squid.
func drift(file: String, node: String, how: int, centre: Vector3, spread: Vector3, count: int, size: Vector2, look := {}) -> void:
	var mesh := _animal(file, node)
	if mesh == null:
		return
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_custom_data = true
	mm.mesh = mesh
	mm.instance_count = count
	var rng := RandomNumberGenerator.new()
	rng.seed = hash(centre) + how
	for i in count:
		mm.set_instance_transform(i, Transform3D(Basis.IDENTITY.scaled(Vector3.ONE * rng.randf_range(size.x, size.y)), Vector3.ZERO))
		mm.set_instance_custom_data(i, Color(rng.randf(), rng.randf(), rng.randf(), rng.randf()))
	var mi := MultiMeshInstance3D.new()
	mi.multimesh = mm
	var m := ShaderMaterial.new()
	m.shader = load("res://shaders/%s.gdshader" % ("jelly" if how == 2 else "life"))
	m.set_shader_parameter(&"centre", centre)
	m.set_shader_parameter(&"spread", spread)
	m.set_shader_parameter(&"how", how)
	for k in look:
		m.set_shader_parameter(k, look[k])
	mi.material_override = m
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mi.custom_aabb = AABB(centre - spread * 1.6 - Vector3.ONE * 6.0, spread * 3.2 + Vector3.ONE * 12.0)
	add_child(mi)
	_schools.append([mi, centre, maxf(spread.x, spread.z)])


func school(centre: Vector3, count: int, size: float, look: Dictionary) -> MultiMeshInstance3D:
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_custom_data = true
	var kind: String = look.get("mesh", "fish_a")
	var fm := _animal(kind, kind)
	mm.mesh = fm if fm else fish_mesh()
	mm.instance_count = count
	var rng := RandomNumberGenerator.new()
	rng.seed = hash(centre)
	for i in count:
		mm.set_instance_transform(i, Transform3D(Basis.IDENTITY.scaled(Vector3.ONE * size), Vector3.ZERO))
		mm.set_instance_custom_data(i, Color(rng.randf(), rng.randf(), rng.randf(), rng.randf()))
	var mi := MultiMeshInstance3D.new()
	mi.multimesh = mm
	var m := ShaderMaterial.new()
	m.shader = load("res://shaders/fish.gdshader")
	m.set_shader_parameter(&"centre", centre)
	for k in look:
		if k != "mesh":
			m.set_shader_parameter(k, look[k])
	mi.material_override = m
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mi.custom_aabb = AABB(centre - Vector3.ONE * 40.0, Vector3.ONE * 80.0)
	add_child(mi)
	_schools.append([mi, centre, 15.0])
	return mi


func _fish() -> void:
	var silver := {"spread": Vector3(6, 2.6, 6), "roam": 15.0, "pace": 0.012, "stripe_amt": 0.0}
	var gold := {"mesh": "fish_b", "spread": Vector3(3.2, 1.6, 3.2), "roam": 7.0, "pace": 0.016, "back": Vector3(0.55, 0.30, 0.03), "flank": Vector3(1.0, 0.72, 0.12), "stripe": Vector3(0.1, 0.2, 0.6), "stripe_amt": 0.8}
	var blue := {"mesh": "fish_c", "spread": Vector3(4.5, 1.8, 4.5), "roam": 9.0, "pace": 0.014, "back": Vector3(0.02, 0.10, 0.55), "flank": Vector3(0.10, 0.45, 1.0), "stripe": Vector3(1.0, 0.85, 0.1), "stripe_amt": 0.7}
	var lantern := {"mesh": "fish_d", "spread": Vector3(5, 3, 5), "roam": 10.0, "pace": 0.008, "back": Vector3(0.02, 0.02, 0.03), "flank": Vector3(0.10, 0.12, 0.16), "stripe": Vector3(0.1, 0.8, 1.0), "stripe_amt": 1.0, "glow": 0.5}
	for e in [[Vector3(-8, 9, -34), 220, 0.34, silver], [Vector3(14, 5, -52), 70, 0.30, gold], [Vector3(-22, 5, -78), 90, 0.32, blue],
			[Vector3(18, 9, -108), 260, 0.30, silver], [Vector3(-10, 5, -128), 80, 0.34, gold], [Vector3(6, 6, -156), 110, 0.32, blue],
			[Vector3(-10, 10, -246), 60, 0.22, lantern], [Vector3(34, 9, -276), 50, 0.20, lantern]]:
		var p: Vector3 = e[0]
		var g := bed.ground(p.x, p.z)
		p.y = minf((g if g > -900.0 else -30.0) + p.y, -5.0)
		school(p, e[1], e[2], e[3])
	drift("manta", "manta", 0, Vector3(4, -15, -112), Vector3(26, 4, 20), 4, Vector2(0.8, 1.25))
	drift("turtle", "turtle", 1, Vector3(-3, -14, -48), Vector3(16, 4, 14), 3, Vector2(0.9, 1.2))
	drift("jelly", "jelly_a", 2, Vector3(6, -30, -190), Vector3(26, 22, 26), 34, Vector2(0.6, 1.7), {"glow": Vector3(0.35, 0.5, 1.1)})
	drift("jelly", "jelly_b", 2, Vector3(4, -92, -248), Vector3(38, 17, 34), 30, Vector2(0.6, 1.6), {"glow": Vector3(1.5, 0.30, 0.45)})
	drift("squid", "squid", 3, Vector3(20, -98, -262), Vector3(20, 7, 18), 7, Vector2(0.7, 1.2))


# --- every frame ---------------------------------------------------------------

func tick(dt: float, eye: Vector3) -> void:
	_t += dt
	_follow.global_position = eye
	_surface.visible = eye.y > -75.0
	_surface.global_position = Vector3(eye.x, 0.0, eye.z)
	var reach := lerpf(70.0, TERRAIN_FAR, clampf(1.0 + (eye.y + 60.0) / 60.0, 0.0, 1.0))
	for k in _terrain:
		var e: Array = _terrain[k]
		var d := Vector2(eye.x - e[2].x, eye.z - e[2].z).length()
		var near: MeshInstance3D = e[0]
		var far: MeshInstance3D = e[1]
		var show_near := d < TERRAIN_LOD or (far == null and d < reach)
		if near:
			near.visible = show_near
		if far:
			far.visible = not show_near and d < reach
	for b in _batches:
		var d: float = eye.distance_to(b[1]) - b[2]
		var near: bool = d < PROP_LOD
		b[0].visible = (d < b[5]) and (near if b[3] == 0 and b[4] else (not near if b[3] == 1 else true))
	for s in _schools:
		s[0].visible = eye.distance_to(s[1]) < 62.0 + s[2]
