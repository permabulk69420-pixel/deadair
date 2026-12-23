class_name Station
extends Node3D
## The room: what you can take hold of, what the needles say, power and water.
## It doesn't know about the creature beyond what the instruments pick up.

signal burst(line: int)
signal sealed(line: int)

const PAPER_COLS := 512
const COLS_PER_S := 40.0
const COLS_SHOWN := 480.0
const VOICE_LEN := 0.42
const SCOPE_RANGE := 340.0
const HULL_R := 1.35

# grabbables
var voice: SliderGrab
var tone: SliderGrab
var dish: RotaryGrab
var crank: RotaryGrab
var valves: Array[RotaryGrab] = []
var pump: LeverGrab
var phones: HeadsetGrab

# state
var battery := 62.0
var water := 0.0
var line_damage := [0.0, 0.0]
var dead := false                 ## no main power
var shake := 0.0
var lamp_on := 1.0                ## director can dim the lamp
var voice_on := false
var voice_p := 0.0
var phones_on := false
var hydro := 0.0                  ## how well the dish hears the creature
var rescue_seal := 0.0            ## something is lying across the leaks

var sound: Sound
var rig: XRRig

var _parts := {}
var _paper: ShaderMaterial
var _scope: ShaderMaterial
var _water_mat: ShaderMaterial
var _water_mesh: MeshInstance3D
var _hist: Image
var _hist_tex: ImageTexture
var _head := 0.0
var _scroll := 0.0
var _hist_dirty := false
var _echo: Array[Vector4] = []
var _echo_t := 0.0
var _echo_i := 0
var _lamp_ang := Vector2.ZERO
var _lamp_vel := Vector2.ZERO
var _flick := 1.0
var _flick_t := 0.0
var _lamp_warm := 0.0
var _t := 0.0
var _phones_a := 0.0
var _needle_batt := 0.0
var _needle_batt_v := 0.0
var _needle_range := 1.0
var _range_heard := 99.0
var _pump_level := 0.0
var _dynamo := 0.0
var _voice_level := 0.0
var _spray: Array[GPUParticles3D] = []
var _dust: GPUParticles3D
var _leak_pos := [Vector3(1.0, 1.6, 0.55), Vector3(-1.0, 1.45, 0.55)]
var _bulb := Vector3(0.22, 2.0, 0.4)
var _emerg := Vector3(1.18, 2.0, 0.2)
var _scrape := 0.0
var _it_p := 0.5
var _it_ink := 0.0
var _it_rough := 0.0
var _meta := {}
var _rng := RandomNumberGenerator.new()
var _handles_ready := false
var clock_frac := 0.0             ## 0..1 through the shift (midnight to six)


static func at(yaw_deg: float, r: float, y: float) -> Vector3:
	var a := deg_to_rad(yaw_deg)
	return Vector3(r * sin(a), y, -r * cos(a))


func setup(rig_: XRRig, sound_: Sound) -> void:
	rig = rig_
	sound = sound_
	_rng.randomize()
	_load_meta()
	var scene := load("res://models/station.glb") as PackedScene
	var root := scene.instantiate() as Node3D
	add_child(root)
	_collect(root)
	_ensure()
	_materials(root)
	_controls()
	_instruments()
	_effects()
	_handles_ready = true


func _load_meta() -> void:
	var f := FileAccess.open("res://models/station_meta.json", FileAccess.READ)
	if f:
		var d: Variant = JSON.parse_string(f.get_as_text())
		if d is Dictionary:
			_meta = d


func _collect(n: Node) -> void:
	for c in n.get_children():
		_parts[String(c.name)] = c
		_collect(c)


## If the model ever lacks a part, stand something in its place so the controls still work.
func _ensure() -> void:
	var tilt := deg_to_rad(35)
	var spots := {
		"mv_voice_handle": [20, 0.68, 1.0, 0.0], "mv_tone_handle": [-38, 0.66, 1.02, 0.0],
		"mv_dish_wheel": [-72, 0.62, 1.02, tilt], "mv_crank": [72, 0.66, 1.08, 0.0],
		"mv_valve_a": [135, 0.78, 1.25, 0.0], "mv_valve_b": [-135, 0.78, 1.05, 0.0],
		"mv_pump": [180, 1.05, 1.0, 0.0], "mv_headphones": [-40, 0.8, 1.52, 0.0]}
	for n in spots:
		if _parts.has(n):
			continue
		push_error("station model lacks " + n)
		var s: Array = spots[n]
		var m := Node3D.new()
		m.name = n
		add_child(m)
		var p := at(s[0], s[1], s[2])
		m.global_position = p
		if n.contains("wheel") or n.contains("valve") or n == "mv_crank":
			var y := Vector3(-p.x, 0, -p.z).normalized()
			y = (y * cos(s[3]) + Vector3.UP * sin(s[3])).normalized()
			var x := Vector3.UP.cross(y).normalized()
			m.global_basis = Basis(x, y, x.cross(y))
		_parts[n] = m


func part(n: String) -> Node3D:
	return _parts.get(n) as Node3D


# --- controls -------------------------------------------------------------------

func _hold(g: Grabbable, meshes: Array) -> void:
	for m in meshes:
		if m is MeshInstance3D:
			g.add_highlight_mesh(m)
		if m:
			for c in (m as Node).find_children("*", "MeshInstance3D", true, false):
				g.add_highlight_mesh(c)
	g.grabbed.connect(func(h: Hand) -> void: sound.event("GRAB", h.grab_point(), 0.4))


## Hang an existing mesh under `holder`, leaving it exactly where it is.
func _hang(mesh: Node3D, holder: Node3D) -> void:
	if mesh:
		mesh.reparent(holder, true)


func _slider(mesh_name: String, pos: Vector3, axis: Vector3, rod: Vector3, length: float) -> SliderGrab:
	var s := SliderGrab.new()
	s.axis = axis
	s.length = length
	s.rod_axis = rod
	var h := Node3D.new()
	h.name = "Handle"
	s.add_child(h)
	s.handle_node = h
	add_child(s)
	s.global_position = pos
	var m := part(mesh_name)
	if m:
		m.reparent(h, true)
		m.position = Vector3.ZERO
	return s


func _rotary(mesh_name: String, mode: RotaryGrab.Mode, radius: float) -> RotaryGrab:
	var m := part(mesh_name)
	var r := RotaryGrab.new()
	r.mode = mode
	r.radius = radius
	var spin := Node3D.new()
	spin.name = "Spin"
	r.add_child(spin)
	r.spin_node = spin
	add_child(r)
	var z := m.global_basis.y.normalized()
	if z.dot(-Vector3(m.global_position.x, 0, m.global_position.z)) < 0.0:
		z = -z            # always faces the player
	var x := Vector3.UP.cross(z).normalized()
	if mode == RotaryGrab.Mode.CRANK:
		var grip := part("mv_crank_grip")
		if grip:
			var d := grip.global_position - m.global_position
			d -= z * d.dot(z)
			x = d.normalized()
			r.radius = d.length()
			r.grip_offset = (grip.global_position - m.global_position).dot(z)
	r.global_transform = Transform3D(Basis(x, z.cross(x), z), m.global_position)
	_hang(m, spin)
	return r


func _controls() -> void:
	# VOICE
	var vy := at(20, 0.68, 1.0)
	voice = _slider("mv_voice_handle", vy, Vector3.UP, Vector3(cos(deg_to_rad(20)), 0, sin(deg_to_rad(20))), VOICE_LEN)
	voice.handle_a = Vector3(-0.045, 0, 0).rotated(Vector3.UP, deg_to_rad(-20))
	voice.handle_b = -voice.handle_a
	voice.reach = 0.085
	voice.weight_omega = 38.0
	voice.detent_values = PackedFloat32Array([0.25, 0.5, 0.75])
	voice.start_value = 0.4
	voice.set_value(0.4)
	_hold(voice, [part("mv_voice_handle")])
	voice.end_stop.connect(func(_e: int, sp: float) -> void: sound.event("CLUNK", voice.handle_node.global_position, clampf(sp * 0.2, 0.05, 0.6)))

	# TONE
	var tan := Vector3(cos(deg_to_rad(-38)), 0, sin(deg_to_rad(-38)))
	var c := at(-38, 0.66, 1.02)
	var tm := part("mv_tone_handle")
	if tm:
		c = Vector3(c.x, tm.global_position.y, c.z)
	tone = _slider("mv_tone_handle", c - tan * 0.09, tan, Vector3.UP, 0.18)
	tone.handle_a = Vector3(0, -0.01, 0)
	tone.handle_b = Vector3(0, 0.05, 0)
	tone.reach = 0.06
	tone.weight_omega = 30.0
	tone.detent_values = PackedFloat32Array([0.5])
	tone.start_value = 0.12
	tone.set_value(0.12)
	_hold(tone, [tm])
	tone.end_stop.connect(func(_e: int, sp: float) -> void: sound.event("CLUNK", tone.handle_node.global_position, clampf(sp * 0.15, 0.05, 0.5)))

	# DISH
	dish = _rotary("mv_dish_wheel", RotaryGrab.Mode.WHEEL, 0.128)
	dish.detent_degrees = 15.0
	dish.friction = 1.6
	dish.reach = 0.06
	dish.detent.connect(func(_i: int) -> void: sound.event("RATCHET", dish.global_position, 0.25))
	_hold(dish, [part("mv_dish_wheel")])

	# DYNAMO
	crank = _rotary("mv_crank", RotaryGrab.Mode.CRANK, 0.13)
	crank.grip_length = 0.09
	crank.friction = 0.9
	crank.dry_friction = 0.8
	crank.reach = 0.08
	_hold(crank, [part("mv_crank")])

	# VALVES: open at 0, shut a turn and a half clockwise
	for n in ["mv_valve_a", "mv_valve_b"]:
		var v := _rotary(n, RotaryGrab.Mode.WHEEL, 0.09)
		v.limited = true
		v.min_turns = -1.5
		v.max_turns = 0.0
		v.detent_degrees = 30.0
		v.friction = 9.0
		v.dry_friction = 8.0
		v.reach = 0.06
		v.set_turns(0.0)
		v.detent.connect(func(_i: int) -> void: sound.event("RATCHET", v.global_position, 0.35, 1.0))
		v.end_stop.connect(func(_e: int, _s: float) -> void: sound.event("CLUNK", v.global_position, 0.5))
		_hold(v, [part(n)])
		valves.append(v)

	# PUMP
	var pm := part("mv_pump")
	pump = LeverGrab.new()
	var arm := Node3D.new()
	arm.name = "Arm"
	pump.add_child(arm)
	pump.arm_node = arm
	pump.arm = Vector3(0, 0, -0.35)
	pump.min_degrees = -26.0
	pump.max_degrees = 32.0
	pump.start_value = 0.0
	pump.handle_a = Vector3(-0.07, 0, 0)
	pump.handle_b = Vector3(0.07, 0, 0)
	pump.reach = 0.08
	pump.weight_omega = 14.0
	add_child(pump)
	pump.global_position = pm.global_position if pm else Vector3(0, 1.0, 1.05)
	if pm:
		# modelled level: angle zero
		pump.set_value(26.0 / 58.0)
		arm.basis = Basis.IDENTITY
		_hang(pm, arm)
		pump.set_value(0.0)
	pump.stroke_completed.connect(_on_stroke)
	_hold(pump, [pm])

	# HEADPHONES
	var ph := part("mv_headphones")
	phones = HeadsetGrab.new()
	var vis := Node3D.new()
	vis.name = "Visual"
	phones.add_child(vis)
	phones.visual = vis
	phones.transform = Transform3D(ph.global_basis.orthonormalized(), ph.global_position) if ph else Transform3D(Basis.IDENTITY, at(-40, 0.8, 1.52))
	add_child(phones)
	_hang(ph, vis)
	rig.register_headset(phones)
	_hold(phones, [ph])
	phones.worn.connect(func(on: bool) -> void:
		phones_on = on
		sound.event("CLOTH", rig.head_transform().origin, 0.8))
	phones.hung.connect(func() -> void: sound.event("CLUNK", phones.global_position, 0.15))


func _on_stroke(dir: int, sp: float) -> void:
	if dir < 0:
		if water > 0.0:
			water = maxf(0.0, water - 0.017)
			_pump_level = 1.0
		sound.event("CLUNK", pump.global_position, 0.3)
	else:
		_pump_level = maxf(_pump_level, 0.4 * minf(sp, 1.0))


# --- materials --------------------------------------------------------------------

func _materials(root: Node) -> void:
	StationLook.apply(root, _meta)


func _instruments() -> void:
	_hist = Image.create(PAPER_COLS, 2, false, Image.FORMAT_RGBAF)
	_hist.fill(Color(0, 0, 0, 0))
	_hist_tex = ImageTexture.create_from_image(_hist)
	_paper = ShaderMaterial.new()
	_paper.shader = load("res://shaders/paper.gdshader")
	_paper.set_shader_parameter(&"history", _hist_tex)
	_paper.set_shader_parameter(&"columns", float(PAPER_COLS))
	_paper.set_shader_parameter(&"cols_shown", COLS_SHOWN)
	_scope = ShaderMaterial.new()
	_scope.shader = load("res://shaders/scope.gdshader")
	for i in 24:
		_echo.append(Vector4.ZERO)
	_override("scr_paper", _paper)
	_override("scr_scope", _scope)


func _override(n: String, mat: Material) -> void:
	var p := part(n) as MeshInstance3D
	if p:
		p.material_override = mat


func _effects() -> void:
	for i in 2:
		var pt := part("pt_leak_a" if i == 0 else "pt_leak_b")
		var dir := Vector3(-_leak_pos[i].x, -0.2, -_leak_pos[i].z).normalized()
		if pt:
			_leak_pos[i] = pt.global_position
			dir = pt.global_basis.y.normalized()
		var g := GPUParticles3D.new()
		var pm := ParticleProcessMaterial.new()
		pm.direction = Vector3.UP
		pm.spread = 13.0
		pm.initial_velocity_min = 2.2
		pm.initial_velocity_max = 4.2
		pm.gravity = Vector3(0, -9.0, 0)
		pm.scale_min = 0.5
		pm.scale_max = 1.3
		var ramp := Gradient.new()
		ramp.set_color(0, Color(1, 1, 1, 0.9))
		ramp.set_color(1, Color(1, 1, 1, 0.0))
		var gt := GradientTexture1D.new()
		gt.gradient = ramp
		pm.color_ramp = gt
		pm.particle_flag_align_y = true
		g.process_material = pm
		var q := QuadMesh.new()
		q.size = Vector2(0.012, 0.11)
		var sm := ShaderMaterial.new()
		sm.shader = load("res://shaders/spray.gdshader")
		q.material = sm
		g.draw_pass_1 = q
		g.amount = 140
		g.lifetime = 0.42
		g.local_coords = false
		g.emitting = false
		g.visibility_aabb = AABB(Vector3(-2, -2, -2), Vector3(4, 4, 4))
		add_child(g)
		var side := dir.cross(Vector3.UP if absf(dir.y) < 0.9 else Vector3.RIGHT).normalized()
		g.global_transform = Transform3D(Basis(side, dir, side.cross(dir)), _leak_pos[i])
		_spray.append(g)
	if part("pt_lamp_bulb"):
		_bulb = part("pt_lamp_bulb").global_position
	if part("pt_emergency"):
		_emerg = part("pt_emergency").global_position

	_water_mesh = MeshInstance3D.new()
	var disc := CylinderMesh.new()
	disc.top_radius = HULL_R - 0.01
	disc.bottom_radius = HULL_R - 0.01
	disc.height = 0.001
	disc.radial_segments = 40
	disc.rings = 0
	disc.cap_bottom = false
	_water_mesh.mesh = disc
	_water_mat = ShaderMaterial.new()
	_water_mat.shader = load("res://shaders/water.gdshader")
	_water_mesh.material_override = _water_mat
	_water_mesh.visible = false
	add_child(_water_mesh)

	_dust = GPUParticles3D.new()
	var dm := ParticleProcessMaterial.new()
	dm.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_BOX
	dm.emission_box_extents = Vector3(0.7, 0.9, 0.7)
	dm.direction = Vector3(0.2, -1, 0.1)
	dm.spread = 180.0
	dm.initial_velocity_min = 0.004
	dm.initial_velocity_max = 0.02
	dm.gravity = Vector3(0, -0.002, 0)
	dm.scale_min = 0.5
	dm.scale_max = 1.4
	var fade := Gradient.new()
	fade.offsets = PackedFloat32Array([0.0, 0.3, 0.7, 1.0])
	fade.colors = PackedColorArray([Color(1, 1, 1, 0), Color(1, 1, 1, 0.5), Color(1, 1, 1, 0.5), Color(1, 1, 1, 0)])
	var ft := GradientTexture1D.new()
	ft.gradient = fade
	dm.color_ramp = ft
	_dust.process_material = dm
	var dq := QuadMesh.new()
	dq.size = Vector2(0.0028, 0.0028)
	var dsm := ShaderMaterial.new()
	dsm.shader = load("res://shaders/dust.gdshader")
	dq.material = dsm
	_dust.draw_pass_1 = dq
	_dust.amount = 70
	_dust.lifetime = 14.0
	_dust.preprocess = 10.0
	_dust.position = Vector3(0, 1.45, 0)
	add_child(_dust)


# --- every frame --------------------------------------------------------------------

func tick(dt: float, brain: CreatureBrain) -> void:
	_t += dt
	_power(dt)
	_water(dt)
	_speak()
	_hear(dt, brain)
	_lights(dt)
	_needles(dt, brain)
	_chart(dt)
	_sonar(dt, brain)
	_mix(dt, brain)


func alive() -> float:
	return 0.0 if dead else clampf(battery / 12.0, 0.0, 1.0)


func _power(dt: float) -> void:
	var spin := clampf(crank.angular_speed / 9.0, 0.0, 1.3)
	_dynamo += (spin - _dynamo) * minf(1.0, dt * 6.0)
	var flow := valves[0].value + valves[1].value
	var drain := 0.30 - 0.06 * flow
	if voice_on:
		drain += 0.30
	if water > 0.35:
		drain *= 1.0 + (water - 0.35) * 2.5
	battery = clampf(battery + (2.3 * _dynamo - drain) * dt, 0.0, 100.0)
	if not dead and battery <= 0.0:
		dead = true
		sound.event("RELAY", at(72, 0.9, 1.4), 1.0)
	elif dead and battery > 4.0:
		dead = false
		_lamp_warm = 0.0
		sound.event("RELAY", at(72, 0.9, 1.4), 0.8)


func start_leak(i: int, severity: float) -> void:
	line_damage[i] = severity
	sound.event("BURST", _leak_pos[i], 1.0)
	jolt(0.6)
	burst.emit(i)


func leak_flow(i: int) -> float:
	var f: float = line_damage[i] * smoothstep(0.0, 0.5, valves[i].value)
	return f * (1.0 - rescue_seal)


func _water(dt: float) -> void:
	for i in 2:
		if line_damage[i] > 0.0 and valves[i].value < 0.04:
			# the gasket takes up again once the pressure's off it
			line_damage[i] = maxf(0.0, line_damage[i] - dt / 28.0)
			if line_damage[i] == 0.0:
				sound.event("CREAK", _leak_pos[i], 0.5)
				sealed.emit(i)
		water += leak_flow(i) * 0.0031 * dt
		var f := leak_flow(i)
		_spray[i].emitting = f > 0.02
		_spray[i].amount_ratio = clampf(f, 0.05, 1.0)
	water = clampf(water, 0.0, 1.6)
	_water_mesh.visible = water > 0.004
	_water_mesh.position.y = water
	_water_mat.set_shader_parameter(&"agitation", 0.15 + leak_flow(0) + leak_flow(1) + shake)
	RenderingServer.global_shader_parameter_set(&"water_y", water)


func _speak() -> void:
	voice_p = voice.value
	voice_on = voice.is_held() and alive() > 0.05


func _hear(dt: float, brain: CreatureBrain) -> void:
	var off := absf(angle_difference(dish_angle(), brain.bearing))
	var beam := exp(-pow(off / 0.52, 2.0))
	var near := clampf(1.0 - brain.distance / 45.0, 0.0, 1.0)
	var want := maxf(beam, near * 0.9) * alive()
	hydro += (want - hydro) * minf(1.0, dt * 5.0)
	_it_p = brain.voice_p
	_it_rough = brain.growl
	_it_ink = brain.loud * clampf(hydro * 1.3, 0.0, 1.0) if brain.voice_on else 0.0
	if brain.voice_on and hydro > 0.25:
		_range_heard = 0.0
	_range_heard += dt


## Radians clockwise from the front. One turn of the wheel swings the dish a third of the way round.
func dish_angle() -> float:
	return wrapf(-dish.angle / 3.0 + dish_offset, -PI, PI)


var dish_offset := 0.0


## How well it hears you.
func ear(brain: CreatureBrain) -> float:
	var off := absf(angle_difference(dish_angle(), brain.bearing))
	return maxf(exp(-pow(off / 0.62, 2.0)), clampf(1.25 - brain.distance / 45.0, 0.0, 1.0)) * clampf(alive() * 2.0, 0.0, 1.0)


func jolt(strength: float) -> void:
	shake = maxf(shake, strength)
	_lamp_vel += Vector2.from_angle(_rng.randf() * TAU) * strength * 1.9
	_needle_batt_v += _rng.randf_range(-3, 3) * strength
	for h in rig.hands:
		h.pulse(clampf(strength, 0.0, 1.0), 0.0, 0.09)


func push_lamp(dir: Vector2) -> void:
	_lamp_vel += dir


func _lights(dt: float) -> void:
	shake = maxf(0.0, shake - dt * 1.4)
	_lamp_vel += (-_lamp_ang * 21.0 - _lamp_vel * 0.55) * dt
	_lamp_ang += _lamp_vel * dt
	_lamp_ang = _lamp_ang.limit_length(0.6)
	var lamp := part("mv_lamp")
	if lamp:
		lamp.rotation = Vector3(_lamp_ang.y, 0, _lamp_ang.x)
	var bulb := part("pt_lamp_bulb")
	var bulb_pos := bulb.global_position if bulb and lamp and lamp.is_ancestor_of(bulb) else _bulb + Vector3(_lamp_ang.x, 0, -_lamp_ang.y) * 0.3

	_lamp_warm = minf(1.0, _lamp_warm + dt * 0.5)
	_flick_t -= dt
	if _flick_t <= 0.0:
		var sick := clampf(1.0 - battery / 25.0, 0.0, 1.0)
		if _rng.randf() < 0.05 + sick * 0.6 + shake:
			_flick = _rng.randf_range(0.25, 0.8) if _rng.randf() < 0.5 + sick else 1.0
			_flick_t = _rng.randf_range(0.03, 0.12)
		else:
			_flick = 1.0
			_flick_t = _rng.randf_range(0.2, 1.6 - sick)
	var volts := alive() * (0.45 + 0.55 * clampf(battery / 30.0, 0.0, 1.0))
	var a := volts * _flick * lamp_on * _lamp_warm * (0.985 + 0.015 * sin(_t * 47.0))
	# filament: goes orange before it goes out
	var lamp_c := Vector3(1.0, 0.70 + 0.10 * a, 0.36 + 0.16 * a) * a * a * 1.25
	var want_em := 1.0 if dead or water > 0.3 or battery < 10.0 else 0.0
	var pulse := 0.55 + 0.45 * sin(_t * 2.6)
	var em := want_em * (pulse if not dead else 0.42) * 0.8 + 0.006
	var glow := (0.25 + 0.75 * volts) * (0.0 if dead else 1.0)
	RenderingServer.global_shader_parameter_set(&"lamp_col", lamp_c)
	RenderingServer.global_shader_parameter_set(&"emerg_col", Vector3(1.0, 0.06, 0.03) * em)
	RenderingServer.global_shader_parameter_set(&"glow_col", Vector3(0.95, 0.86, 0.62) * glow)
	RenderingServer.global_shader_parameter_set(&"lamp_pos", bulb_pos)
	RenderingServer.global_shader_parameter_set(&"emerg_pos", _emerg)
	RenderingServer.global_shader_parameter_set(&"glow_pos", at(-25, 0.70, 1.45))


func _turn(n: String, deg: float) -> void:
	var m := part(n)
	if m == null:
		return
	if not m.has_meta(&"rest"):
		m.set_meta(&"rest", m.basis)
	# needles point along local +Y and turn about local Z (the dial's axis)
	m.basis = (m.get_meta(&"rest") as Basis) * Basis(Vector3.BACK, deg_to_rad(-deg))


func _dial(which: String, v: float) -> float:
	var table: Variant = (_meta.get("needles", {}) as Dictionary).get(which)
	if table is Array and table.size() >= 2:
		for i in range(1, table.size()):
			var a: Array = table[i - 1]
			var b: Array = table[i]
			if v <= float(b[0]) or i == table.size() - 1:
				var u := inverse_lerp(float(a[0]), float(b[0]), v)
				return lerpf(float(a[1]), float(b[1]), clampf(u, 0.0, 1.05))
	return lerpf(-120.0, 120.0, v / (400.0 if which == "range" else 100.0))


func _needles(dt: float, brain: CreatureBrain) -> void:
	var b := 0.0 if dead else battery / 100.0
	_needle_batt_v += ((b - _needle_batt) * 60.0 - _needle_batt_v * 7.0) * dt
	_needle_batt += _needle_batt_v * dt
	_turn("mv_needle_battery", _dial("battery", clampf(_needle_batt, -0.02, 1.02) * 100.0))
	var r := clampf(brain.distance / 400.0, 0.0, 1.0) if _range_heard < 7.0 and not dead else 1.0
	r += sin(_t * 31.0) * 0.004 * (1.0 + shake * 10.0)
	_needle_range += (r - _needle_range) * minf(1.0, dt * (3.0 if _range_heard < 7.0 else 0.5))
	_turn("mv_needle_range", _dial("range", _needle_range * 400.0))
	_turn("mv_clock_hour", clock_frac * 180.0)
	_turn("mv_clock_minute", fmod(clock_frac * 6.0, 1.0) * 360.0)


func _chart(dt: float) -> void:
	var speed := 1.0 if alive() > 0.3 else alive() * 2.0
	var before := int(floorf(_head))
	_head += COLS_PER_S * speed * dt
	_scroll += speed * dt
	var now := int(floorf(_head))
	var jitter := shake * 0.10
	for c in range(before + 1, now + 1):
		var x := c % PAPER_COLS
		_hist.set_pixel(x, 0, Color(clampf(voice_p + _rng.randf_range(-jitter, jitter), 0.0, 1.0),
			0.9 if voice_on else 0.0, tone.value * 0.7, 1))
		var wob := sin(_t * 90.0) * _it_rough * 0.02 + _rng.randf_range(-jitter, jitter)
		_hist.set_pixel(x, 1, Color(clampf(_it_p + wob, 0.0, 1.0), _it_ink, _it_rough, 1))
		_hist_dirty = true
	if _hist_dirty:
		_hist_dirty = false
		_hist_tex.update(_hist)
	# keep numbers small so the shader keeps its precision
	if _head > PAPER_COLS * 64.0:
		_head -= PAPER_COLS * 32.0
		_scroll = fmod(_scroll, 60.0)
	_paper.set_shader_parameter(&"head", _head)
	_paper.set_shader_parameter(&"scroll", _scroll)
	_paper.set_shader_parameter(&"backlight", alive())
	_pen("mv_pen_player", voice_p, dt)
	if _it_ink > 0.05:
		_pen("mv_pen_creature", _it_p, dt)


func _pen(n: String, p: float, _dt: float) -> void:
	var m := part(n)
	if m == null:
		return
	if not m.has_meta(&"y0"):
		m.set_meta(&"y0", m.global_position.y)
	m.global_position.y = float(m.get_meta(&"y0")) + (p + _rng.randf_range(-1, 1) * shake * 0.05) * VOICE_LEN


func _sonar(dt: float, brain: CreatureBrain) -> void:
	for i in _echo.size():
		var e := _echo[i]
		if e.z > 0.0:
			e.z *= exp(-dt * 0.55)
			e.w += dt * 0.004
			_echo[i] = e
	_echo_t -= dt
	if brain.voice_on and _echo_t <= 0.0 and alive() > 0.1:
		_echo_t = 0.22
		var clear := clampf(hydro + 0.2, 0.0, 1.0)
		var fuzz := (1.0 - clear) * 0.16
		_echo[_echo_i] = Vector4(brain.bearing + _rng.randf_range(-fuzz, fuzz),
			clampf(pow(brain.distance / SCOPE_RANGE, 0.5) * 0.94 + _rng.randf_range(-0.012, 0.012), 0.05, 0.95),
			brain.loud * (0.22 + 0.5 * clear), 0.01 + fuzz * 0.25)
		_echo_i = (_echo_i + 1) % _echo.size()
	_scope.set_shader_parameter(&"echo", _echo)
	_scope.set_shader_parameter(&"dish", dish_angle())
	_scope.set_shader_parameter(&"power", alive() * (0.7 + 0.3 * _flick))
	_scope.set_shader_parameter(&"hiss", 0.15 + shake)


func scrape(level: float) -> void:
	_scrape = level


func _mix(dt: float, brain: CreatureBrain) -> void:
	sound.listener(rig.head_transform())
	_phones_a = move_toward(_phones_a, 1.0 if phones_on else 0.0, dt * 4.0)
	sound.headphones(_phones_a)
	sound.hydrophone(hydro, alive() * (0.5 + 0.2 * sin(_t * 0.13)))
	_voice_level = alive()
	sound.you(voice_on, voice_p, tone.value, _voice_level)
	sound.it(brain)
	sound.room(water, alive())
	sound.loop("ROOM_TONE", Vector3(0, 1.2, 0), 1.0)
	sound.loop("LAMP_BUZZ", _bulb, alive() * lamp_on * (0.5 + 0.5 * (1.0 - _flick)))
	sound.loop("RECORDER", at(-9, 0.74, 1.2), alive() * 0.7, alive())
	sound.loop("DYNAMO", crank.global_position, clampf(_dynamo * 1.2, 0.0, 1.0), clampf(_dynamo, 0.0, 1.0))
	sound.loop("LEAK_A", _leak_pos[0], leak_flow(0))
	sound.loop("LEAK_B", _leak_pos[1], leak_flow(1))
	sound.loop("WATER", Vector3(0, water, 0), clampf(water * 5.0, 0.0, 1.0), clampf(0.2 + leak_flow(0) + leak_flow(1) + shake, 0.0, 1.0))
	_pump_level = maxf(0.0, _pump_level - dt * 1.6)
	sound.loop("PUMP_SUCK", Vector3(0, 0.3, 1.0), _pump_level * (1.0 if water > 0.01 else 0.35), clampf(water * 3.0, 0.0, 1.0))
	sound.loop("DISH_MOTOR", at(-72, 1.2, 0.8), clampf(dish.angular_speed * 0.35, 0.0, 0.8) * alive(), clampf(dish.angular_speed / 6.0, 0.0, 1.0))
	sound.loop("SCRAPE", at(rad_to_deg(brain.bearing), HULL_R, 1.4), _scrape, clampf(_scrape, 0.0, 1.0))
	_rumble(brain)


## You can feel both voices: yours in the lever, its in whatever you're holding.
func _rumble(brain: CreatureBrain) -> void:
	var near := clampf(1.0 - brain.distance / 22.0, 0.0, 1.0)
	var felt := brain.loud * near * 0.35 if brain.voice_on else 0.0
	for h in rig.hands:
		var a := felt
		if voice_on and voice.holders.has(h):
			a = maxf(a, 0.10 + 0.12 * tone.value + 0.05 * voice_p)
		elif crank.holders.has(h):
			a = maxf(a, 0.22 * clampf(_dynamo, 0.0, 1.0))
		h.set_rumble(a, 60.0 + 180.0 * (voice_p if voice.holders.has(h) else brain.voice_p))


## Fresh start, same night.
func reset() -> void:
	battery = 62.0
	water = 0.0
	line_damage = [0.0, 0.0]
	dead = false
	rescue_seal = 0.0
	_lamp_warm = 0.0
	lamp_on = 1.0
	_scrape = 0.0
	for v in valves:
		v.set_turns(0.0)
	_hist.fill(Color(0, 0, 0, 0))
	_hist_dirty = true
	for i in _echo.size():
		_echo[i] = Vector4.ZERO
