extends SceneTree
## godot --headless --xr-mode off --path . -s tests/test_drive.gd
const DT := 1.0 / 72.0
var fails := 0


func check(ok: bool, what: String) -> void:
	if not ok:
		fails += 1
	print(("  ok    " if ok else "  FAIL  ") + what)


func run(s: Sub, wish: Vector3, secs: float) -> void:
	s.wish = wish
	for i in roundi(secs / DT):
		s.step(DT)


func _initialize() -> void:
	var s := Sub.new()
	root.add_child(s)
	await process_frame
	s.bed = Seabed.shaped(func(x: float, z: float) -> float: return -40.0 + 4.0 * sin(x * 0.05) + (30.0 if z < -120.0 else 0.0), -200, 60, 401, 400)
	s.place(Vector3(0, -15, 0))
	run(s, Vector3(0, 0, -1), 1.0)
	var one := s.speed()
	run(s, Vector3(0, 0, -1), 4.0)
	print("  ahead: %.1f m/s after a second, %.1f after five" % [one, s.speed()])
	check(one > 1.7, "answers the handle at once")
	check(s.global_position.z < -10.0 and absf(s.global_position.x) < 0.2, "goes where it's pushed, straight")
	run(s, Vector3.ZERO, 4.0)
	check(s.speed() < 0.35, "drifts to a stop when you let go (%.2f)" % s.speed())
	var y := s.yaw
	run(s, Vector3(1, 0, 0), 2.0)
	check(angle_difference(y, s.yaw) < -0.7, "pushing right turns right (%.0f degrees)" % rad_to_deg(angle_difference(y, s.yaw)))
	run(s, Vector3(0, 1, 0), 10.0)
	check(s.global_position.y <= s.top + 0.001 and s.global_position.y > s.top - 0.5, "stops at the surface")
	var hits := [0]
	s.bumped.connect(func(_v: float, _n: Vector3, _w: int) -> void: hits[0] += 1)
	s.place(Vector3(0, -20, -60))
	run(s, Vector3(0, -1, 0), 18.0)
	var low := s.global_position + s.basis * Sub.CENTRE
	print("  resting %.2f above the ground, %d bumps, at %s" % [low.y - s.bed.ground(low.x, low.z) - Sub.RADIUS, hits[0], s.global_position])
	check(low.y - Sub.RADIUS > s.bed.ground(low.x, low.z) - 0.05 and hits[0] > 0, "the bottom is solid")
	s.place(Vector3(0, -25, -80))
	run(s, Vector3(0, 0, -1), 26.0)
	check(s.global_position.z > -124.0, "so is a cliff (stopped at %.1f)" % s.global_position.z)
	s.bed.add_box(Transform3D(Basis(Vector3.UP, 0.5), Vector3(30, -20, -30)), Vector3(5, 5, 1))
	s.place(Vector3(30, -21, -10))
	run(s, Vector3(0, 0, -1), 12.0)
	var l := Transform3D(Basis(Vector3.UP, 0.5), Vector3(30, -20, -30)).affine_inverse() * (s.global_transform * Sub.CENTRE)
	check(absf(l.x) > 5.0 or l.z > 1.0, "so is a wall")
	check(s.global_position.is_finite(), "nothing blew up")
	var t := Time.get_ticks_usec()
	for i in 500:
		s.step(DT)
	print("  one step: %.0f us" % ((Time.get_ticks_usec() - t) / 500.0))

	var a := Arm.new()
	var urchin := Node3D.new()
	root.add_child(urchin)
	s.place(Vector3(0, -15, 0))
	urchin.global_position = s.global_transform * Vector3(0.5, 0.75, -2.45)
	var got := [0, 0]
	a.took.connect(func(_n: Node3D) -> void: got[0] += 1)
	a.dropped.connect(func(_n: Node3D, b: bool) -> void: got[1] += 1 if b else 0)
	var hand := Vector3.ZERO
	for i in 72:
		a.step(DT, hand, true, s.global_transform, [urchin])
		var need: Vector3 = (s.global_transform.affine_inverse() * urchin.global_position - a.tip) / Arm.GAIN
		hand += need * DT * 5.0
	check(got[0] == 1, "the claw takes what it touches")
	for i in 160:
		var need: Vector3 = (Arm.BASKET + Vector3(0, 0.35, 0) - a.tip) / Arm.GAIN
		hand += need * DT * 5.0
		a.step(DT, hand, true, s.global_transform, [urchin])
	a.step(DT, hand, false, s.global_transform, [urchin])
	check(got[1] == 1, "and lets go over the basket")
	check(absf(a.elbow.distance_to(Arm.SHOULDER) - Arm.UPPER) < 0.01 and absf(a.elbow.distance_to(a.tip) - Arm.FORE) < 0.01, "the arm's bones keep their length")
	print("ALL GOOD" if fails == 0 else "%d FAILED" % fails)
	quit(1 if fails else 0)
