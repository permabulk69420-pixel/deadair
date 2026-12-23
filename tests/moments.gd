extends "res://tests/test_dive.gd"
## Jumps to a moment of the dive and photographs it. -- --sim --out=/tmp/m --px=800 --m=whale,bones,wreck,hole,seek
var view: SubViewport
var out := "/tmp/m"
var px := 800
var want: Array = []


func _initialize() -> void:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			out = a.get_slice("=", 1)
		elif a.begins_with("--px="):
			px = int(a.get_slice("=", 1))
		elif a.begins_with("--m="):
			want = Array(a.get_slice("=", 1).split(","))
	DirAccess.make_dir_recursive_absolute(out)
	view = SubViewport.new()
	view.size = Vector2i(px, px)
	view.msaa_3d = Viewport.MSAA_4X
	view.render_target_update_mode = SubViewport.UPDATE_DISABLED
	root.add_child(view)
	g = (load("res://main.tscn") as PackedScene).instantiate()
	view.add_child(g)
	await process_frame
	await process_frame
	g.set_process(false)
	g.rig.set_process(false)
	g.rig.camera.fov = 95
	b = g.boat
	g.begin()
	for m in want:
		await call("m_" + m)
	quit()


func at(p: Vector3, yaw: float) -> void:
	b.place(p, -deg_to_rad(yaw))


func jump(beat: String) -> void:
	g.radio.hush()
	g.beat = g._index(beat) - 1
	g._next()


func shoot(n: String, yaw := 0.0, pitch := 0.0) -> void:
	g.rig.camera.basis = Basis(Vector3.UP, deg_to_rad(-yaw)) * Basis(Vector3.RIGHT, deg_to_rad(pitch))
	g.rig.fade_to(0.0)
	tick(DT)
	view.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	for i in 3:
		await process_frame
	await RenderingServer.frame_post_draw
	view.get_texture().get_image().save_png("%s/%s.png" % [out, n])
	view.render_target_update_mode = SubViewport.UPDATE_DISABLED
	print("shot ", n)


func m_whale() -> void:
	at(Vector3(-4, -23, -104), 0)
	jump("whale")
	tick(9.5)
	await shoot("whale_a", 25, 26)
	tick(4.0)
	await shoot("whale_b", 0, 38)


func m_bones() -> void:
	b.lights = true
	at(Vector3(-52, -111, -256), -118)
	jump("beacon")
	tick(1.0)
	await shoot("bones", 0, -10)


func m_wreck() -> void:
	b.lights = true
	at(Vector3(24, -107, -276), 0)
	jump("wreck")
	b.ping()
	tick(1.1)
	await shoot("ping", 0, -14)
	tick(1.6)
	at(Vector3(25.5, -112.6, -288.2), -20)
	tick(0.4)
	await shoot("recorder", 0, -8)


func m_hole() -> void:
	b.lights = true
	at(Vector3(21.5, -110.4, -279.0), 0)
	jump("hole")
	tick(0.8)
	await shoot("hole", 0, -34)
	await shoot("hole_l", -60, -40)
	await shoot("hole_r", 60, -40)
	print("piece ", b.global_transform.affine_inverse() * g._at("piece"))
	at(g._at("piece") + Vector3(0, 0.6, 4.6), 0)
	tick(0.8)
	await shoot("hole_near", 0, -22)
	at(Vector3(21.5, -113.4, -280.0), 0)
	tick(0.8)
	await shoot("hole_ll", -50, -50)
	g.rig.camera.fov = 40
	at(g._at("piece") + Vector3(0, 0.6, 4.6), 0)
	tick(0.8)
	await shoot("piece_zoom", 0, -26)
	g.rig.camera.fov = 12
	var pl: Vector3 = b.global_transform.affine_inverse() * g._at("piece") - Vector3(0, 1.6, 0)
	await shoot("piece_zoom2", rad_to_deg(atan2(pl.x, -pl.z)), rad_to_deg(atan2(pl.y, Vector2(pl.x, pl.z).length())))
	g.rig.camera.fov = 95


func m_seek() -> void:
	b.lights = false
	at(Vector3(22, -110, -283), 20)
	jump("wakes")
	g._dark = 1.0
	b.hold = true
	tick(12.0)
	await shoot("wakes", 0, 0)
	jump("seek")
	for i in 90:
		tick(0.4)
		var d: float = g.beasts._segs[0].global_position.distance_to(b.global_position) if not g.beasts._segs.is_empty() else 0.0
		if d < 13.0 and d > 0.0:
			break
	await shoot("seek_a", 0, 4)
	tick(2.0)
	await shoot("seek_b", 0, 4)


func m_cock() -> void:
	at(Vector3(0, -22, -60), 0)
	jump("drive")
	tick(1.0)
	await shoot("cock_down", 0, -42)
	await shoot("cock_left", -35, -30)
	await shoot("cock_right", 35, -30)
	await shoot("cock_back", 180, -10)


func m_pit() -> void:
	b.lights = false
	at(Vector3(-20, -120, -400), 0)
	jump("wakes")
	g.beasts._waking = true
	g._dark = 1.0
	b.hold = true
	tick(13.0)
	await shoot("pit", -18, -35)
	at(Vector3(-35, -135, -425), 0)
	tick(0.3)
	await shoot("pit_in", 0, -55)


func m_bones2() -> void:
	b.lights = true
	at(Vector3(-62, -113, -258), -140)
	jump("beacon")
	tick(1.0)
	await shoot("bones2", 0, -10)


func m_near() -> void:
	b.lights = false
	at(Vector3(22, -116.5, -285), 0)
	jump("dead")
	tick(9.0)
	await shoot("dead_9s", 0, 4)
	print("at ", b.global_position, b.yaw)
	tick(13.5)
	print("at ", b.global_position, b.yaw, g.id() if g.has_method("id") else "")
	await shoot("wakes_13s", 0, 4)
	jump("seek")
	var n := 0
	for i in 300:
		tick(0.2)
		var h: Vector3 = b.global_transform.affine_inverse() * g.beasts._segs[0].global_position
		if h.length() < [14.0, 7.6, 7.6, 7.6, 7.6, 0.0][n]:
			print(h, " t ", g.beat_t)
			await shoot("near_%d" % n, clampf(rad_to_deg(atan2(h.x, -h.z)), -60, 60) * 0.8, 4)
			n += 1
			tick(1.2)
			if n == 5:
				break
	print("passed at ", g.beat_t)


func m_start() -> void:
	at(Vector3(0, -10, 0), 0)
	jump("drive")
	tick(1.5)
	await shoot("start", 0, -6)
	await shoot("start_down", 0, -40)
	await shoot("start_up", 0, 45)
	await shoot("start_left", -60, 0)
	await shoot("start_right", 60, 0)
	await shoot("start_back", 180, 0)


func m_claw() -> void:
	at(g._v("urchin_hover", Vector3.ZERO), 0)
	var u: Vector3 = g._urchin_at()
	print("urchin in the sub: ", b.global_transform.affine_inverse() * u, " hover ", b.global_position)
	jump("claw")
	tick(1.5)
	await shoot("claw_hover", 0, -18)
	while id() != "stow":
		for i in 20:
			fly(g._urchin_at() + Vector3.UP * 0.2, 0.15, 2.1)
		local(0, Boat.DRIVE_AT)
		tick(0.7)
		reach(func() -> Vector3: return g._urchin_at(), 3.5, func() -> bool: return b.arm.held != null)
		if clock > 60.0:
			break
		if g.facts.has("took_urchin"):
			break
	print("picked from ", b.global_transform.affine_inverse() * u, " tip ", b.arm.tip)
	await shoot("claw_got", 0, -22)


func m_sonar() -> void:
	b.lights = true
	at(Vector3(10, -100, -245), 50)
	jump("bones")
	b.goal = g._at("beacon")
	b.ping()
	tick(1.7)
	await shoot("sonar_a", 0, -30)
	view.get_camera_3d()
	g.rig.camera.fov = 28
	await shoot("sonar_zoom", 0, -43)
	g.rig.camera.fov = 95


func m_icon() -> void:
	at(Vector3(-4, -23, -104), 0)
	jump("whale")
	for c in b.find_children("*", "MeshInstance3D", true, false):
		(c as MeshInstance3D).visible = false
	for h in g.rig.hands:
		h.visible = false
	tick(13.0)
	g.rig.camera.fov = 62
	await shoot("icon", 2, 32)
