extends SceneTree
## Headless test of hands and grabbables:
##   godot --headless --xr-mode off --path . -s tests/test_grabs.gd -- --sim
## Exit code 0 = all passed.

const DT := 1.0 / 72.0
const L := Hand.LEFT
const R := Hand.RIGHT

var rig: XRRig
var sim: SimRig
var checks := 0
var failures := 0
var _name := ""


func _initialize() -> void:
	_run.call_deferred()


func _run() -> void:
	await process_frame
	var tests := [test_reach_and_hysteresis, test_slider, test_slider_spring_and_weight,
		test_wheel_one_to_one, test_wheel_hand_over_hand, test_wheel_two_hands, test_wheel_limits,
		test_crank, test_lever, test_glitches, test_release_distance, test_headset, test_rig]
	for t: Callable in tests:
		_name = t.get_method()
		_fresh()
		var before := failures
		t.call()
		print(("ok    " if failures == before else "FAIL  ") + _name)
		_clear()
		await process_frame
	print("%d checks, %d failed" % [checks, failures])
	quit(1 if failures > 0 else 0)


func _fresh() -> void:
	rig = XRRig.new()
	root.add_child(rig)
	rig.grabs.auto = false
	sim = rig.sim


func _clear() -> void:
	for n in root.get_children():
		n.free()


func check(ok: bool, what: String) -> void:
	checks += 1
	if not ok:
		failures += 1
		printerr("      %s: %s" % [_name, what])


func near(a: float, b: float, tol: float, what: String) -> void:
	check(is_finite(a) and absf(a - b) <= tol, "%s: got %f, want %f +-%f" % [what, a, b, tol])


# ---- helpers ---------------------------------------------------------------

func steps(n: int = 1) -> void:
	for i in n:
		sim.step(DT)
		rig.grabs.step(DT)


func hand(side: int) -> Hand:
	return rig.hands[side]


func put(side: int, at: Vector3, frames: int = 1) -> void:
	sim.move_hand_to(side, at)
	steps(frames)


## Move in a straight line over several frames.
func glide(side: int, to: Vector3, seconds: float = 0.5) -> void:
	sim.move_hand_to(side, to, seconds)
	steps(ceili(seconds / DT) + 1)


## Teleport next to something with an open hand, then squeeze.
func take(side: int, at: Vector3) -> void:
	sim.set_grip(side, 0.0)
	put(side, at, 6)
	sim.set_grip(side, 1.0)
	steps(2)


func drop(side: int) -> void:
	sim.set_grip(side, 0.0)
	steps(2)


func add(node: Node3D, at: Vector3) -> Node3D:
	node.position = at
	root.add_child(node)
	return node


func slider(at := Vector3(0, 1.0, -0.6)) -> SliderGrab:
	var s := SliderGrab.new()
	s.length = 0.4
	return add(s, at)


func rotary(at := Vector3(0, 1.1, -0.6), crank_mode := false) -> RotaryGrab:
	var w := RotaryGrab.new()
	if crank_mode:
		w.mode = RotaryGrab.Mode.CRANK
		w.radius = 0.13
	w.friction = 3.0
	return add(w, at)


func rim(w: RotaryGrab, a: float) -> Vector3:
	var z := 0.06 if w.mode == RotaryGrab.Mode.CRANK else 0.0
	return w.global_transform * Vector3(cos(a) * w.radius, sin(a) * w.radius, z)


## Sweep a hand round the axis from angle a0 by `sweep` radians, `per_frame` radians at a time.
func turn(side: int, w: RotaryGrab, a0: float, sweep: float, per_frame: float = 0.15) -> void:
	var n := ceili(absf(sweep) / per_frame)
	for i in range(1, n + 1):
		put(side, rim(w, a0 + sweep * i / n))


# ---- tests -----------------------------------------------------------------

func test_reach_and_hysteresis() -> void:
	var s := slider()
	take(R, s.global_position + Vector3(0, 0, 0.2))
	check(hand(R).holding == null, "out of reach must not grab")
	drop(R)
	put(R, s.global_position + Vector3(0, 0, 0.05), 20)
	near(s.highlight, 1.0, 0.001, "highlight when in reach")
	sim.set_grip(R, 0.55)
	steps(3)
	check(hand(R).holding == null, "0.55 is below the grab threshold")
	sim.set_grip(R, 0.65)
	steps(3)
	check(hand(R).holding == s, "0.65 grabs")
	sim.set_grip(R, 0.45)
	steps(3)
	check(hand(R).holding == s, "0.45 keeps hold")
	sim.set_grip(R, 0.3)
	steps(3)
	check(hand(R).holding == null, "0.3 releases")
	# Nearest wins.
	var other := slider(Vector3(0.09, 1.0, -0.6))
	take(R, Vector3(0.065, 1.0, -0.6))
	check(hand(R).holding == other, "nearest handle wins")
	# Squeezing early in empty air does not snatch things passed later.
	drop(R)
	sim.set_grip(R, 1.0)
	put(R, Vector3(0.5, 1.0, -0.6), 40)
	put(R, s.global_position, 3)
	check(hand(R).holding == null, "held-down grip does not grab on arrival")


func test_slider() -> void:
	var s := slider()
	s.detent_values = PackedFloat32Array([0.0, 0.25, 0.5, 0.75, 1.0])
	var seen: Array = []
	var stops: Array = []
	s.detent.connect(func(i: int) -> void: seen.append(i))
	s.end_stop.connect(func(e: int, v: float) -> void: stops.append([e, v]))
	take(R, s.global_position + Vector3(0.02, -0.01, 0.02))
	near(s.value, 0.0, 0.001, "no jump on grab")
	glide(R, s.global_position + Vector3(0.02, 0.19, 0.02))
	near(s.value, 0.5, 0.01, "follows the hand")
	check(seen == [1, 2], "detents passed going up: %s" % [seen])
	glide(R, s.global_position + Vector3(0.02, 0.55, 0.02))
	near(s.value, 1.0, 0.0001, "clamped at the top")
	check(stops.size() == 1 and stops[0][0] == 1 and stops[0][1] > 0.5, "end stop with speed: %s" % [stops])
	near(hand(R).glove_transform().origin.y, 1.4, 0.03, "glove stays on the handle past the end")
	check(hand(R).holding == s, "still held within break distance")
	glide(R, s.global_position + Vector3(0.02, -0.2, 0.02))
	near(s.value, 0.0, 0.0001, "clamped at the bottom")
	check(hand(R).haptic_log.size() > 4, "haptic ticks sent")
	drop(R)
	near(s.value, 0.0, 0.0001, "stays where left")


func test_slider_spring_and_weight() -> void:
	var s := slider()
	s.spring_return = true
	s.weight_omega = 20.0
	take(R, s.global_position)
	put(R, s.global_position + Vector3(0, 0.2, 0))
	check(s.value < 0.2, "weighted value lags: %f" % s.value)
	var top := s.value
	for i in 60:
		steps()
		check(s.value <= 0.5001 and s.value >= top - 0.0001, "critically damped, no overshoot")
		top = maxf(top, s.value)
	near(s.value, 0.5, 0.002, "settles on the hand")
	drop(R)
	steps(100)
	near(s.value, 0.0, 0.001, "springs home")


func test_wheel_one_to_one() -> void:
	var w := rotary()
	var notches: Array = [0]
	w.detent_degrees = 30.0
	w.detent.connect(func(i: int) -> void: notches[0] += 1)
	take(R, rim(w, 1.0) + Vector3(0.01, 0, 0.02))
	check(hand(R).holding == w, "grab anywhere on the rim")
	near(w.angle, 0.0, 0.001, "no jump on grab")
	put(R, rim(w, 1.0))
	var base := w.angle
	turn(R, w, 1.0, PI)
	near(w.angle - base, PI, 0.01, "1:1 anticlockwise")
	check(notches[0] >= 5 and notches[0] <= 7, "detents over half a turn: %d" % notches[0])
	turn(R, w, 1.0 + PI, -PI)
	near(w.angle - base, 0.0, 0.01, "1:1 back again")
	turn(R, w, 1.0, 1.0)
	drop(R)
	var at_release := w.angle
	check(w.angular_velocity > 1.0, "has inertia")
	steps(30)
	check(w.angle > at_release + 0.1, "coasts on")
	steps(300)
	near(w.angular_velocity, 0.0, 0.0001, "friction stops it")


func test_wheel_hand_over_hand() -> void:
	var w := rotary()
	w.friction = 50.0
	var total := 0.0
	for i in 8:
		var side := R if i % 2 == 0 else L
		take(side, rim(w, 1.8))
		check(hand(side).holding == w, "hand %d takes over" % side)
		# The other hand is still on: now let go of it.
		drop(1 - side)
		sim.move_hand_to(1 - side, Vector3(0.4 if side == L else -0.4, 0.9, -0.2))
		var before := w.angle
		turn(side, w, 1.8, -1.2)
		total += w.angle - before
	near(total, -9.6, 0.05, "eight strokes add up")
	near(w.angle, -9.6, 0.3, "wheel kept the total")


func test_wheel_two_hands() -> void:
	var w := rotary()
	take(R, rim(w, 0.0))
	take(L, rim(w, PI))
	check(w.holders.size() == 2, "both hands on")
	var base := w.angle
	for i in range(1, 21):
		sim.move_hand_to(R, rim(w, 0.05 * i))
		sim.move_hand_to(L, rim(w, PI + 0.05 * i))
		steps()
	near(w.angle - base, 1.0, 0.01, "both moving together is still 1:1")
	base = w.angle
	turn(R, w, 1.0, 0.6)
	near(w.angle - base, 0.6, 0.01, "a resting second hand does not drag")


func test_wheel_limits() -> void:
	var w := rotary()
	w.limited = true
	w.max_turns = 1.5
	var ends: Array = []
	w.end_stop.connect(func(e: int, v: float) -> void: ends.append(e))
	take(R, rim(w, 0.0))
	turn(R, w, 0.0, 4.0 * TAU, 0.2)
	near(w.turns, 1.5, 0.0001, "stops at max")
	near(w.value, 1.0, 0.0001, "value at max")
	turn(R, w, 0.0, -0.5)
	near(w.turns, 1.5 - 0.5 / TAU, 0.01, "comes off the stop at once")
	turn(R, w, -0.5, -4.0 * TAU, 0.2)
	near(w.turns, 0.0, 0.0001, "stops at min")
	check(ends == [1, -1], "end stops: %s" % [ends])


func test_crank() -> void:
	for dir in [1.0, -1.0]:
		var c := rotary(Vector3(0.0, 1.1, -0.6), true)
		take(R, rim(c, 0.0) + Vector3(0, 0, 0.2))
		check(hand(R).holding == null, "not past the grip")
		drop(R)
		take(R, rim(c, PI))
		check(hand(R).holding == null, "the far side of the circle is not the grip")
		drop(R)
		take(R, rim(c, 0.0))
		check(hand(R).holding == c, "grab the grip")
		steps(10)
		var glove_basis := hand(R).glove_transform().basis
		turn(R, c, 0.0, dir * 10.0 * TAU, TAU / 36.0)
		near(c.turns, dir * 10.0, 0.01, "ten turns counted")
		near(c.angular_speed, TAU / 36.0 / DT, 0.5, "angular speed")
		check(hand(R).glove_transform().basis.is_equal_approx(glove_basis), "free-spinning grip: fist does not roll")
		drop(R)
		var t := c.turns
		steps(20)
		check((c.turns - t) * dir > 0.1, "back-drivable inertia")
		c.free()


func test_lever() -> void:
	var p := LeverGrab.new()
	p.arm = Vector3(0, 0, -0.35)
	p.min_degrees = -25.0
	p.max_degrees = 45.0
	add(p, Vector3(0, 1.0, -1.0))
	var strokes: Array = []
	p.stroke_completed.connect(func(d: int, s: float) -> void: strokes.append(d))
	var at := func(deg: float) -> Vector3:
		return p.global_position + Basis(Vector3.RIGHT, deg_to_rad(deg)) * p.arm
	take(R, at.call(-25.0))
	check(hand(R).holding == p, "grab handle")
	near(p.value, 0.0, 0.001, "starts low")
	for i in 5:
		glide(R, at.call(52.0), 0.4)
		steps(20)
		near(p.value, 1.0, 0.001, "top")
		glide(R, at.call(-32.0), 0.4)
		steps(20)
		near(p.value, 0.0, 0.001, "bottom")
	check(p.strokes == 10 and strokes == [1, -1, 1, -1, 1, -1, 1, -1, 1, -1], "strokes: %d %s" % [p.strokes, strokes])
	# Jiggling in the middle is not pumping.
	for i in 10:
		glide(R, at.call(0.0), 0.2)
		glide(R, at.call(20.0), 0.2)
	check(p.strokes == 10, "no strokes from jiggling")


func test_glitches() -> void:
	var s := slider(Vector3(-0.3, 1.0, -0.6))
	var w := rotary(Vector3(0.3, 1.1, -0.6))
	take(L, s.global_position)
	glide(L, s.global_position + Vector3(0, 0.2, 0))
	take(R, rim(w, 0.0))
	turn(R, w, 0.0, 0.5)
	var v := s.value
	var a := w.angle
	var junk := [
		Transform3D(Basis.IDENTITY, Vector3(30, -8, 4)),
		Transform3D(Basis.IDENTITY, Vector3(-0.3, 1.9, -0.6)),
		Transform3D(Basis.IDENTITY, Vector3(NAN, NAN, NAN)),
		Transform3D(Basis(Vector3.ZERO, Vector3.ZERO, Vector3.ZERO), Vector3.ZERO),
		Transform3D.IDENTITY,
		Transform3D(Basis.IDENTITY, Vector3(INF, 0, 0)),
	]
	for j: Transform3D in junk:
		for side in [L, R]:
			hand(side).raw_override = j
		steps(1)
		near(s.value, v, 0.01, "slider holds through junk %s" % j.origin)
		near(w.angle, a, 0.05, "wheel holds through junk")
		for side in [L, R]:
			hand(side).raw_override = null
		steps(2)
		near(s.value, v, 0.01, "slider recovers")
		near(w.angle, a, 0.05, "wheel recovers")
		check(hand(L).holding == s and hand(R).holding == w, "still holding after a glitch")
		check(hand(L).pose.origin.is_finite() and hand(L).velocity.is_finite(), "finite state")
		check(hand(L).glove_transform().origin.is_finite(), "finite glove")
	for side in [L, R]:
		hand(side).raw_override = Transform3D(Basis.IDENTITY, Vector3(NAN, 0, 0))
	steps(200)
	check(hand(L).holding == s and s.value == s.value, "long dropout keeps hold")
	for side in [L, R]:
		hand(side).raw_override = null
	steps(2)
	# A lasting jump (tracking re-acquired elsewhere) must not fling the constraint.
	glide(L, s.global_position + Vector3(0, s.length * s.value, 0.2))
	v = s.value
	put(L, s.global_position + Vector3(0, s.length * v + 0.1, -0.2), 10)
	check(hand(L).holding == s, "re-acquired 0.4 m away but still near the handle")
	near(s.value, v, 0.01, "lasting jump re-bases instead of flinging the value")


func test_release_distance() -> void:
	var s := slider()
	take(R, s.global_position)
	glide(R, s.global_position + Vector3(0, 0, 0.27))
	check(hand(R).holding == s, "0.27 m: still held")
	glide(R, s.global_position + Vector3(0, 0, 0.33))
	check(hand(R).holding == null, "0.33 m: let go")
	glide(R, s.global_position)
	check(hand(R).holding == null, "needs a fresh squeeze")


func test_headset() -> void:
	var h := HeadsetGrab.new()
	var hook := Vector3(-0.5, 1.52, -0.6)
	add(h, hook)
	rig.register_headset(h)
	var events: Array = []
	h.worn.connect(func(on: bool) -> void: events.append(on))
	var head := rig.camera.global_position
	var front := head + Vector3(0, 0, -0.24)

	# Method 1: let go close to the head.
	take(R, hook)
	check(hand(R).holding == h, "taken from hook")
	glide(R, head + Vector3(0, 0, -0.25), 0.4)
	drop(R)
	check(h.is_worn() and events == [true], "released by the head = worn")
	rig.camera.position += Vector3(0.1, -0.1, 0)
	steps(2)
	near(h.global_position.distance_to(rig.camera.global_position), 0.063, 0.01, "follows the head")
	rig.camera.position = Vector3(0, 1.6, 0)
	steps(2)

	# Off: squeeze at an ear, carry away, let go mid air.
	take(L, head + Vector3(-0.13, -0.02, 0.05))
	check(hand(L).holding == h and events == [true, false], "taken off at the ear: %s" % [events])
	glide(L, Vector3(-0.3, 1.1, -0.4))
	drop(L)
	check(h.state == HeadsetGrab.State.RETURNING, "drifting back")
	steps(60)
	check(h.state == HeadsetGrab.State.HOOKED, "back on the hook")
	near(h.global_position.distance_to(hook), 0.0, 0.001, "exactly on the hook")

	# Method 2: hold them up to the head without letting go.
	take(R, hook)
	glide(R, head + Vector3(0, 0, -0.1), 0.4)
	steps(30)
	check(h.is_worn() and hand(R).holding == null, "held up 0.25 s = worn")
	steps(30)
	check(h.is_worn(), "stays on while the grip is still squeezed")
	drop(R)
	take(R, head + Vector3(0.12, -0.02, 0.05))
	check(not h.is_worn() and hand(R).holding == h, "off again at the right ear")
	steps(40)
	check(not h.is_worn(), "not put straight back on while still close")
	glide(R, hook + Vector3(0.05, 0, 0))
	drop(R)
	steps(60)
	check(h.state == HeadsetGrab.State.HOOKED, "hung up")
	# A passing wave past the face must not don them.
	take(R, hook)
	glide(R, front + Vector3(-0.4, 0, 0.14), 0.3)
	glide(R, front + Vector3(0.4, 0, 0.14), 0.25)
	check(not h.is_worn(), "a quick pass does not don them")


func test_rig() -> void:
	for head_in in [Transform3D(Basis(Vector3.UP, 2.1), Vector3(0.7, 1.68, -0.4)),
			Transform3D(Basis(Vector3.UP, -1.0) * Basis(Vector3.RIGHT, -1.5), Vector3(-1.0, 1.1, 0.3))]:
		var o := XRRig.calibration(head_in)
		var h: Transform3D = o * head_in
		near(h.origin.x, 0.0, 0.001, "centred x")
		near(h.origin.z, 0.0, 0.001, "centred z")
		var f := -h.basis.z
		if Vector2(f.x, f.z).length() < 0.2:
			f = h.basis.y
		check(Vector2(f.x, f.z).normalized().dot(Vector2(0, -1)) > 0.999, "faces -Z: %s" % f)
		var want: float = head_in.origin.y if head_in.origin.y > 1.45 and head_in.origin.y < 1.75 else 1.6
		near(h.origin.y, want, 0.001, "eye height")
	rig.fade_to(1.0, 0.5)
	rig._process(0.25)
	near(rig.fade_alpha, 0.5, 0.01, "half faded")
	rig._process(0.5)
	near(rig.fade_alpha, 1.0, 0.001, "faded")
	# The scripted API itself.
	sim.look_at_yaw(90.0)
	check((-rig.camera.basis.z).is_equal_approx(Vector3.RIGHT), "yaw 90 looks right")
	sim.move_hand(R, Transform3D(Basis.IDENTITY, Vector3(0.1, 1.0, -0.3)), 0.5)
	sim.run(0.6)
	near(hand(R).pose.origin.distance_to(Vector3(0.1, 1.0, -0.3)), 0.0, 0.001, "scripted move arrives")
	# Placeholder scene builds and runs.
	var scene: Node = (load("res://scenes/chassis_test.tscn") as PackedScene).instantiate()
	rig.free()
	root.add_child(scene)
	rig = scene.rig
	sim = rig.sim
	rig.grabs.auto = false
	sim.run(0.5)
	check(rig.grabs.items().size() == 7, "chassis has its grabbables")
	for item: Grabbable in [scene.voice, scene.tone, scene.wheel, scene.crank, scene.pump, scene.headset]:
		var p := item.closest_handle_point(Vector3(0, 1.3, 0))
		take(R, p)
		check(hand(R).holding == item, "can take %s" % item.get_script().get_global_name())
		check(p.distance_to(Vector3(0, 1.6, 0)) < 0.95, "%s within arm's reach: %f" % [item.get_script().get_global_name(), p.distance_to(Vector3(0, 1.6, 0))])
		drop(R)
		put(R, Vector3(0.2, 1.0, -0.2), 60)
