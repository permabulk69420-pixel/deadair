extends SceneTree
# godot --path . -s shot.gd -- shots.json outdir [size]
const W := "/home/claude/deep/world/"
const T := "/home/claude/deep/textures/"
var mats := {}
var tcache := {}
var all: Array[ShaderMaterial] = []

func tex(n: String) -> Texture2D:
	if not tcache.has(n):
		var im := Image.load_from_file(T + n + ".png")
		im.generate_mipmaps()
		tcache[n] = ImageTexture.create_from_image(im)
	return tcache[n]

func material(n: String, terrain: bool) -> ShaderMaterial:
	var key := n + ("_t" if terrain else "")
	if mats.has(key):
		return mats[key]
	var m := ShaderMaterial.new()
	if terrain:
		m.shader = load("res://terrain.gdshader")
		for k in ["sand_a", "rock_a", "reef_a", "sand_n", "rock_n"]:
			var p: PackedStringArray = k.split("_")
			m.set_shader_parameter(k, tex(p[0] + ("_albedo" if p[1] == "a" else "_normal")))
	else:
		m.shader = load("res://prop.gdshader")
		var t: String = n if FileAccess.file_exists(T + n + "_albedo.png") else "rock"
		m.set_shader_parameter("alb", tex(t + "_albedo"))
		m.set_shader_parameter("nrm", tex(t + "_normal"))
		m.set_shader_parameter("grow_a", tex("reef_albedo"))
		m.set_shader_parameter("cut", 1.0 if n == "plant" else 0.0)
		m.set_shader_parameter("growth", 1.0 if n in ["rock", "rust", "hull_paint", "hull_red", "wood", "paint_white", "paint_red", "paint_blue", "paint_green", "bone"] else 0.0)
	m.set_shader_parameter("caus", tex("caustics"))
	mats[key] = m
	all.append(m)
	return m

func glb(path: String) -> Dictionary:
	var out := {}
	if not FileAccess.file_exists(path):
		return out
	var d := GLTFDocument.new()
	var s := GLTFState.new()
	if d.append_from_file(path, s) != OK:
		printerr("fail ", path)
		return out
	var root_node := d.generate_scene(s)
	var stack: Array = [root_node]
	while not stack.is_empty():
		var n: Node = stack.pop_back()
		stack.append_array(n.get_children())
		var mesh: Mesh = null
		if n is ImporterMeshInstance3D:
			mesh = n.mesh.get_mesh()
		elif n is MeshInstance3D:
			mesh = n.mesh
		if mesh:
			out[String(n.name)] = [mesh, (n as Node3D).transform]
	return out

var insts := []   # [node, lod0, lod1, pos, lod_dist, max_dist]
const SMALL := ["seagrass", "starfish", "anemone", "urchin"]

func put(world: Node3D, e: Array, xf: Transform3D, terrain := false) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	mi.mesh = e[0]
	for i in mi.mesh.get_surface_count():
		var sm: Material = mi.mesh.surface_get_material(i)
		mi.set_surface_override_material(i, material(sm.resource_name if sm else "rock", terrain))
	mi.transform = xf
	world.add_child(mi)
	return mi

func prop(world: Node3D, name: String, lod0: Array, lod1: Array, xf: Transform3D) -> void:
	var a := put(world, lod0, xf)
	var b := put(world, lod1, xf)
	var ab: AABB = lod0[0].get_aabb()
	var sz := ab.size.length() * xf.basis.get_scale().x
	var far := 1000.0
	var near := 30.0
	if sz < 1.8 or name in SMALL:
		far = 40.0; near = 16.0
	elif sz < 4.0:
		far = 55.0; near = 22.0
	elif sz > 14.0:
		near = 45.0
	insts.append([a, b, xf.origin + Vector3(0, ab.get_center().y * 0.5, 0), near, far])

func _initialize() -> void:
	_run.call_deferred()

func _run() -> void:
	var a := OS.get_cmdline_user_args()
	var shots: Array = JSON.parse_string(FileAccess.get_file_as_string(a[0]))
	var out := a[1]
	var size := int(a[2]) if a.size() > 2 else 800
	DirAccess.make_dir_recursive_absolute(out)
	var view := SubViewport.new()
	view.size = Vector2i(size, size)
	view.msaa_3d = Viewport.MSAA_2X
	view.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	root.add_child(view)
	var world := Node3D.new()
	view.add_child(world)
	var env := Environment.new()
	env.background_mode = Environment.BG_COLOR
	var we := WorldEnvironment.new()
	we.environment = env
	world.add_child(we)
	var terr := glb(W + "terrain.glb")
	var terr_i := []
	for n in terr:
		if not n.ends_with("_lod1"):
			terr_i.append([put(world, terr[n], terr[n][1], true)])
	var props := glb(W + "props.glb")
	if FileAccess.file_exists(W + "placement.json"):
		var pl: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(W + "placement.json"))
		for k in pl:
			if k == "marks" or not props.has(k):
				continue
			for e in pl[k]:
				var b := Basis(Quaternion(e[3], e[4], e[5], e[6]).normalized()).scaled_local(Vector3.ONE * e[7])
				prop(world, k, props[k], props[k + "_lod1"], Transform3D(b, Vector3(e[0], e[1], e[2])))
	var wr := glb(W + "wreck.glb")
	for n in wr:
		if not n.begins_with("pt_"):
			terr_i.append([put(world, wr[n], wr[n][1])])
	var cam := Camera3D.new()
	cam.fov = 85
	cam.near = 0.1
	cam.far = 400
	view.add_child(cam)
	cam.current = true
	var stats := []
	for s in shots:
		var pos := Vector3(s[1], s[2], s[3])
		var look := Vector3(s[4], s[5], s[6])
		cam.position = pos
		cam.look_at(look, Vector3.UP if absf((look - pos).normalized().y) < 0.99 else Vector3.FORWARD)
		var d := -cam.global_transform.basis.z
		var b := cam.global_transform.basis
		for m in all:
			m.set_shader_parameter("lamp_on", 1.0 if pos.y < -50.0 else 0.0)
			m.set_shader_parameter("lamp_a", pos + b * Vector3(-0.62, 0.55, -0.75))
			m.set_shader_parameter("lamp_b", pos + b * Vector3(0.62, 0.55, -0.75))
			m.set_shader_parameter("lamp_dir", (d + Vector3(0, -0.12, 0)).normalized())
		var y := pos.y
		var dd := maxf(-y, 0.0)
		var wc := Vector3(0.02, 0.23, 0.30) * Vector3(exp(-0.055 * dd), exp(-0.026 * dd), exp(-0.02 * dd)) + Vector3(0.0006, 0.0022, 0.0042)
		wc = Vector3(wc.x * (1.0 + wc.x * 0.12) / (1.0 + wc.x * 0.55), wc.y * (1.0 + wc.y * 0.12) / (1.0 + wc.y * 0.55), wc.z * (1.0 + wc.z * 0.12) / (1.0 + wc.z * 0.55))
		env.background_color = Color(wc.x, wc.y, wc.z).linear_to_srgb()
		var vis := lerpf(72.0, 45.0, smoothstep(30.0, 100.0, -pos.y))
		for it in insts:
			var dist: float = pos.distance_to(it[2])
			var on: bool = dist < minf(it[4], vis)
			it[0].visible = on and dist < it[3]
			it[1].visible = on and dist >= it[3]
		for c in terr_i:
			var bb: AABB = c[0].transform * c[0].mesh.get_aabb()
			var q := pos.clamp(bb.position, bb.end)
			var dist: float = pos.distance_to(q)
			c[0].visible = dist < vis
		for i in 3:
			await process_frame
		await RenderingServer.frame_post_draw
		view.get_texture().get_image().save_png(out + "/" + str(s[0]) + ".png")
		stats.append([s[0], RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_PRIMITIVES_IN_FRAME), RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME)])
	print("STATS ", JSON.stringify(stats))
	quit()
