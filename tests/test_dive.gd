extends SceneTree
## The whole first dive, flown by a machine through the real handles.
## godot --headless --xr-mode off --path . -s tests/test_dive.gd -- --sim
const DT := 1.0 / 36.0
var g: Game
var b: Boat
var fails := 0
var clock := 0.0
var log_: Array[String] = []
var worst_quiet := 0.0
var quiet := 0.0


func check(ok: bool, what: String) -> void:
	if not ok:
		fails += 1
	print(("  ok    " if ok else "  FAIL  ") + what)


func hand(side: int) -> XRController3D:
	return g.rig.hands[side].controller


func local(side: int, p: Vector3) -> void:
	hand(side).global_position = b.global_transform * p


func tick(secs: float) -> void:
	for i in maxi(1, roundi(secs / DT)):
		clock += DT
		var was := g.beat
		g.step(DT)
		if g.radio.busy() or b.speed() > 1.0 or b.claw.is_held():
			quiet = 0.0
		else:
			quiet += DT
			worst_quiet = maxf(worst_quiet, quiet)
		if g.beat != was and g.beat < g.beats.size():
			print("  %5.0fs  %-9s depth %3.0f  at %s" % [clock, g.beats[g.beat].id, b.depth(), str(b.global_position.round())])


func grip(side: int, on: bool) -> void:
	g.rig.hands[side].grip_override = 1.0 if on else 0.0


func take(side: int, at: Vector3) -> void:
	if g.rig.hands[side].holding:
		return
	grip(side, false)
	local(side, at)
	tick(0.12)
	grip(side, true)
	tick(0.1)


## Fly toward a point for a moment, the way a person would: turn, then push.
func fly(to: Vector3, secs := 0.3, stop := 3.0) -> void:
	take(0, Boat.DRIVE_AT)
	var l := b.global_transform.affine_inverse() * to
	var a := atan2(l.x, -l.z)
	var far := Vector2(l.x, l.z).length()
	var push := Vector3(clampf(a * 1.4, -1, 1), clampf((l.y - 0.8) * 0.35, -1, 1), 0.0)
	if absf(a) < 0.9:
		push.z = -clampf((far - stop) * 0.16, -0.7, 1.0)
	# nose into something? back off and rise
	var ahead := b.global_position + b.global_transform.basis * Vector3(0, 0, -7.0)
	if g.ocean.bed.ground(ahead.x, ahead.z) > ahead.y - 1.0:
		push.y = 1.0
		push.z = minf(push.z + 0.6, 0.2)
	local(0, Boat.DRIVE_AT + push * 0.12)
	tick(secs)


func reach(target: Callable, secs: float, done: Callable) -> bool:
	take(1, Boat.CLAW_AT)
	var off := b.claw.offset
	for i in roundi(secs / DT):
		var l: Vector3 = b.global_transform.affine_inverse() * (target.call() as Vector3)
		off += (l - b.arm.tip) / Arm.GAIN * 0.16
		off = off.clamp(-b.claw.reach_box, b.claw.reach_box)
		local(1, Boat.CLAW_AT + off)
		tick(DT)
		if done.call():
			return true
	return false


func collect(what: String, at: Callable) -> bool:
	for attempt in 14:
		if g.facts.has("stow_" + what):
			return true
		if not g.facts.has("took_" + what) or b.arm.held == null:
			grip(1, false)
			# park so that it's in front, a little below
			for i in 22:
				fly(at.call() + Vector3.UP * 0.2, 0.15, 2.1)
			local(0, Boat.DRIVE_AT)
			tick(0.7)
			if not reach(at, 3.5, func() -> bool: return b.arm.held != null):
				continue
		reach(func() -> Vector3: return b.global_transform * (Arm.BASKET + Vector3(0, 0.45, 0)), 2.5, func() -> bool: return b.arm.over_basket())
		tick(0.2)
		grip(1, false)
		tick(0.4)
	return g.facts.has("stow_" + what)


func collect_more() -> void:
	var n := g._count("urchin")
	for k in ["took_urchin", "stow_urchin"]:
		g.facts.erase(k)
	collect("urchin", func() -> Vector3: return g._urchin_at())
	g.facts["took_urchin"] = true
	g.facts["stow_urchin"] = true
	if g._count("urchin") <= n:
		tick(1.0)


func id() -> String:
	return g.beats[g.beat].id if g.beat < g.beats.size() else "finished"


func _initialize() -> void:
	g = (load("res://main.tscn") as PackedScene).instantiate()
	root.add_child(g)
	await process_frame
	await process_frame
	g.set_process(false)
	b = g.boat
	if not g.started:
		g.begin()
	var t0 := Time.get_ticks_msec()
	while clock < 1100.0 and id() != "free":
		match id():
			"over_":
				pass
			"wake", "wait", "whale2", "piece", "dead", "wakes", "seek", "end", "black":
				grip(0, false)
				tick(0.5)
			"claw", "stow":
				collect("urchin", func() -> Vector3: return g._urchin_at())
				tick(0.2)
			"more":
				collect_more()
				tick(0.2)
			"bones":
				var o := g._at("beacon") + Vector3.UP * 5.0
				fly(o if Vector2(b.global_position.x - o.x, b.global_position.z - o.z).length() > 8.0 else g._at("beacon") + Vector3.UP, 0.3, 2.0)
			"beacon":
				collect("beacon", func() -> Vector3: return g._at("beacon"))
			"lights":
				grip(1, false)
				take(1, Boat.PULL_AT)
				local(1, Boat.PULL_AT + Vector3.DOWN * 0.10)
				tick(0.4)
				grip(1, false)
				tick(0.6)
			"ping":
				grip(1, false)
				local(1, Boat.KNOB_AT)
				tick(0.4)
				local(1, Vector3(0.3, 1.0, -0.2))
				tick(1.0)
			"recorder":
				collect("recorder", func() -> Vector3: return g._at("recorder"))
			"hole":
				collect("piece", func() -> Vector3: return g._at("piece")) if not g.facts.has("took_piece") else tick(0.3)
			"over":
				fly(b.global_position + Vector3(0, -20, -14))
			"wreck", "find":
				# over the deck first, then down to it
				var over := g._v("hold_hover", g._at("recorder")) + Vector3.UP * 5.0
				if Vector2(b.global_position.x - over.x, b.global_position.z - over.z).length() > 5.0:
					fly(over, 0.3, 0.5)
				else:
					fly(g._at("recorder"), 0.3, 2.0)
			"hull":
				var up := g._v("hole_view", g._at("piece")) + Vector3.UP * 1.5
				if Vector2(b.global_position.x - up.x, b.global_position.z - up.z).length() > 2.5:
					fly(up, 0.3, 0.5)
				else:
					fly(g._at("piece") + Vector3.UP * 2.0, 0.3, 1.5)
			"go", "home":
				if b.depth() < 90.0 or b.global_position.y > -96.0:
					fly(g.home, 0.4, 2.0)
				else:
					fly(b.global_position + Vector3(0, 20, 0), 0.4)
			_:
				fly(b.goal if b.goal.is_finite() else b.global_position + Vector3(0, 0, -20), 0.3, 1.0)
		if clock > 60.0 and int(clock) % 120 == 0:
			tick(DT)
	print("  %.0f s of play in %.1f s; said: %s" % [clock, (Time.get_ticks_msec() - t0) / 1000.0, g.radio.spoken])
	check(id() == "free", "the dive can be finished (stopped at %s)" % id())
	check(g.facts.has("stow_urchin"), "the urchin went in the basket")
	check(g.facts.has("stow_recorder"), "so did the recorder")
	check(clock > 300.0 and clock < 1000.0, "it takes a sensible time (%.0f s)" % clock)
	check(b.global_position.is_finite(), "nothing blew up")
	print("  longest spell with nothing said and nothing moving: %.0f s" % worst_quiet)
	print("ALL GOOD" if fails == 0 else "%d FAILED" % fails)
	quit(1 if fails else 0)
