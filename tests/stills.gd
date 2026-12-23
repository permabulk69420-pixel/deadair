extends "res://tests/test_night.gd"
## Plays the real game up to a moment, then photographs it from the player's eyes.
## xvfb-run -a godot --path . --xr-mode off --rendering-method gl_compatibility --rendering-driver opengl3
##   -s tests/stills.gd -- --sim --no-save --out=/tmp/stills --moments=talk,dish,leak,dark

var view: SubViewport
var out := "/tmp/stills"
var moments := ["talk", "dish", "leak", "dark"]
var px := 1000


func _initialize() -> void:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			out = a.get_slice("=", 1)
		if a.begins_with("--moments="):
			moments = Array(a.get_slice("=", 1).split(","))
		if a.begins_with("--px="):
			px = int(a.get_slice("=", 1))
	DirAccess.make_dir_recursive_absolute(out)
	view = SubViewport.new()
	view.size = Vector2i(px, px)
	view.msaa_3d = Viewport.MSAA_4X
	view.render_target_update_mode = SubViewport.UPDATE_DISABLED
	root.add_child(view)
	main = (load("res://main.tscn") as PackedScene).instantiate()
	view.add_child(main)
	await process_frame
	await process_frame
	st = main.station
	main.set_process(false)
	main.rig.grabs.auto = false
	main.rig.set_process(false)
	main._rng.seed = 11
	main.brain.rng.seed = 12
	main.rig.camera.fov = 92
	tick(4.0)
	main.rig.fade_to(0.0)
	tick(2.0)
	for m in moments:
		await call("moment_" + m)
	quit()


func shoot(n: String, yaw: float, pitch: float) -> void:
	main.rig.sim.look_at_yaw(yaw, pitch)
	main.rig.fade_to(0.0)
	tick(DT)
	view.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	for i in 3:
		await process_frame
	await RenderingServer.frame_post_draw
	view.get_texture().get_image().save_png("%s/%s.png" % [out, n])
	view.render_target_update_mode = SubViewport.UPDATE_DISABLED
	print("shot ", n, "  range ", main.brain.distance)


func converse(seconds: float) -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = 8
	var until := main.t + seconds
	while main.t < until:
		aim_dish()
		sing(random_gesture(rng))
		tick(3.4)


func moment_talk() -> void:
	main.brain.distance = 90.0
	converse(24.0)
	var c: XRController3D = main.rig.hands[1].controller
	hand_to(1, st.voice.closest_handle_point(st.voice.global_position), 0.3)
	main.rig.sim.set_grip(1, 1.0)
	tick(0.05)
	for k in 26:
		c.global_position = st.voice.global_position + Vector3.UP * st.voice.length * (0.3 + 0.4 * sin(k * 0.12))
		tick(DT)
	await shoot("talk", 4, -16)
	await shoot("talk_hand", 20, -22)
	drop(1)


func moment_dish() -> void:
	aim_dish()
	grab(0, st.dish)
	await shoot("dish", -66, -16)
	drop(0)
	grab(1, st.crank)
	await shoot("crank", 70, -18)
	drop(1)


func moment_leak() -> void:
	st.start_leak(0, 1.0)
	st.water = 0.24
	tick(1.5)
	grab(1, st.valves[0])
	# particles need real frames to fill
	view.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	for i in 24:
		tick(DT)
		for g in st._spray:
			g.speed_scale = 1.0
		await process_frame
	await shoot("leak", 135, -14)
	await shoot("leak_down", 165, -48)
	drop(1)


func moment_dark() -> void:
	st.water = 0.3
	st.battery = 0.0
	tick(3.0)
	await shoot("dark_front", 0, -10)
	await shoot("dark_back", 170, -10)
	st.battery = 60.0
	tick(5.0)


func moment_look() -> void:
	for v in [["front", 0], ["left", -70], ["right", 72], ["back", 180]]:
		await shoot("look_" + v[0], v[1], -12)
	await shoot("look_up", 30, 45)
	await shoot("look_down", 0, -62)


func moment_detail() -> void:
	await shoot("lamp", 150, 38)
	main.rig.sim.set_head(Vector3(0.36, 1.5, -0.36))
	await shoot("notes", 45, -12)
	main.rig.sim.set_head(Vector3(-0.35, 1.5, -0.12))
	await shoot("scope", -72, -10)
	main.rig.sim.set_head(Vector3(0.05, 1.42, -0.2))
	await shoot("chart", 2, -14)
	main.rig.sim.set_head(Vector3(0, 1.6, 0))
	print("shot load: draws %d  triangles %d" % [
		view.get_render_info(Viewport.RENDER_INFO_TYPE_VISIBLE, Viewport.RENDER_INFO_DRAW_CALLS_IN_FRAME),
		view.get_render_info(Viewport.RENDER_INFO_TYPE_VISIBLE, Viewport.RENDER_INFO_PRIMITIVES_IN_FRAME)])
