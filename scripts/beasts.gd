class_name Beasts
extends Node3D
## The big things: one that's alive, and some that aren't.

var sound: Sound
var ocean: Ocean
var boat: Boat
var pit := Vector3(-35, -170, -450)

var _whale: Node3D
var _whale_t := -1.0
var _whale_a := Vector3.ZERO
var _whale_d := Vector3.FORWARD
var _ribs: Array[Node3D] = []
var _awake := 0.0
var _waking := false
var _segs: Array[Node3D] = []
var _gaps: Array[float] = []
var _trail: Array[Vector3] = []
var _seek_t := -1.0
var _path := Curve3D.new()
var _done := false
var _hunting := false
var _s := 0.0
var _clock := 0.0
var _stare := 0.0                             ## how long it has been looking at you
var _turned := 0.0
var _meet := 0.0                              ## how far along its path you are
const STARE := 5.0


func setup(s: Sound, o: Ocean, b: Boat) -> void:
	sound = s
	ocean = o
	boat = b
	if ResourceLoader.exists("res://world/whale.glb"):
		_whale = (load("res://world/whale.glb") as PackedScene).instantiate()
		add_child(_whale)
		for mi: MeshInstance3D in _whale.find_children("*", "MeshInstance3D", true, false):
			var m := ShaderMaterial.new()
			m.shader = load("res://shaders/whale.gdshader")
			mi.material_override = m
			mi.extra_cull_margin = 10.0
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_whale.visible = false
	if ResourceLoader.exists("res://sub/machine.glb"):
		_machine((load("res://sub/machine.glb") as PackedScene).instantiate())


func _machine(root: Node3D) -> void:
	add_child(root)
	var rib := root.find_child("rib", true, false) as Node3D
	var ring := root.find_child("ring", true, false) as Node3D
	for mi: MeshInstance3D in root.find_children("*", "MeshInstance3D", true, false):
		AlienLook.dress(mi, "alien")
	if rib:
		for i in 11:
			var a := TAU * i / 11.0 + 0.2
			var c := rib.duplicate() as Node3D
			add_child(c)
			c.global_transform = Transform3D(Basis(Vector3.UP, -a - PI * 0.5), pit + Vector3(cos(a) * 41.0, 0.0, sin(a) * 41.0))
			_ribs.append(c)
		rib.visible = false
	if ring:
		ring.global_position = pit + Vector3.DOWN * 26.0
		_ribs.append(ring)
	for i in 9:
		var b := root.find_child("iris_blade_%d" % (i + 1), true, false) as Node3D
		if b:
			_ribs.append(b)
	var iris := root.find_child("iris", true, false) as Node3D
	if iris:
		iris.global_position = pit + Vector3.DOWN * 40.0
	var z := 0.0
	for i in 12:
		var s := root.find_child("seeker_seg_%d" % (i + 1), true, false) as Node3D
		if s:
			if not _segs.is_empty():
				z += s.position.distance_to(_segs[-1].position) if s.get_parent() == _segs[-1].get_parent() else s.position.length()
			_segs.append(s)
			_gaps.append(z)
	for s in _segs:
		s.reparent(self, true)
		s.visible = false
	for s in _segs:
		AlienLook.glow(s, 2.2)
	for r in _ribs:
		AlienLook.glow(r, 0.02)


# --- the whale ------------------------------------------------------------------------

func whale_pass(at: Vector3, yaw: float) -> void:
	var f := Vector3(-sin(yaw), 0, -cos(yaw))
	var r := Vector3(cos(yaw), 0, -sin(yaw))
	var y := maxf(at.y + 9.5, -20.0) if at.y < -14.0 else -5.0
	_whale_a = Vector3(at.x, minf(y, -5.5), at.z) + r * 54.0 + f * 27.0
	_whale_d = (-r * 1.0 - f * 0.30).normalized()
	_whale_t = 0.0
	sound.event("WHALE", _whale_a, 1.0, 0.0)


func _swim(dt: float) -> void:
	if _whale_t < 0.0:
		return
	_whale_t += dt
	var p := _whale_a + _whale_d * _whale_t * 4.3 + Vector3.UP * sin(_whale_t * 0.35) * 0.9
	if _whale:
		_whale.visible = _whale_t < 45.0
		_whale.global_transform = Transform3D(Basis.looking_at(_whale_d + Vector3.UP * cos(_whale_t * 0.35) * 0.06), p)
	if _whale_t - dt < 15.0 and _whale_t >= 15.0:
		sound.event("WHALE", p, 0.9, 1.0)
	if _whale_t > 60.0:
		_whale_t = -1.0


# --- the other thing ---------------------------------------------------------------------

func wake() -> void:
	_waking = true


func seek(target: Vector3) -> void:
	_seek_t = 0.0
	_done = false
	_hunting = true
	_s = 0.0
	_stare = 0.0
	_turned = 0.0
	_trail.clear()
	_path = Curve3D.new()
	# up out of the hole, over to the wreck, slowly right past the glass, round behind, and away
	var face := Basis(Vector3.UP, boat.drift_yaw if boat.drift.is_finite() else boat.yaw)
	if boat.drift.is_finite():
		target = boat.drift
	var f := face * Vector3.FORWARD
	var r := face * Vector3.RIGHT
	var nose := target + Vector3.UP * 1.5
	var pts := [pit + Vector3(0, 30, 0), pit.lerp(target, 0.5) + Vector3(10, 34, 0), target + f * 46.0 + r * 26.0 + Vector3.UP * 16.0,
		target + f * 24.0 + r * 19.0 + Vector3.UP * 13.0, nose + f * 11.0 + r * 9.5 + Vector3.UP * 4.0, nose + f * 5.6 + r * 0.4 + Vector3.UP * 0.3,
		nose + f * 7.5 - r * 7.5 + Vector3.UP * 2.6, target + f * 6.0 - r * 19.0 + Vector3.UP * 12.0,
		target - f * 14.0 - r * 16.0 + Vector3.UP * 13.0, target - f * 20.0 + r * 12.0 + Vector3.UP * 13.0, target + f * 30.0 + r * 60.0 + Vector3.UP * 20.0, pit + Vector3(20, 40, 0)]
	var clear_ := func(p: Vector3) -> Vector3:
		for k in 14:
			if ocean.bed.push_out(p, 1.7).depth <= 0.0:
				break
			p.y += 1.0
		return p
	for i in pts.size():
		var p: Vector3 = clear_.call(pts[i])
		var a: Vector3 = pts[maxi(i - 1, 0)]
		var b: Vector3 = pts[mini(i + 1, pts.size() - 1)]
		var tan_ := (b - a) * 0.16
		_path.add_point(p, -tan_, tan_)
	_meet = _path.get_closest_offset(clear_.call(nose + f * 5.6 + r * 0.4 + Vector3.UP * 0.3))


func passed() -> bool:
	return _done


func lose() -> void:
	_hunting = false


func _seeker(dt: float) -> void:
	if _seek_t < 0.0 or _segs.is_empty():
		if _seek_t >= 0.0:
			_seek_t += dt
			_done = _seek_t > 20.0
		return
	_seek_t += dt
	var len_ := _path.get_baked_length()
	var head := _path.sample_baked(minf(_s, len_))
	var near := head.distance_to(boat.global_position)
	# it slows right down to look at you
	var speed := lerpf(2.1, 10.0, smoothstep(9.0, 40.0, near))
	# nose to nose, it stops, and turns its light on you
	if _stare < STARE and _s >= _meet - 0.8:
		_stare += dt
		speed = 0.12
	_turned = move_toward(_turned, 1.0 if _stare > 0.0 and _stare < STARE else 0.0, dt * 0.8)
	_s += dt * speed
	if _s > _meet + 11.0:
		_done = true
	for i in _segs.size():
		var at := clampf(_s - _gaps[i], 0.0, len_)
		var p := _path.sample_baked(at, true)
		var q := _path.sample_baked(minf(at + 0.6, len_), true)
		var side := (q - p).cross(Vector3.UP).normalized()
		p += side * sin(_seek_t * 1.9 - _gaps[i] * 0.55) * 0.45 * smoothstep(0.0, 6.0, _gaps[i])
		_segs[i].visible = _s - _gaps[i] > 0.0 and _s < len_
		if p.distance_to(q) > 0.01:
			_segs[i].global_transform = Transform3D(Basis.looking_at(q - p), p)
			if i < 3 and _turned > 0.0:
				var to := (boat.global_transform * Vector3(0, 1.5, 0) - p).normalized()
				var k: float = smoothstep(0.0, 1.0, _turned) * [0.92, 0.45, 0.15][i]
				_segs[i].global_transform = Transform3D(Basis.looking_at(((q - p).normalized().slerp(to, k))), p)
	var eye := _segs[0].global_transform * Vector3(0, 0, -2.3)
	if _stare > 1.2 and _stare - dt <= 1.2:
		sound.event("SEEKER_CALL", eye, 1.0)
	var look := 1.0 if _s < len_ else 0.0
	boat.other = Vector4(eye.x, eye.y, eye.z, lerpf(9.0, 13.0, _turned) * look)
	boat.other_col = Vector3(0.75, 0.95, 1.0)
	sound.loop("SEEKER", eye, look, clampf(1.0 - near / 40.0, 0.0, 1.0))
	if _seek_t - dt < 6.0 and _seek_t >= 6.0:
		sound.event("SEEKER_CALL", eye, 0.8)
	if _s >= len_:
		_seek_t = -1.0
		boat.other = Vector4.ZERO
		sound.loop("SEEKER", eye, 0.0)


func tick(dt: float) -> void:
	_swim(dt)
	if _waking and _awake < 1.0:
		_awake = minf(1.0, _awake + dt / 12.0)
		for i in _ribs.size():
			AlienLook.glow(_ribs[i], 0.02 + 3.4 * smoothstep(0.0, 0.25, _awake - float(i) / _ribs.size() * 0.75))
	sound.loop("MACHINE", pit, 0.15 + 0.85 * _awake if boat.depth() > 80.0 else 0.0, _awake)
	_seeker(dt)
	# and the whole horizon comes up with it
	_clock += dt
	var to := pit + Vector3.UP * 40.0 - boat.global_position
	var d := Vector3(to.x, clampf(to.y, -20.0, 0.0), to.z).normalized()
	var breath := 0.72 + 0.28 * sin(_clock * 0.9)
	RenderingServer.global_shader_parameter_set(&"dawn", Vector4(d.x, d.y, d.z, smoothstep(0.1, 1.0, _awake) * breath * smoothstep(340.0, 170.0, to.length())))
