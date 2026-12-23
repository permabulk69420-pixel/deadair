class_name Boat
extends Sub
## The sub you sit in: handles, screen, lights, claw. Two handles, one knob, one pull.

signal pinged
signal lights_changed(on: bool)
signal took(item: Node3D)
signal stowed(item: Node3D)
signal let_slip(item: Node3D)

const DRIVE_AT := Vector3(-0.27, 1.10, -0.42)
const CLAW_AT := Vector3(0.27, 1.10, -0.42)
const PULL_AT := Vector3(0.16, 1.98, -0.30)
const KNOB_AT := Vector3(0.0, 0.90, -0.46)
const PING_SPEED := 42.0
const PING_REACH := 95.0
const B := 64
const R := 64

var drive: StickGrab
var claw: StickGrab
var pull: SliderGrab
var knob: StickGrab
var arm := Arm.new()
var rig: XRRig
var sound: Sound
var ocean: Ocean

var lights := false
var lamp := 0.0
var cabin := 1.0                 ## director can kill it
var air := 100.0
var hull := 100.0
var items: Array = []            ## what the claw can take
var basket: Array = []
var odd: Array = []              ## things that ring wrong on the sonar
var goal := Vector3.INF
var ping_age := 99.0
var ping_from := Vector3.ZERO
var drove := 0.0                 ## metres travelled by hand
var other := Vector4.ZERO        ## roaming light
var other_col := Vector3.ONE

var _parts := {}
var _sonar: ShaderMaterial
var _echo: Image
var _echo_tex: ImageTexture
var _scan := -1
var _scan_yaw := 0.0
var _beams: Array[MeshInstance3D] = []
var _pulled := false
var _pressed := false
var _needle_d := 0.0
var _hints := {}
var _hint_t := 0.0
var _flick := 1.0
var _rng := RandomNumberGenerator.new()


func setup(rig_: XRRig, sound_: Sound, ocean_: Ocean) -> void:
	rig = rig_
	sound = sound_
	ocean = ocean_
	bed = ocean.bed
	rig.grabs.auto = false
	if ResourceLoader.exists("res://sub/sub.glb"):
		var m := (load("res://sub/sub.glb") as PackedScene).instantiate() as Node3D
		add_child(m)
		_collect(m)
		CabinLook.apply(m)
	_controls()
	_screen()
	_lamps()
	arm.took.connect(_on_took)
	arm.dropped.connect(_on_dropped)
	bumped.connect(_on_bump)


func _collect(n: Node) -> void:
	for c in n.get_children():
		_parts[String(c.name)] = c
		_collect(c)


func part(n: String) -> Node3D:
	return _parts.get(n) as Node3D


func _stick(mesh: String, at: Vector3, box: Vector3, rod: Vector3) -> StickGrab:
	var g := StickGrab.new()
	g.reach_box = box
	g.rod_axis = rod
	g.handle_a = -rod * 0.045
	g.handle_b = rod * 0.045
	g.handle_radius = 0.017
	g.reach = 0.10
	var h := Node3D.new()
	h.name = "Handle"
	g.add_child(h)
	g.handle_node = h
	add_child(g)
	g.position = at
	_mesh_to(mesh, h, g)
	return g


func _mesh_to(mesh: String, holder: Node3D, g: Grabbable) -> void:
	var m := part(mesh)
	if m == null:
		m = MeshInstance3D.new()
		var c := CapsuleMesh.new()
		c.radius = 0.018
		c.height = 0.12
		(m as MeshInstance3D).mesh = c
		(m as MeshInstance3D).material_override = CabinLook.plain()
		holder.add_child(m)
	else:
		m.reparent(holder, true)
	if m is MeshInstance3D:
		g.add_highlight_mesh(m)
	for c in m.find_children("*", "MeshInstance3D", true, false):
		g.add_highlight_mesh(c)
	g.grabbed.connect(func(h: Hand) -> void: sound.event("GRAB", h.grab_point(), 0.4))


func _controls() -> void:
	drive = _stick("mv_drive", DRIVE_AT, Vector3(0.12, 0.12, 0.12), Vector3.UP)
	claw = _stick("mv_claw_master", CLAW_AT, Vector3(0.36, 0.34, 0.30), Vector3.UP)
	claw.spring_omega = 6.0
	claw.weight_omega = 40.0
	pull = SliderGrab.new()
	pull.axis = Vector3.DOWN
	pull.length = 0.10
	pull.spring_return = true
	pull.rod_axis = Vector3.RIGHT
	pull.handle_a = Vector3(-0.03, 0, 0)
	pull.handle_b = Vector3(0.03, 0, 0)
	pull.reach = 0.11
	var h := Node3D.new()
	h.name = "Handle"
	pull.add_child(h)
	pull.handle_node = h
	add_child(pull)
	pull.position = PULL_AT
	_mesh_to("mv_light_pull", h, pull)
	# grip the knob, or just shove it
	knob = _stick("mv_ping", KNOB_AT, Vector3(0.001, 0.025, 0.001), Vector3.RIGHT)
	knob.reach = 0.09
	knob.handle_a = Vector3.ZERO
	knob.handle_b = Vector3.ZERO
	knob.handle_radius = 0.035


func _screen() -> void:
	_echo = Image.create(B, R, false, Image.FORMAT_RGF)
	_echo_tex = ImageTexture.create_from_image(_echo)
	_sonar = ShaderMaterial.new()
	_sonar.shader = load("res://shaders/sonar.gdshader")
	_sonar.set_shader_parameter(&"echoes", _echo_tex)
	var s := part("scr_sonar") as MeshInstance3D
	if s:
		s.material_override = _sonar
	var g := part("glass") as MeshInstance3D
	if g:
		var m := ShaderMaterial.new()
		m.shader = load("res://shaders/glass.gdshader")
		g.material_override = m


func _lamps() -> void:
	for x in [-0.62, 0.62]:
		var c := CylinderMesh.new()
		c.top_radius = 0.07
		c.bottom_radius = 3.4
		c.height = 13.0
		c.cap_top = false
		c.cap_bottom = false
		c.radial_segments = 28
		c.rings = 5
		var mi := MeshInstance3D.new()
		mi.mesh = c
		var m := ShaderMaterial.new()
		m.shader = load("res://shaders/beam.gdshader")
		mi.material_override = m
		add_child(mi)
		# the cone runs down its own -Y: lay that along the lamp
		mi.transform = Transform3D(Basis(Vector3.RIGHT, deg_to_rad(90.0 - 9.0)), Vector3(x, 2.15, -0.75)) * Transform3D(Basis.IDENTITY, Vector3(0, -6.5, 0))
		_beams.append(mi)


# --- every frame ------------------------------------------------------------------

func tick(dt: float) -> void:
	var s := drive.steer()
	wish = Vector3(s.x, s.y, s.z)
	power = cabin
	step(dt)
	if drive.is_held():
		drove += speed() * dt
	rig.grabs.step(dt)
	_overhead()
	_ping(dt)
	_claw(dt)
	_light(dt)
	_gauges(dt)
	_linkage()
	_hint(dt)
	_feel()


func _overhead() -> void:
	if pull.value > 0.75 and not _pulled:
		_pulled = true
		set_lights(not lights)
	elif pull.value < 0.3:
		_pulled = false


func set_lights(on: bool) -> void:
	lights = on
	sound.event("LIGHT_SWITCH", global_transform * PULL_AT, 0.7, 1.0 if on else 0.0)
	lights_changed.emit(on)


func _ping(dt: float) -> void:
	ping_age += dt
	var pushed := knob.offset.y < -0.014 or knob.is_held()
	for h in rig.hands:
		if h.tracked and h.holding == null and h.grab_point().distance_to(knob.global_position) < 0.055:
			pushed = true
	if pushed and not _pressed and ping_age > 1.6 and cabin > 0.4:
		ping()
	_pressed = pushed
	if _scan >= 0:
		for i in 4:
			if _scan < B:
				_scan_column(_scan)
				_scan += 1
		_echo_tex.update(_echo)
		if _scan >= B:
			_scan = -1
	_sonar.set_shader_parameter(&"age", ping_age)
	_sonar.set_shader_parameter(&"power", cabin)
	var g := Vector3.ZERO
	if goal.is_finite():
		var l := global_transform.affine_inverse() * goal
		g = Vector3(clampf(atan2(l.x, -l.z), -1.0, 1.0), clampf(Vector2(l.x, l.z).length() / PING_REACH, 0.0, 1.0), 1.0)
	_sonar.set_shader_parameter(&"goal", g)
	var ring := ping_age * PING_SPEED
	RenderingServer.global_shader_parameter_set(&"pulse", Vector4(ping_from.x, ping_from.y, ping_from.z, ring if ring < 130.0 else 0.0))


func ping() -> void:
	ping_age = 0.0
	ping_from = global_transform * Vector3(0, 0.8, -1.2)
	_scan = 0
	_scan_yaw = yaw
	sound.event("PING", ping_from, 1.0)
	for h in rig.hands:
		h.pulse(0.35, 0.0, 0.06)
	pinged.emit()


## One bearing: what stands up out of the ground, and what isn't ground at all.
func _scan_column(b: int) -> void:
	var a := _scan_yaw - (float(b) / (B - 1) - 0.5) * 2.1
	var d := Vector3(-sin(a), 0, -cos(a))
	var last := bed.ground(ping_from.x, ping_from.z)
	var shadow := -INF
	for r in R:
		var dist := (r + 1.0) / R * PING_REACH
		var p := ping_from + d * dist
		var g := bed.ground(p.x, p.z)
		var up := (g - ping_from.y) / dist
		var v := 0.0
		var kind := 0.0
		if up > shadow:
			v = clampf((g - last) * 0.55 + 0.10, 0.0, 1.0)
			shadow = maxf(shadow, up - 0.12)
		if absf(g - ping_from.y) < 40.0:
			for lift: float in [2.0, 6.0]:
				var hit := bed.push_out(Vector3(p.x, maxf(g + lift, ping_from.y - 6.0), p.z), 1.2)
				if hit.depth > 0.0 and hit.what == 1:
					v = maxf(v, 0.85)
					kind = 0.45
					break
		for o in odd:
			if is_instance_valid(o) and Vector2(o.global_position.x - p.x, o.global_position.z - p.z).length() < 2.2:
				v = 1.0
				kind = 1.0
		_echo.set_pixel(b, r, Color(v * (1.0 - 0.45 * float(r) / R), kind, 0))
		last = g


func _claw(dt: float) -> void:
	var near: Array = items.filter(func(i: Variant) -> bool: return is_instance_valid(i) and i.global_position.distance_to(global_position) < 6.0)
	arm.step(dt, claw.offset, claw.is_held(), global_transform, near)
	var up := part("arm_upper")
	if up:
		_aim(up, Arm.SHOULDER, arm.elbow)
		_aim(part("arm_fore"), arm.elbow, arm.tip)
		var w := part("arm_wrist")
		if w:
			_aim(w, arm.tip, arm.tip + (arm.tip - arm.elbow).normalized() * 0.2)
		for i in 3:
			var c := part("claw_%d" % (i + 1))
			if c:
				if not c.has_meta(&"rest"):
					c.set_meta(&"rest", c.basis)
				c.basis = (c.get_meta(&"rest") as Basis) * Basis(Vector3.RIGHT, lerpf(0.7, 0.12 if arm.held else 0.0, arm.closed))
	if arm.held and is_instance_valid(arm.held):
		var t := global_transform
		arm.held.global_position = arm.held.global_position.lerp(t * (arm.tip + (arm.tip - arm.elbow).normalized() * 0.25), 1.0 - exp(-dt * 16.0))
	for i in basket.size():
		if is_instance_valid(basket[i]):
			var slot := Vector3((i % 3 - 1) * 0.21, 0.40 + 0.10 * float(int(i / 6.0)), -1.84 + 0.20 * float(int(i / 3.0) % 2))
			basket[i].global_position = global_transform * slot


func _aim(n: Node3D, a: Vector3, b: Vector3) -> void:
	if n == null:
		return
	var z := (a - b).normalized()
	var x := Vector3.UP.cross(z)
	x = Vector3.RIGHT if x.length() < 0.05 else x.normalized()
	n.global_transform = global_transform * Transform3D(Basis(x, z.cross(x), z), a)


func _on_took(i: Node3D) -> void:
	sound.event("CLAW_GRAB", i.global_position, 0.8)
	for h in claw.holders:
		h.pulse(0.7, 0.0, 0.08)
	took.emit(i)


func _on_dropped(i: Node3D, in_basket: bool) -> void:
	if in_basket:
		basket.append(i)
		items.erase(i)
		sound.event("CLAW_DROP", global_transform * Arm.BASKET, 0.8)
		stowed.emit(i)
	else:
		let_slip.emit(i)


func _on_bump(v: float, _n: Vector3, what: int) -> void:
	sound.event("BUMP", global_transform * Vector3(0, 0.8, -1.0), clampf(v / 5.0, 0.1, 1.0), 0.0 if what == 0 else 1.0)
	hull = maxf(0.0, hull - maxf(0.0, v - 2.0) * 3.0)
	for h in rig.hands:
		h.pulse(clampf(v / 4.0, 0.1, 1.0), 0.0, 0.12)


func _light(dt: float) -> void:
	var want := 1.0 if lights and cabin > 0.4 else 0.0
	if cabin < 0.95 and cabin > 0.05:
		_flick = _rng.randf_range(0.1, 1.0) if _rng.randf() < 0.4 else _flick
	else:
		_flick = 1.0
	lamp = move_toward(lamp, want, dt * 5.0)
	var t := global_transform
	var G := RenderingServer
	G.global_shader_parameter_set(&"sub_pos", t.origin)
	G.global_shader_parameter_set(&"sub_inv", Projection(t.affine_inverse()))
	G.global_shader_parameter_set(&"lamp_l", t * Vector3(-0.62, 2.15, -0.75))
	G.global_shader_parameter_set(&"lamp_r", t * Vector3(0.62, 2.15, -0.75))
	G.global_shader_parameter_set(&"lamp_dir", (t.basis * Vector3(0, -0.155, -0.988)).normalized())
	G.global_shader_parameter_set(&"lamp_pow", lamp * _flick)
	var y := t.origin.y
	var day := Vector3(0.55, 1.15, 1.25) * Vector3(exp(y * 0.05), exp(y * 0.028), exp(y * 0.022))
	G.global_shader_parameter_set(&"day_col", day * 1.5)
	var dark := 1.0 - clampf(exp(y * 0.02), 0.0, 1.0)
	G.global_shader_parameter_set(&"cabin_col", Vector3(1.0, 0.72, 0.42) * cabin * _flick * lerpf(0.55, 0.46, dark))
	G.global_shader_parameter_set(&"glow_col", Vector3(0.45, 0.95, 0.85) * cabin * _flick * 0.8)
	G.global_shader_parameter_set(&"other", other)
	G.global_shader_parameter_set(&"other_col", other_col)
	for b in _beams:
		b.visible = lamp > 0.01


func _turn(n: String, deg: float) -> void:
	var m := part(n)
	if m == null:
		return
	if not m.has_meta(&"rest"):
		m.set_meta(&"rest", m.basis)
	m.basis = (m.get_meta(&"rest") as Basis) * Basis(Vector3.BACK, deg_to_rad(-deg))


func _gauges(dt: float) -> void:
	air = maxf(30.0, air - dt * 0.035)          # about half gone after twenty-five minutes; it never runs out
	_needle_d = lerpf(_needle_d, depth(), 1.0 - exp(-dt * 4.0))
	_turn("mv_needle_depth", 270.0 * clampf(_needle_d / 400.0, 0.0, 1.0))
	_turn("mv_needle_air", 270.0 * clampf(air / 100.0, 0.0, 1.0))


## The metalwork that joins the handles to the sub.
const STALK := Vector3(-0.31, 0.775, -0.33)
const LINK_ROOT := Vector3(0.445, 0.765, -0.13)
const LINK := 0.28


func _strut(n: String, a: Vector3, b: Vector3, stretch := 0.0) -> void:
	var m := part(n)
	if m == null:
		return
	var y := (b - a).normalized()
	var x := y.cross(Vector3.BACK).normalized()
	var s := (b - a).length() / stretch if stretch > 0.0 else 1.0
	m.transform = Transform3D(Basis(x, y * s, x.cross(y)), a)


func _linkage() -> void:
	_strut("mv_drive_stalk", STALK, DRIVE_AT + drive.offset + Vector3(0, -0.068, 0), 0.2752)
	var w := CLAW_AT + claw.offset + Vector3(0, -0.09, 0)
	var d := w - LINK_ROOT
	var l := clampf(d.length(), 0.02, LINK * 1.99)
	var ax := d.normalized()
	var out := Vector3(1.0, -0.6, 0.2)
	out = (out - ax * out.dot(ax)).normalized()
	var e := LINK_ROOT + ax * l * 0.5 + out * sqrt(maxf(LINK * LINK - l * l * 0.25, 0.0))
	_strut("mv_claw_link1", LINK_ROOT, e)
	_strut("mv_claw_link2", e, w)


## Make something glow until you've taken hold of it.
func hint(what: String, on := true) -> void:
	_hints.clear()
	if on:
		_hints[what] = true


func _hint(dt: float) -> void:
	_hint_t += dt
	var all := {"drive": drive, "claw": claw, "pull": pull, "knob": knob}
	for k in all:
		var g: Grabbable = all[k]
		if _hints.has(k):
			var a := 0.9 + 0.8 * sin(_hint_t * 4.2)
			for m in g._highlight_meshes:
				m.set_instance_shader_parameter(&"highlight", a)
			if g.is_held():
				_hints.erase(k)
		else:
			for m in g._highlight_meshes:
				m.set_instance_shader_parameter(&"highlight", g.highlight)


func _feel() -> void:
	for h in rig.hands:
		var a := 0.0
		if drive.holders.has(h):
			a = 0.03 + 0.10 * clampf(wish.length(), 0.0, 1.0) * strain
		elif claw.holders.has(h):
			a = clampf(arm.moving * 0.05, 0.0, 0.10)
		h.set_rumble(a if cabin > 0.3 else 0.0, 70.0)
