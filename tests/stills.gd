extends SceneTree
## Photographs from the pilot's seat at chosen places.
## -- --sim --out=/tmp/x --px=900 --at=name:x,y,z,yaw,pitch[,lights] ...
var game: Game
var view: SubViewport
var out := "/tmp/stills"
var px := 900
var spots: Array = []


func _initialize() -> void:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			out = a.get_slice("=", 1)
		elif a.begins_with("--px="):
			px = int(a.get_slice("=", 1))
		elif a.begins_with("--at="):
			spots.append(a.get_slice("=", 1))
	DirAccess.make_dir_recursive_absolute(out)
	view = SubViewport.new()
	view.size = Vector2i(px, px)
	view.msaa_3d = Viewport.MSAA_4X
	view.render_target_update_mode = SubViewport.UPDATE_DISABLED
	root.add_child(view)
	game = (load("res://main.tscn") as PackedScene).instantiate()
	view.add_child(game)
	await process_frame
	await process_frame
	game.set_process(false)
	game.rig.set_process(false)
	game.rig.camera.fov = 95
	game.rig.fade_to(0.0)
	for s: String in spots:
		var n := s.get_slice(":", 0)
		var v := s.get_slice(":", 1).split(",")
		game.boat.place(Vector3(float(v[0]), float(v[1]), float(v[2])), -deg_to_rad(float(v[3])))
		game.rig.camera.basis = Basis(Vector3.RIGHT, deg_to_rad(float(v[4])))
		game.boat.lights = v.size() > 5 and v[5] == "1"
		game.boat.hold = true
		for i in 40:
			game.boat.tick(1.0 / 60.0)
		game.ocean.tick(0.02, game.rig.head_transform().origin)
		view.render_target_update_mode = SubViewport.UPDATE_ALWAYS
		for i in 3:
			await process_frame
		await RenderingServer.frame_post_draw
		view.get_texture().get_image().save_png("%s/%s.png" % [out, n])
		print("shot %s  draws %d  triangles %d  ground %.1f" % [n, view.get_render_info(Viewport.RENDER_INFO_TYPE_VISIBLE, Viewport.RENDER_INFO_DRAW_CALLS_IN_FRAME),
			view.get_render_info(Viewport.RENDER_INFO_TYPE_VISIBLE, Viewport.RENDER_INFO_PRIMITIVES_IN_FRAME), game.ocean.bed.ground(float(v[0]), float(v[2]))])
		view.render_target_update_mode = SubViewport.UPDATE_DISABLED
	quit()
