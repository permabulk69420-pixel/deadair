extends Node3D
## Placeholder room with one of each grabbable, at the positions of the station layout.
## Lets the hands, grabbing and export be tried before the real station exists.

var rig: XRRig
var voice: SliderGrab
var tone: SliderGrab
var wheel: RotaryGrab
var crank: RotaryGrab
var pump: LeverGrab
var headset: HeadsetGrab

var _metal := _mat(Color(0.28, 0.32, 0.31), 0.5, 0.45)
var _brass := _mat(Color(0.55, 0.42, 0.2), 0.6, 0.4)
var _red := _mat(Color(0.45, 0.09, 0.06), 0.3, 0.55)
var _wood := _mat(Color(0.3, 0.17, 0.08), 0.0, 0.7)
var _black := _mat(Color(0.03, 0.03, 0.035), 0.1, 0.6)


func _ready() -> void:
	_build_room()
	rig = XRRig.new()
	rig.name = "Rig"
	add_child(rig)

	voice = SliderGrab.new()
	voice.length = 0.42
	voice.weight_omega = 30.0
	voice.detent_values = PackedFloat32Array([0.0, 0.25, 0.5, 0.75, 1.0])
	voice.handle_a = Vector3(-0.05, 0, 0.03)
	voice.handle_b = Vector3(0.05, 0, 0.03)
	_place(voice, 20.0, 0.68, 1.0)
	var vh := _handle(voice, "Handle")
	_cyl(vh, 0.018, 0.12, Vector3(0, 0, 0.03), Vector3(0, 0, PI / 2), _wood.duplicate(), voice)
	_box(vh, Vector3(0.025, 0.025, 0.05), Vector3(0, 0, 0.0), _brass)
	voice.handle_node = vh
	_box(voice, Vector3(0.02, 0.48, 0.02), Vector3(0, 0.21, -0.025), _metal)

	tone = SliderGrab.new()
	tone.axis = Vector3.RIGHT
	tone.rod_axis = Vector3.UP
	tone.length = 0.18
	tone.handle_a = Vector3(0, -0.03, 0.03)
	tone.handle_b = Vector3(0, 0.05, 0.03)
	_place(tone, -38.0, 0.66, 1.02)
	tone.position += tone.basis.x * -0.09
	var th := _handle(tone, "Handle")
	_cyl(th, 0.018, 0.09, Vector3(0, 0.01, 0.03), Vector3.ZERO, _red.duplicate(), tone)
	tone.handle_node = th
	_box(tone, Vector3(0.22, 0.02, 0.02), Vector3(0.09, -0.04, 0), _metal)

	wheel = RotaryGrab.new()
	wheel.radius = 0.14
	wheel.detent_degrees = 15.0
	_place(wheel, -72.0, 0.62, 1.02)
	wheel.basis = wheel.basis * Basis(Vector3.RIGHT, deg_to_rad(-35.0))
	var ws := _handle(wheel, "Spin")
	_torus(ws, 0.14, 0.016, _brass.duplicate(), wheel)
	for i in 3:
		_box(ws, Vector3(0.27, 0.016, 0.012), Vector3.ZERO, _metal).rotation.z = i * PI / 3.0
	wheel.spin_node = ws

	crank = RotaryGrab.new()
	crank.mode = RotaryGrab.Mode.CRANK
	crank.radius = 0.13
	crank.friction = 0.8
	_place(crank, 72.0, 0.66, 1.08)
	var cs := _handle(crank, "Spin")
	_box(cs, Vector3(0.15, 0.03, 0.015), Vector3(0.065, 0, 0), _metal)
	_cyl(cs, 0.018, 0.09, Vector3(0.13, 0, 0.065), Vector3(PI / 2, 0, 0), _wood.duplicate(), crank)
	crank.spin_node = cs
	_cyl(crank, 0.09, 0.06, Vector3(0, 0, -0.04), Vector3(PI / 2, 0, 0), _black)

	var valve := RotaryGrab.new()
	valve.radius = 0.1
	valve.limited = true
	valve.max_turns = 3.0
	valve.detent_degrees = 45.0
	_place(valve, 135.0, 0.78, 1.25)
	var xs := _handle(valve, "Spin")
	_torus(xs, 0.1, 0.014, _red.duplicate(), valve)
	_box(xs, Vector3(0.19, 0.016, 0.012), Vector3.ZERO, _metal)
	_box(xs, Vector3(0.016, 0.19, 0.012), Vector3.ZERO, _metal)
	valve.spin_node = xs
	_cyl(valve, 0.03, 0.9, Vector3(0, 0, -0.07), Vector3.ZERO, _metal)

	pump = LeverGrab.new()
	pump.min_degrees = -25.0
	pump.max_degrees = 45.0
	pump.start_value = 0.4
	pump.handle_a = Vector3(-0.07, 0, 0)
	pump.handle_b = Vector3(0.07, 0, 0)
	pump.position = Vector3(0, 1.0, 1.05)
	add_child(pump)
	var arm := _handle(pump, "Arm")
	_box(arm, Vector3(0.025, 0.025, 0.35), Vector3(0, 0, -0.175), _metal)
	_cyl(arm, 0.018, 0.17, Vector3(0, 0, -0.35), Vector3(0, 0, PI / 2), _wood.duplicate(), pump)
	pump.arm_node = arm

	headset = HeadsetGrab.new()
	_place(headset, -40.0, 0.80, 1.52, false)
	var hv := _handle(headset, "Visual")
	for x in [-0.09, 0.09]:
		_cyl(hv, 0.055, 0.045, Vector3(x, 0, 0), Vector3(0, 0, PI / 2), _black.duplicate(), headset)
	_box(hv, Vector3(0.2, 0.02, 0.03), Vector3(0, 0.1, 0), _metal)
	for x in [-0.095, 0.095]:
		_box(hv, Vector3(0.012, 0.1, 0.02), Vector3(x, 0.055, 0), _metal)
	headset.visual = hv
	headset.hook_transform = headset.global_transform
	rig.register_headset(headset)

	rig.fade_to(1.0)
	rig.fade_to(0.0, 1.5)


func _place(node: Node3D, yaw: float, r: float, y: float, add := true) -> void:
	var a := deg_to_rad(yaw)
	node.transform = Transform3D(Basis(Vector3.UP, -a), Vector3(r * sin(a), y, -r * cos(a)))
	add_child(node)


func _handle(parent: Node3D, n: String) -> Node3D:
	var h := Node3D.new()
	h.name = n
	parent.add_child(h)
	return h


static func _mat(c: Color, metallic: float, rough: float) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = c
	m.metallic = metallic
	m.roughness = rough
	return m


func _mesh(parent: Node3D, mesh: PrimitiveMesh, at: Vector3, mat: Material, grab: Grabbable = null) -> MeshInstance3D:
	mesh.material = mat
	var mi := MeshInstance3D.new()
	mi.mesh = mesh
	mi.position = at
	parent.add_child(mi)
	if grab:
		var sm := mat as StandardMaterial3D
		sm.emission_enabled = true
		sm.emission = Color(1.0, 0.6, 0.2)
		sm.emission_energy_multiplier = 0.0
		grab.highlight_changed.connect(func(h: float) -> void: sm.emission_energy_multiplier = 0.25 * h)
	return mi


func _box(parent: Node3D, size: Vector3, at: Vector3, mat: Material) -> MeshInstance3D:
	var m := BoxMesh.new()
	m.size = size
	return _mesh(parent, m, at, mat)


func _cyl(parent: Node3D, radius: float, height: float, at: Vector3, rot: Vector3, mat: Material, grab: Grabbable = null) -> void:
	var m := CylinderMesh.new()
	m.top_radius = radius
	m.bottom_radius = radius
	m.height = height
	m.radial_segments = 16
	m.rings = 0
	_mesh(parent, m, at, mat, grab).rotation = rot


func _torus(parent: Node3D, radius: float, tube: float, mat: Material, grab: Grabbable) -> void:
	var m := TorusMesh.new()
	m.inner_radius = radius - tube
	m.outer_radius = radius + tube
	m.rings = 32
	m.ring_segments = 10
	_mesh(parent, m, Vector3.ZERO, mat, grab).rotation.x = PI / 2


func _build_room() -> void:
	var env := Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = Color(0.004, 0.005, 0.006)
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(0.25, 0.3, 0.34)
	env.ambient_light_energy = 0.6
	var we := WorldEnvironment.new()
	we.environment = env
	add_child(we)
	var lamp := OmniLight3D.new()
	lamp.position = Vector3(0.0, 2.05, 0.15)
	lamp.light_color = Color(1.0, 0.8, 0.55)
	lamp.light_energy = 1.4
	lamp.omni_range = 3.5
	add_child(lamp)
	var hull := _mat(Color(0.14, 0.18, 0.17), 0.3, 0.75)
	hull.cull_mode = BaseMaterial3D.CULL_FRONT
	_cyl(self, 1.35, 2.45, Vector3(0, 1.225, 0), Vector3.ZERO, hull)
	_cyl(self, 1.35, 0.02, Vector3(0, -0.01, 0), Vector3.ZERO, _black)
