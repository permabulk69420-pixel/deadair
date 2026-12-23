extends SceneTree
## Render a scene from one or more camera poses to 1600x1600 PNGs (software GL is fine):
##   xvfb-run -a godot --path . --xr-mode off --rendering-method gl_compatibility \
##     --rendering-driver opengl3 -s tests/shot.gd -- --sim --out /tmp/shots \
##     [--scene res://main.tscn] [--pose name:yaw,pitch[,x,y,z]]... [--wait 2.0] [--fov 95] [--size 1600]
## yaw: 0 = front (-Z), positive = right. pitch: positive = up. Degrees; position in metres.
## Default: four views (front/right/back/left) from eye height at the centre.


func _initialize() -> void:
	_run.call_deferred()


func _run() -> void:
	var args := OS.get_cmdline_user_args()
	var scene_path := String(ProjectSettings.get_setting("application/run/main_scene"))
	var out := "/tmp/shots"
	var wait := 2.0
	var fov := 95.0
	var size := 1600
	var poses: Array = []
	var i := 0
	while i < args.size():
		var next := args[i + 1] if i + 1 < args.size() else ""
		match args[i]:
			"--scene": scene_path = next
			"--out": out = next
			"--wait": wait = next.to_float()
			"--fov": fov = next.to_float()
			"--size": size = next.to_int()
			"--pose": poses.append(next)
		i += 1
	if poses.is_empty():
		poses = ["front:0,-10", "right:80,-12", "back:180,-12", "left:-80,-12"]
	DirAccess.make_dir_recursive_absolute(out)

	var packed := load(scene_path) as PackedScene
	if packed == null:
		printerr("cannot load scene ", scene_path)
		quit(1)
		return
	var view := SubViewport.new()
	view.size = Vector2i(size, size)
	view.msaa_3d = Viewport.MSAA_4X
	view.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	root.add_child(view)
	var scene := packed.instantiate()
	view.add_child(scene)
	var cam := Camera3D.new()
	cam.fov = fov
	cam.near = 0.04
	view.add_child(cam)
	cam.current = true

	# Let the scene settle (fades, hands, lamps) in game time.
	var t := 0.0
	while t < wait:
		await process_frame
		t += maxf(root.get_process_delta_time(), 1.0 / 72.0)

	var failed := 0
	for spec: String in poses:
		var name_and := spec.split(":")
		var label := name_and[0] if name_and.size() > 1 else "shot%d" % poses.find(spec)
		var n := name_and[name_and.size() - 1].split_floats(",")
		var yaw := n[0] if n.size() > 0 else 0.0
		var pitch := n[1] if n.size() > 1 else 0.0
		var at := Vector3(n[2], n[3], n[4]) if n.size() > 4 else Vector3(0, 1.6, 0)
		cam.transform = Transform3D(Basis(Vector3.UP, deg_to_rad(-yaw)) * Basis(Vector3.RIGHT, deg_to_rad(pitch)), at)
		cam.current = true
		for f in 3:
			await process_frame
		await RenderingServer.frame_post_draw
		var image := view.get_texture().get_image()
		var path := out.path_join(label + ".png")
		if image == null or image.save_png(path) != OK:
			printerr("failed to write ", path)
			failed += 1
		else:
			print("wrote ", path)
	quit(1 if failed > 0 else 0)
