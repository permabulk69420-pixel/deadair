extends SceneTree
## A whole shift, played by a machine through the real controls: hands reach, grip, move.
## godot --headless --path . -s tests/test_night.gd -- --sim --no-save [--style=good|idle|rude]

var main: Director
var st: Station
var log_t := 0.0
var fails := 0
var style := "good"
var stats := {"knocks": 0, "said": {}, "bursts": 0, "sealed": 0, "min_batt": 100.0, "max_water": 0.0, "warned": 0, "phrases": 0}
var st_charges := 0
var wav: PackedVector2Array = []
var marks := []
var wav_s := 0.0
var DT := 1.0 / 36.0


func check(ok: bool, what: String) -> void:
	if not ok:
		fails += 1
	print(("  ok    " if ok else "  FAIL  ") + what)


func _initialize() -> void:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--style="):
			style = a.get_slice("=", 1)
		if a.begins_with("--wav="):
			wav_s = float(a.get_slice("=", 1))
	main = (load("res://main.tscn") as PackedScene).instantiate()
	root.add_child(main)
	await process_frame
	await process_frame
	st = main.station
	main.set_process(false)
	main.rig.grabs.auto = false
	main._rng.seed = 11
	main.brain.rng.seed = 12
	main.brain.said.connect(func(k: String, _p: BrainPhrase) -> void: stats.said[k] = int(stats.said.get(k, 0)) + 1)
	main.brain.knocked.connect(func(_s: float, _b: float) -> void: stats.knocks += 1)
	main.brain.event.connect(func(e: String) -> void:
		if e == "charging":
			st_charges += 1
		if e != "hushed":
			note("creature: " + e))
	st.burst.connect(func(i: int) -> void:
		stats.bursts += 1
		note("line %s bursts" % "AB"[i]))
	st.sealed.connect(func(i: int) -> void:
		stats.sealed += 1
		note("line %s holds again" % "AB"[i]))
	await play()
	report()
	quit(1 if fails > 0 else 0)


func note(s: String) -> void:
	print("  %5.1fs  %-38s range %3.0f m  battery %2.0f  water %.2f  trust %.2f" % [main.t, s, main.brain.distance, st.battery, st.water, main.brain.trust])


func tick(seconds: float) -> void:
	var n := maxi(1, roundi(seconds / DT))
	for i in n:
		main.rig.sim.step(DT)
		main.rig.grabs.step(DT)
		main.step(DT)
		if wav_s > 0.0:
			_record()
		stats.min_batt = minf(stats.min_batt, st.battery)
		stats.max_water = maxf(stats.max_water, st.water)


## Keep what the player would have heard, for tests/../ear.py style analysis.
func _record() -> void:
	if wav.size() > int(wav_s * 48000.0):
		_save_wav()
		quit(0)
		wav_s = 0.0
		return
	wav.append_array(main.sound.fx.call(&"render_offline", DT))
	marks.append("%.3f,%d,%d,%.1f,%.2f,%.2f,%d,%.3f" % [wav.size() / 48000.0, int(main.brain.voice_on), int(st.voice_on), main.brain.distance,
		st.hydro, main.brain.loud, int(st.phones_on), main.brain.voice_p])


func _save_wav() -> void:
	var b := StreamPeerBuffer.new()
	for v in wav:
		b.put_16(int(clampf(v.x, -1, 1) * 32767.0))
		b.put_16(int(clampf(v.y, -1, 1) * 32767.0))
	var w := AudioStreamWAV.new()
	w.format = AudioStreamWAV.FORMAT_16_BITS
	w.stereo = true
	w.mix_rate = 48000
	w.data = b.data_array
	w.save_to_wav("user://night.wav")
	var f := FileAccess.open("user://night.csv", FileAccess.WRITE)
	f.store_string("\n".join(marks))
	print("saved ", ProjectSettings.globalize_path("user://night.wav"))


func hand_to(side: int, p: Vector3, secs: float) -> void:
	var c: XRController3D = main.rig.hands[side].controller
	var from := c.global_position
	var n := maxi(1, roundi(secs / DT))
	for i in n:
		var u := smoothstep(0.0, 1.0, float(i + 1) / n)
		c.global_position = from.lerp(p, u)
		tick(DT)


func grab(side: int, g: Grabbable) -> bool:
	main.rig.sim.set_grip(side, 0.0)
	tick(0.06)
	await_nothing()
	hand_to(side, g.closest_handle_point(main.rig.hands[side].grab_point()), 0.4)
	main.rig.sim.set_grip(side, 1.0)
	tick(0.1)
	return g.is_held()


func await_nothing() -> void:
	pass


func drop(side: int) -> void:
	main.rig.sim.set_grip(side, 0.0)
	tick(0.08)


## Sing a gesture on the lever, letting go between syllables.
func sing(ph: BrainPhrase) -> void:
	stats.phrases += 1
	var base := st.voice.global_position
	var x := st.voice.global_basis.x * 0.0
	var side := 1
	for i in ph.syl.size():
		var s := ph.syl[i]
		hand_to(side, st.voice.closest_handle_point(st.voice.global_position), 0.05)
		main.rig.sim.set_grip(side, 1.0)
		tick(0.03)
		var c: XRController3D = main.rig.hands[side].controller
		var n := maxi(2, roundi(s.d / DT))
		for k in n:
			c.global_position = base + x + Vector3.UP * st.voice.length * s.at(float(k) / (n - 1))
			tick(DT)
		main.rig.sim.set_grip(side, 0.0)
		tick(0.12)


func work_valve(i: int, open: bool) -> void:
	var v := st.valves[i]
	var side := 1 if i == 0 else 0
	var goal := 0.0 if open else -1.5
	var tries := 0
	while absf(v.turns - goal) > 0.03 and tries < 14:
		tries += 1
		grab(side, v)
		var c: XRController3D = main.rig.hands[side].controller
		var a := v._hand_angle(main.rig.hands[side])
		if is_nan(a):
			a = 0.0
		var dir := signf(goal - v.turns)
		for k in roundi(0.5 / DT):
			a += dir * 2.6 * DT / 0.5
			c.global_position = v.global_transform * Vector3(cos(a) * v.radius, sin(a) * v.radius, 0)
			tick(DT)
		drop(side)


func wind(turns: float) -> void:
	grab(1, st.crank)
	var c: XRController3D = main.rig.hands[1].controller
	var a := st.crank.angle
	for k in roundi(turns * TAU / 9.0 / DT):
		a += 9.0 * DT
		c.global_position = st.crank.global_transform * Vector3(cos(a) * st.crank.radius, sin(a) * st.crank.radius, st.crank.grip_offset + 0.04)
		tick(DT)
	drop(1)


func bail(strokes: int) -> void:
	grab(1, st.pump)
	var c: XRController3D = main.rig.hands[1].controller
	for k in strokes:
		for v in [1.0, 0.0]:
			var a := deg_to_rad(lerpf(st.pump.min_degrees - 4, st.pump.max_degrees + 4, v))
			hand_to(1, st.pump.global_transform * (Basis(Vector3.RIGHT, a) * st.pump.arm), 0.35)
	drop(1)


func aim_dish() -> void:
	var tries := 0
	while absf(angle_difference(st.dish_angle(), main.brain.bearing)) > 0.2 and tries < 12:
		tries += 1
		var need := angle_difference(st.dish_angle(), main.brain.bearing)
		grab(0, st.dish)
		var c: XRController3D = main.rig.hands[0].controller
		var a := st.dish._hand_angle(main.rig.hands[0])
		if is_nan(a):
			a = 0.0
		var turn := clampf(-need * 3.0, -2.4, 2.4)
		for k in roundi(0.5 / DT):
			a += turn * DT / 0.5
			c.global_position = st.dish.global_transform * Vector3(cos(a) * st.dish.radius, sin(a) * st.dish.radius, 0)
			tick(DT)
		drop(0)


func random_gesture(rng: RandomNumberGenerator) -> BrainPhrase:
	var p := BrainPhrase.new()
	for i in rng.randi_range(1, 4):
		var knots := []
		for k in rng.randi_range(2, 4):
			knots.append(rng.randf_range(0.1, 0.9))
		var d := rng.randf_range(0.3, 1.0)
		p.add(0.2, d, BrainPhrase.curve(knots, d))
	return p


func play() -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = 3
	tick(4.0)
	note("shift starts")
	var heard: BrainPhrase = null
	var last: Array = [null]
	main.brain.said.connect(func(_k: String, p: BrainPhrase) -> void:
		if p != null:
			last[0] = p)
	if style != "idle":
		# put the phones on
		grab(0, st.phones)
		hand_to(0, main.rig.head_transform().origin + Vector3(-0.05, 0, 0), 0.6)
		tick(0.4)
		drop(0)
		check(st.phones_on, "headphones go on")
	var reported := -1
	while main.phase == Director.SHIFT and main.t < Director.SHIFT_LEN + 5.0:
		var minute := int(main.t / 60.0)
		if minute != reported:
			reported = minute
			note("minute %d" % minute)
		if style == "idle":
			tick(1.0)
			continue
		if st.line_damage[0] > 0.0 and st.valves[0].value > 0.04:
			work_valve(0, false)
		if st.line_damage[1] > 0.0 and st.valves[1].value > 0.04:
			work_valve(1, false)
		for i in 2:
			if st.line_damage[i] == 0.0 and st.valves[i].value < 0.5:
				work_valve(i, true)
		if st.water > 0.12:
			bail(4)
		if st.battery < 45.0:
			wind(12.0)
		aim_dish()
		if style == "rude":
			st.tone.set_value(1.0)
		if last[0] != null and rng.randf() < 0.55 and style != "rude":
			sing(last[0])
		else:
			sing(random_gesture(rng))
		tick(rng.randf_range(2.5, 5.0))
	note("shift over, phase %d" % main.phase)
	if main.phase == Director.ENDING or main.phase == Director.DROWNING:
		var guard := 0
		while main.phase != Director.DARK and guard < 200:
			tick(1.0)
			guard += 1
		note("dark")
		tick(12.0)
		note("next night: %d" % main.brain.night)


func report() -> void:
	print(stats)
	check(is_finite(st.battery) and is_finite(st.water) and is_finite(main.brain.distance), "nothing blew up")
	match style:
		"good":
			check(main.brain.night == 2, "a good listener gets through the night")
			check(stats.bursts >= 2, "the sea had a go (%d bursts)" % stats.bursts)
			check(stats.max_water < 0.6, "the water stayed manageable (%.2f)" % stats.max_water)
			check(stats.min_batt > 5.0, "the lights stayed on (%.0f)" % stats.min_batt)
			check(main.touched or main.brain.night == 2, "it came right up to the hull")
			check(int(stats.said.get("farewell", 0)) > 0, "it said goodbye")
		"rude":
			check(int(main.brain.counts.get("charge", 0)) + st_charges > 0, "it comes for you if you push it")
			check(int(stats.said.get("farewell", 0)) == 0, "no goodbye for you")
		"idle":
			check(stats.max_water > 0.3, "doing nothing floods the place")
