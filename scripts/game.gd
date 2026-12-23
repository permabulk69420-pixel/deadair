class_name Game
extends Node3D
## The first dive. A list of moments; each one waits for you, and has something to say if you're stuck.

var rig: XRRig
var sound: Sound
var radio: Radio
var ocean: Ocean
var boat: Boat
var beasts: Beasts

var t := 0.0
var beat := -1
var beat_t := 0.0
var beats: Array[Dictionary] = []
var paused := false
var started := false
var facts := {}
var trail: Array[Vector3] = []
var home := Vector3(0, -10, 0)
var _nagged := 0
var _dark := 0.0
var _soon: Array = []
var _bump_cool := 0.0
var _mood := 0.0
var _rng := RandomNumberGenerator.new()
var _groan := 12.0


func _ready() -> void:
	_rng.randomize()
	sound = Sound.new()
	add_child(sound)
	ocean = Ocean.new()
	add_child(ocean)
	ocean.build()
	boat = Boat.new()
	add_child(boat)
	rig = XRRig.new()
	boat.add_child(rig)
	rig.fade_to(1.0)
	boat.setup(rig, sound, ocean)
	beasts = Beasts.new()
	add_child(beasts)
	beasts.setup(sound, ocean, boat)
	radio = Radio.new()
	add_child(radio)
	radio.open(sound)
	_marks()
	_script()
	boat.bumped.connect(func(v: float, _n: Vector3, _w: int) -> void:
		if v > 2.4 and _bump_cool <= 0.0 and not radio.busy() and beat < _index("dead"):
			_bump_cool = 60.0
			radio.say("bump1"))
	boat.took.connect(func(i: Node3D) -> void: facts["took_" + String(i.get_meta(&"what", "thing"))] = true)
	boat.stowed.connect(_on_stowed)
	boat.pinged.connect(func() -> void: facts.pinged = true)
	boat.lights_changed.connect(func(on: bool) -> void: facts.lit = on)
	rig.ready_to_play.connect(begin, CONNECT_ONE_SHOT)
	rig.focus_lost.connect(func() -> void: _pause(true))
	rig.focus_gained.connect(func() -> void: _pause(false))


func _pause(on: bool) -> void:
	paused = on
	sound.paused(on)


func _v(k: String, other: Vector3) -> Vector3:
	var m: Variant = ocean.marks.get(k)
	if m is Vector3:
		return m
	if m is Dictionary and m.has("pos"):
		m = m.pos
	if m is Array and m.size() >= 3 and not m[0] is Array:
		return Vector3(m[0], m[1], m[2])
	return other


func _marks() -> void:
	home = _v("start", Vector3(0, -10, 0))
	var b: Variant = ocean.marks.get("buoys", [])
	if b is Array:
		for p in b:
			trail.append(Vector3(p[0], p[1], p[2]))
	for u in ocean.urchins:
		u.set_meta(&"what", "urchin")
		boat.items.append(u)
	if ResourceLoader.exists("res://sub/items.glb"):
		var root := (load("res://sub/items.glb") as PackedScene).instantiate() as Node3D
		add_child(root)
		for n in ["recorder", "piece", "ship_hull"]:
			var m := root.find_child(n, true, false) as Node3D
			if m:
				m.reparent(self, false)
				set_meta(StringName(n), m)
				for mi in ([m] if m is MeshInstance3D else []) + m.find_children("*", "MeshInstance3D", true, false):
					AlienLook.dress(mi, n)
				if n == "piece":
					m.scale = Vector3.ONE * 1.5
					AlienLook.glow(m, 5.0)
		root.queue_free()
	_item("recorder", _v("pt_recorder", Vector3(25, -108, -290)), 0.22)
	_item("piece", _v("pt_piece", Vector3(25, -116, -286)), 0.26)
	var bones := _v("whale", Vector3(-70, -116, -265))
	var near := bones + Vector3(5.0, 0, 6.5)
	near.y = ocean.bed.ground(near.x, near.z) + 0.55
	_item("beacon", near, 0.24)
	if has_meta(&"ship_hull"):
		(get_meta(&"ship_hull") as Node3D).global_position = Vector3(home.x + 6.0, 0.0, home.z + 14.0)


func _item(n: String, at: Vector3, size: float) -> void:
	var m: Node3D
	if has_meta(StringName(n)):
		m = get_meta(StringName(n))
	else:
		var mi := MeshInstance3D.new()
		if n == "beacon" and ocean.buoy:
			mi.mesh = ocean.buoy
			mi.scale = Vector3.ONE * 0.42
			for i in mi.mesh.get_surface_count():
				mi.set_surface_override_material(i, ocean.blinker())
		else:
			mi.mesh = BoxMesh.new()
			(mi.mesh as BoxMesh).size = Vector3.ONE * 0.32
			mi.material_override = ocean.thing("rust")
		add_child(mi)
		set_meta(StringName(n), mi)
		m = mi
	m.set_meta(&"what", n)
	m.set_meta(&"size", size)
	m.global_position = at


func thing(n: String) -> Node3D:
	return get_meta(StringName(n)) as Node3D if has_meta(StringName(n)) else null


# --- the dive ----------------------------------------------------------------------

func _script() -> void:
	beats = [
		{"id": "wake", "enter": func() -> void:
			rig.fade_to(0.0, 4.0)
			radio.say("radio1"),
			"until": func() -> bool: return beat_t > 4.0 and not radio.busy()},
		{"id": "drive", "enter": func() -> void:
			radio.say("drive1")
			radio.say("squeeze1")
			boat.hint("drive"),
			"until": func() -> bool: return boat.drove > 7.0, "nag": ["drive1b", "squeeze1"], "after": 14.0},
		{"id": "buoy", "enter": func() -> void:
			radio.say("turn1")
			radio.say("drive2")
			radio.say("buoy1")
			_lead(1),
			"until": func() -> bool: return _passed(1), "nag": ["buoy1b", "nag_look"], "after": 28.0},
		{"id": "shallows", "enter": func() -> void:
			radio.say("shallows1")
			_lead(2),
			"until": func() -> bool: return _passed(2) or _near_urchin(12.0), "nag": ["buoy1b"], "after": 40.0},
		{"id": "sample", "enter": func() -> void:
			radio.say("sample1")
			boat.goal = _urchin_at(),
			"until": func() -> bool: return _near_urchin(4.2) or facts.has("took_urchin"), "nag": ["nag_look"], "after": 45.0, "give_up": 90.0},
		{"id": "claw", "enter": func() -> void:
			radio.say("sample1b")
			radio.say("sample2")
			boat.hint("claw"),
			"until": func() -> bool: return facts.has("took_urchin"), "nag": ["sample2"], "after": 25.0, "give_up": 110.0},
		{"id": "stow", "enter": func() -> void:
			if facts.has("took_urchin"):
				radio.say("sample3"),
			"until": func() -> bool: return facts.has("stow_urchin") or not facts.has("took_urchin"), "nag": ["sample3"], "after": 22.0, "give_up": 80.0},
		{"id": "more", "enter": func() -> void:
			if facts.has("stow_urchin"):
				radio.say("sample_more"),
			"until": func() -> bool:
				boat.goal = _urchin_at()
				return _count("urchin") >= 3 or not facts.has("stow_urchin"), "nag": ["sample2", "sample3"], "after": 40.0, "give_up": 150.0},
		{"id": "whale", "enter": func() -> void:
			if facts.has("stow_urchin"):
				radio.say("sample_ok")
			beasts.whale_pass(boat.global_position, boat.yaw)
			_lead(4),
			"until": func() -> bool: return beat_t > 9.0},
		{"id": "whale2", "enter": func() -> void:
			radio.say("whale1"),
			"until": func() -> bool: return beat_t > 13.0},
		{"id": "edge", "enter": func() -> void:
			radio.say("whale2")
			_lead(-1),
			"until": func() -> bool: return _at_edge(), "nag": ["buoy1b", "nag_look"], "after": 45.0},
		{"id": "over", "enter": func() -> void:
			radio.say("edge1"),
			"until": func() -> bool: return boat.depth() > 58.0, "nag": ["edge1"], "after": 30.0},
		{"id": "lights", "enter": func() -> void:
			if not boat.lights:
				radio.say("lights1")
				boat.hint("pull"),
			"until": func() -> bool: return boat.lights, "nag": ["lights1b"], "after": 14.0},
		{"id": "job", "enter": func() -> void:
			radio.say("job1")
			_lead(-1),
			"until": func() -> bool: return boat.depth() > 98.0 and beat_t > 10.0, "nag": ["buoy1b"], "after": 45.0},
		{"id": "ping", "enter": func() -> void:
			facts.erase("pinged")
			radio.say("beacon1")
			radio.say("ping1")
			boat.hint("knob")
			boat.goal = _at("beacon"),
			"until": func() -> bool: return facts.has("pinged"), "nag": ["ping1"], "after": 18.0},
		{"id": "bones", "enter": func() -> void: radio.say("mark1"),
			"until": func() -> bool: return _to("beacon") < 24.0, "nag": ["mark1", "ping1"], "after": 45.0, "give_up": 200.0},
		{"id": "beacon", "enter": func() -> void:
			radio.say("bones1")
			radio.say("beacon2")
			boat.goal = _at("beacon")
			sound.event("WHALE", _at("beacon") + Vector3(0, 60, 40), 0.25, 1.0)
			boat.items.append(thing("beacon")),
			"until": func() -> bool: return facts.has("stow_beacon"), "nag": ["beacon2", "sample3"], "after": 30.0, "give_up": 180.0},
		{"id": "onward", "enter": func() -> void:
			if facts.has("stow_beacon"):
				radio.say("beacon_ok")
			radio.say("wreckway1")
			boat.goal = _at("recorder"),
			"until": func() -> bool: return beat_t > 2.0},
		{"id": "find", "enter": func() -> void: pass,
			"until": func() -> bool: return _to("recorder") < 34.0, "nag": ["mark1", "ping1"], "after": 40.0},
		{"id": "wreck", "enter": func() -> void:
			radio.say("wreck1")
			radio.say("wreck2")
			sound.event("STEEL_GROAN", _at("recorder"), 0.9)
			boat.items.append(thing("recorder")),
			"until": func() -> bool: return facts.has("took_recorder") or _to("recorder") < 5.0, "nag": ["wreck2"], "after": 45.0},
		{"id": "recorder", "enter": func() -> void:
			radio.say("recorder1")
			boat.hint("claw"),
			"until": func() -> bool: return facts.has("stow_recorder"), "nag": ["sample3", "recorder1"], "after": 28.0},
		{"id": "hull", "enter": func() -> void:
			sound.event("CHIME", boat.global_transform * Vector3(0, 1, -0.6), 0.7)
			radio.say("recorder_ok")
			boat.odd.append(thing("piece"))
			boat.goal = _at("piece"),
			"until": func() -> bool: return _to("piece") < 11.0 and beat_t > 5.0, "nag": ["recorder_ok"], "after": 45.0},
		{"id": "hole", "enter": func() -> void:
			radio.say("hole1")
			radio.say("piece1")
			boat.items.append(thing("piece")),
			"until": func() -> bool: return facts.has("took_piece"), "nag": ["piece1"], "after": 30.0},
		{"id": "piece", "enter": func() -> void:
			radio.cut_in("piece2")
			sound.event("MACHINE_CALL", _at("piece"), 0.25),
			"until": func() -> bool: return beat_t > 4.5},
		{"id": "dead", "enter": func() -> void:
			radio.hush()
			sound.event("POWER_DOWN", boat.global_transform * Vector3(0, 1, 0), 1.0)
			boat.goal = Vector3.INF
			boat.hold = true
			boat.set_lights(false)
			_dark = 1.0
			# no power, no trim: she floats up out of the hold on her own
			boat.drift = _v("lookout", Vector3(22, -106.5, -282))
			var to := beasts.pit - boat.drift
			boat.drift_yaw = atan2(-to.x, -to.z)
			radio.say("dead1"),
			"until": func() -> bool: return beat_t > 9.0},
		{"id": "wakes", "enter": func() -> void:
			beasts.wake()
			sound.event("MACHINE_CALL", beasts.pit, 1.0),
			"until": func() -> bool: return beat_t > 13.0},
		{"id": "seek", "enter": func() -> void:
			radio.say("back1")
			radio.say("back2")
			beasts.seek(boat.global_position),
			"until": func() -> bool: return beasts.passed() or beat_t > 75.0},
		{"id": "wait", "enter": func() -> void:
			radio.say("hide1"),
			"until": func() -> bool: return beat_t > 6.0},
		{"id": "go", "enter": func() -> void:
			_dark = 0.0
			boat.hold = false
			boat.drift = Vector3.INF
			if not facts.has("stow_piece"):
				boat.arm.held = null
				boat._on_dropped(thing("piece"), true)
			sound.event("POWER_UP", boat.global_transform * Vector3(0, 1, 0), 0.9)
			radio.say("go1")
			boat.hint("drive")
			boat.goal = home,
			"until": func() -> bool: return boat.depth() < 62.0, "nag": ["go1"], "after": 40.0},
		{"id": "home", "enter": func() -> void:
			beasts.lose()
			radio.say("home1")
			boat.goal = home
			# something on the way up: it calls once behind you, and later something kinder answers
			_later(9.0, func() -> void: sound.event("MACHINE_CALL", beasts.pit, 0.7))
			_later(20.0, func() -> void: beasts.whale_pass(boat.global_position, boat.yaw)),
			"until": func() -> bool: return boat.global_position.distance_to(home) < 16.0, "nag": ["buoy1b"], "after": 70.0},
		{"id": "end", "enter": func() -> void:
			radio.say("home2"),
			"until": func() -> bool: return beat_t > 3.0 and not radio.busy()},
		{"id": "black", "enter": func() -> void: rig.fade_to(1.0, 5.0),
			"until": func() -> bool: return beat_t > 10.0},
		{"id": "free", "enter": func() -> void:
			# the story's done for today; the sea's still there
			boat.place(home, 0.0)
			boat.goal = Vector3.INF
			rig.fade_to(0.0, 4.0),
			"until": func() -> bool: return false},
	]


func _index(id: String) -> int:
	for i in beats.size():
		if beats[i].id == id:
			return i
	return 9999


func _on_stowed(i: Node3D) -> void:
	facts["stow_" + String(i.get_meta(&"what", "thing"))] = true
	sound.event("CHIME", boat.global_transform * Vector3(0, 1, -0.6), 0.5)


func _count(what: String) -> int:
	var n := 0
	for i in boat.basket:
		if is_instance_valid(i) and i.get_meta(&"what", "") == what:
			n += 1
	return n


## Things worth a word the first time you see them.
const SIGHTS := {"find_turtle": [Vector3(-3, -14, -48), 16.0], "find_arch": [Vector3(2.5, -27, -79), 24.0], "find_manta": [Vector3(4, -15, -112), 20.0],
	"find_jelly": [Vector3(6, -34, -190), 24.0], "find_deepjelly": [Vector3(4, -92, -248), 22.0], "find_squid": [Vector3(20, -98, -262), 16.0]}


func _notice() -> void:
	if radio.busy() or beat >= _index("hole") or beat < _index("shallows") or beats[beat].id in ["claw", "stow", "more", "whale", "whale2"]:
		return
	for k: String in SIGHTS:
		if facts.has(k) or boat.global_position.distance_to(SIGHTS[k][0]) > SIGHTS[k][1]:
			continue
		facts[k] = true
		sound.event("CHIME", boat.global_transform * Vector3(0, 1, -0.6), 0.35, 1.0)
		radio.say(k)
		return
	if not facts.has("hover1") and beat_t > 20.0 and boat.drove > 60.0 and boat.drive.is_held() and beat > _index("shallows"):
		facts.hover1 = true
		radio.say("hover1")


func _to(n: String) -> float:
	return (boat.global_transform * Vector3(0, 1.0, -1.6)).distance_to(_at(n))


func _at(n: String) -> Vector3:
	return thing(n).global_position


func _urchin_at() -> Vector3:
	var best := Vector3.INF
	var bd := INF
	for u in ocean.urchins:
		if u in boat.basket:
			continue
		var d := u.global_position.distance_to(boat.global_position)
		if d < bd:
			bd = d
			best = u.global_position
	return best


func _near_urchin(d: float) -> bool:
	var u := _urchin_at()
	return u.is_finite() and u.distance_to(boat.global_transform * Vector3(0, 0.8, -1.6)) < d


## Point the way along the lights. -1: the next one ahead of you.
func _lead(i: int) -> void:
	facts.lead = i


func _next_light() -> Vector3:
	if trail.is_empty():
		return Vector3.INF
	var want: int = facts.get("lead", -1)
	if want >= 0:
		return trail[mini(want, trail.size() - 1)]
	var best := 0
	for i in trail.size():
		if trail[i].distance_to(boat.global_position) < trail[best].distance_to(boat.global_position):
			best = i
	return trail[mini(best + 1, trail.size() - 1)]


func _passed(i: int) -> bool:
	if trail.is_empty():
		return beat_t > 5.0
	i = mini(i, trail.size() - 1)
	return trail[i].distance_to(boat.global_position) < 13.0 or boat.global_position.z < trail[i].z - 4.0


func _at_edge() -> bool:
	return boat.global_position.z < -168.0


func begin() -> void:
	started = true
	boat.place(home, 0.0)
	_next()


func _next() -> void:
	beat += 1
	beat_t = 0.0
	_nagged = 0
	if beat < beats.size():
		beats[beat].enter.call()
	else:
		beat = beats.size()


func _process(delta: float) -> void:
	if started and not paused:
		step(minf(delta, 0.05))


func _later(secs: float, what: Callable) -> void:
	_soon.append([t + secs, what])


func step(dt: float) -> void:
	t += dt
	for s: Array in _soon.duplicate():
		if t >= s[0]:
			_soon.erase(s)
			(s[1] as Callable).call()
	beat_t += dt
	_bump_cool -= dt
	boat.cabin = move_toward(boat.cabin, 1.0 - _dark, dt * (0.8 if _dark < 0.5 else 1.6))
	boat.tick(dt)
	ocean.tick(dt, rig.head_transform().origin)
	beasts.tick(dt)
	radio.tick(dt)
	if beat >= 0 and beat < beats.size():
		var b := beats[beat]
		if b.id in ["buoy", "shallows", "whale", "whale2", "edge", "over", "job"]:
			boat.goal = _next_light()
		# let her finish the sentence, unless something's happening that won't wait
		var talking: bool = radio.busy() and not b.id in ["hole", "piece", "dead", "sample", "claw", "seek", "wakes", "whale", "whale2"]
		if (b.until.call() and not talking) or beat_t > float(b.get("give_up", INF)):
			_next()
		elif b.has("nag") and not radio.busy() and beat_t > float(b.after) * (_nagged + 1) and _nagged < 4:
			var lines: Array = b.nag
			radio.say(lines[_nagged % lines.size()])
			_nagged += 1
	_notice()
	_point()
	_hear(dt)


## A small light on whatever she's asked you to pick up.
var _glint: MeshInstance3D


func _point() -> void:
	if _glint == null:
		_glint = MeshInstance3D.new()
		var q := QuadMesh.new()
		q.size = Vector2.ONE * 2.0
		_glint.mesh = q
		var m := ShaderMaterial.new()
		m.shader = load("res://shaders/glint.gdshader")
		_glint.material_override = m
		_glint.extra_cull_margin = 2.0
		add_child(_glint)
	var at := Vector3.INF
	if boat.arm.held == null and beat < beats.size():
		match beats[beat].id:
			"sample", "claw", "more":
				at = _urchin_at()
			"beacon", "recorder":
				at = _at(beats[beat].id)
			"wreck":
				at = _at("recorder")
			"hole":
				at = _at("piece")
	_glint.visible = at.is_finite()
	if _glint.visible:
		_glint.global_position = at
		(_glint.material_override as ShaderMaterial).set_shader_parameter(&"show", 1.0)


func _hear(dt: float) -> void:
	var s := boat.global_transform
	sound.cabin = s
	sound.put(&"set_listener", [rig.head_transform()])
	sound.put(&"set_cabin", [s])
	sound.put(&"set_depth", [boat.depth()])
	sound.put(&"set_speed", [boat.speed()])
	var c := boat.cabin
	sound.loop("CABIN_HUM", s * Vector3(0, 0.8, 0.5), c, c)
	sound.loop("AIR", s * Vector3(-0.2, 1.1, 0.5), 1.0, 0.0)
	sound.loop("SONAR_IDLE", s * Vector3(0, 0.98, -0.6), 0.5 * c)
	sound.loop("THRUSTER", s * Vector3(0, 0.6, 1.4), clampf(boat.wish.length() * 0.9, 0.0, 1.0) * c, clampf(-boat.wish.z + absf(boat.wish.y) * 0.5 + absf(boat.wish.x) * 0.3, -1.0, 1.0), clampf(boat.strain * 2.0, 0.0, 1.0))
	sound.loop("WATER_RUSH", s * Vector3(0, 1.4, -1.2), 0.65 * clampf(boat.speed() / Sub.AHEAD, 0.0, 1.0), clampf(boat.speed() / Sub.AHEAD, 0.0, 1.0))
	sound.loop("ARM_SERVO", s * boat.arm.tip, clampf(boat.arm.moving * 0.5, 0.0, 1.0) * c, clampf(boat.arm.moving * 0.4, 0.0, 1.0))
	sound.loop("RADIO_LINE", s * Vector3(0.3, 1.9, 0.2), 0.35 if radio.now != "" and not radio.now in ["back1", "back2", "hide1", "go1"] else 0.0)
	var dread := clampf((boat.depth() - 40.0) / 90.0, 0.0, 1.0)
	if beat >= _index("dead"):
		dread = 1.0
	_mood = lerpf(_mood, dread, 1.0 - exp(-dt * 0.2))
	sound.put(&"set_music", [_mood, 0.55])
	_groan -= dt
	if _groan <= 0.0:
		_groan = _rng.randf_range(14.0, 34.0)
		if boat.depth() > 60.0:
			sound.event("HULL_GROAN" if _rng.randf() < 0.6 else "GLASS_TICK", s * Vector3(_rng.randf_range(-1, 1), 1.6, _rng.randf_range(-1, 0.5)), _rng.randf_range(0.2, 0.6))
		elif _rng.randf() < 0.5:
			sound.event("FISH_BURST" if _rng.randf() < 0.6 else "DOLPHIN_CLICKS", s * Vector3(_rng.randf_range(-30, 30), _rng.randf_range(0, 8), -25), 0.4)
