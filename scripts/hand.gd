class_name Hand
extends Node3D
## One hand. Wraps an XRController3D, filters its pose, owns the glove visual and haptics.
## Its own transform is left at the origin's; the glove is placed in world space.
##
## Grip pose convention (OpenXR): -Z runs out of the thumb side of the fist, +Y points back
## towards the wrist, fingers point to -Y, the palm faces -X (right hand) / +X (left hand).

signal grabbed_something(item: Grabbable)
signal released_something(item: Grabbable)

enum { LEFT, RIGHT }

const GRIP_ON := 0.6
const GRIP_OFF := 0.35
const PRESS_BUFFER := 0.15
const BLEND_TIME := 0.08
const BREAK_DISTANCE := 0.30
## Largest believable movement in one frame (plus MAX_SPEED * dt).
const GLITCH_STEP := 0.2
const MAX_SPEED := 12.0
const GLITCH_FRAMES := 4
const IDLE_CURL := [0.1, 0.12, 0.15, 0.18, 0.2]
const FIST_CURL := [0.85, 1.0, 1.0, 1.0, 1.0]
const OPEN_CURL := [0.0, 0.0, 0.02, 0.04, 0.05]
## Curl value at which the authored "Grip" clip sits (0 = "Open", 1 = "Fist").
const GRIP_CLIP := 0.65
const BONE_NAMES := ["thumb", "index", "middle", "ring", "pinky"]
## grip -> aim for Touch Plus, used until the runtime reports an aim pose (and in sim).
const TOUCH_GRIP_TO_AIM_DEGREES := -60.0
## Where a bar of about 17 mm radius sits in the closed right fist (glove space): the largest
## cylinder that fits between palm, thumb and fingers along the tube axis. Mirrored for the left.
const TUBE_CENTRE := Vector3(-0.0152, -0.0071, -0.0082)

var side: int = RIGHT
var controller: XRController3D
## Sim / test input. A grip >= 0 overrides the controller's analog grip.
var grip_override := -1.0
## Tests: when set (Transform3D) it replaces the controller's local pose, even if it is junk.
var raw_override: Variant = null

var grip := 0.0
## Filtered pose in world space.
var pose := Transform3D.IDENTITY
var velocity := Vector3.ZERO
var tracked := false
## True during the one frame in which a large jump was accepted; constraints must re-base.
var reanchored := false
var holding: Grabbable
var hover: Grabbable
var press_timer := 0.0
var curl := PackedFloat32Array([0.1, 0.12, 0.15, 0.18, 0.2])
var glove: Node3D
var mesh: MeshInstance3D
var grip_to_forward := Basis(Vector3.RIGHT, deg_to_rad(TOUCH_GRIP_TO_AIM_DEGREES))
## Glove-local: middle and direction (little -> index finger) of the hole through the fist.
var tube_center := Vector3.ZERO
var tube_axis := Vector3.UP
var haptic_log: Array = []

var _local := Transform3D.IDENTITY
var _has_pose := false
var _bad_frames := 0
var _candidate := Vector3.ZERO
var _down := false
var _blend := 0.0
var _lock := Transform3D.IDENTITY
var _time := 0.0
var _rumble_amp := 0.0
var _rumble_freq := 0.0
var _rumble_timer := 0.0
var _pulse_timer := 0.0
var _pulse_amp := 0.0
var _joints: Array = []
var _skeleton: Skeleton3D


func _ready() -> void:
	_load_glove()


func _local_raw() -> Transform3D:
	if raw_override != null:
		return raw_override
	return controller.transform if controller else _local


func _origin_xform() -> Transform3D:
	if controller and controller.get_parent() is Node3D:
		var p := controller.get_parent() as Node3D
		return p.global_transform if p.is_inside_tree() else p.transform
	return Transform3D.IDENTITY


static func pose_is_sane(t: Transform3D) -> bool:
	if not (t.origin.is_finite() and t.basis.x.is_finite() and t.basis.y.is_finite() and t.basis.z.is_finite()):
		return false
	if t.origin.length_squared() < 1e-10 or t.origin.length() > 20.0:
		return false
	var d := t.basis.determinant()
	return d > 0.5 and d < 1.5


## Read and filter the inputs for this frame. Called by GrabSystem.
func sample(dt: float) -> void:
	_time += dt
	reanchored = false
	var raw := _local_raw()
	var ok := pose_is_sane(raw)
	if ok and controller and raw_override == null and controller.tracker != &"" and controller.get_is_active():
		ok = controller.get_has_tracking_data()
	var prev := pose.origin
	if ok:
		raw.basis = raw.basis.orthonormalized()
		var jump := raw.origin.distance_to(_local.origin) if _has_pose else 0.0
		if not _has_pose:
			_local = raw
			_has_pose = true
			reanchored = true
		elif jump > GLITCH_STEP + MAX_SPEED * dt:
			# A jump: believe it only once it stays put for a few frames.
			if _bad_frames > 0 and raw.origin.distance_to(_candidate) < 0.15:
				_bad_frames += 1
			else:
				_bad_frames = 1
			_candidate = raw.origin
			if _bad_frames >= GLITCH_FRAMES:
				_local = raw
				_bad_frames = 0
				reanchored = true
			else:
				ok = false
		else:
			_local = raw
			_bad_frames = 0
	tracked = ok
	if ok:
		_read_aim()
	pose = _origin_xform() * _local
	if reanchored or dt <= 0.0:
		velocity = Vector3.ZERO
	else:
		var v := (pose.origin - prev) / dt
		velocity = velocity.lerp(v.limit_length(MAX_SPEED), 1.0 - exp(-dt * 25.0))

	var g := grip_override
	if g < 0.0:
		g = controller.get_float(&"grip") if controller else 0.0
	grip = clampf(g, 0.0, 1.0) if is_finite(g) else 0.0
	press_timer = maxf(press_timer - dt, 0.0)
	if not _down and grip > GRIP_ON:
		_down = true
		press_timer = PRESS_BUFFER
	elif _down and grip < GRIP_OFF:
		_down = false
		press_timer = 0.0


func is_down() -> bool:
	return _down


func has_pose() -> bool:
	return _has_pose


## World point used for all reach tests.
func grab_point() -> Vector3:
	return pose.origin


## Forget the previous pose (after the origin moved).
func reset_tracking() -> void:
	_has_pose = false
	velocity = Vector3.ZERO


# ---- haptics ---------------------------------------------------------------

func pulse(amplitude: float, frequency: float = 0.0, seconds: float = 0.03) -> void:
	amplitude = clampf(amplitude, 0.0, 1.0)
	if amplitude <= 0.0 or seconds <= 0.0:
		return
	haptic_log.append([amplitude, frequency, seconds])
	if haptic_log.size() > 64:
		haptic_log.pop_front()
	_pulse_timer = seconds
	_pulse_amp = amplitude
	_send(amplitude, frequency, seconds)


## Continuous vibration; stays until changed. set_rumble(0, 0) stops it.
func set_rumble(amp: float, freq: float = 0.0) -> void:
	var was := _rumble_amp
	_rumble_amp = clampf(amp, 0.0, 1.0)
	_rumble_freq = freq
	if was <= 0.0 and _rumble_amp > 0.0:
		_rumble_timer = 0.0
	elif was > 0.0 and _rumble_amp <= 0.0 and _pulse_timer <= 0.0:
		_send(0.0001, _rumble_freq, 0.01)


func stop_haptics() -> void:
	set_rumble(0.0)
	_pulse_timer = 0.0


func _send(amp: float, freq: float, seconds: float) -> void:
	if controller and controller.tracker != &"" and controller.is_inside_tree():
		controller.trigger_haptic_pulse(&"haptic", freq, amp, seconds, 0.0)


func _update_haptics(dt: float) -> void:
	_pulse_timer -= dt
	if _rumble_amp <= 0.0:
		return
	_rumble_timer -= dt
	# Short overlapping bursts, so a stalled game can never leave the motor running.
	if _rumble_timer <= 0.0 and (_pulse_timer <= 0.0 or _rumble_amp > _pulse_amp):
		_send(_rumble_amp, _rumble_freq, 0.1)
		_rumble_timer = 0.06


# ---- visuals ---------------------------------------------------------------
# The hand models come from the owner's other game, aligned exactly as they are there:
# grip pose position, aim pose orientation, a quarter roll, grip socket bone on the controller.

## Where the glove is drawn when free: grip position, forward-facing (aim) orientation.
func visual_pose() -> Transform3D:
	return Transform3D(pose.basis * grip_to_forward, pose.origin)


## World transform the glove is drawn at (equals visual_pose() when nothing is held).
func glove_transform() -> Transform3D:
	if _blend <= 0.0:
		return visual_pose()
	return visual_pose().interpolate_with(_lock, _blend)


func update_visual(dt: float) -> void:
	if holding and holding.locks_glove():
		_lock = holding.grab_point_transform(self)
		_blend = minf(_blend + dt / BLEND_TIME, 1.0)
	else:
		_blend = maxf(_blend - dt / BLEND_TIME, 0.0)

	var k := 1.0 - exp(-dt * 18.0)
	for i in 5:
		var target: float
		if holding:
			target = holding.finger_curl[i]
		elif hover:
			# Pre-shape: open up around the handle, then close with the grip.
			var near: float = lerpf(OPEN_CURL[i], hover.finger_curl[i], 0.35)
			target = lerpf(near, hover.finger_curl[i], grip)
		else:
			var life := 0.02 * sin(_time * 1.3 + i * 0.9 + side * 2.1) + 0.012 * sin(_time * 0.47 + i)
			target = lerpf(IDLE_CURL[i] + life, FIST_CURL[i], grip)
		curl[i] = lerpf(curl[i], clampf(target, 0.0, 1.0), k)

	if glove:
		glove.visible = _controller_present()
		if glove.is_inside_tree():
			glove.global_transform = glove_transform()
		else:
			glove.transform = glove_transform()
		_apply_curl()
	_update_haptics(dt)


## On the device a controller without tracking data is not drawn.
func _controller_present() -> bool:
	if controller == null or controller.tracker == &"":
		return true
	return _has_pose and controller.get_has_tracking_data()


func _read_aim() -> void:
	if controller == null or controller.tracker == &"":
		return
	var tracker := XRServer.get_tracker(controller.tracker) as XRPositionalTracker
	var forward: XRPose = tracker.get_pose(&"aim") if tracker else null
	# The last controller-relative correction is retained through a ray dropout.
	if forward and forward.has_tracking_data:
		var grip_basis := controller.transform.basis.orthonormalized()
		var aim_basis := forward.get_adjusted_transform().basis.orthonormalized()
		if aim_basis.is_finite() and grip_basis.is_finite():
			grip_to_forward = grip_basis.inverse() * aim_basis


static func _quat_of(a: float, joint: Array) -> Quaternion:
	if a > GRIP_CLIP:
		return (joint[3] as Quaternion).slerp(joint[4], (a - GRIP_CLIP) / (1.0 - GRIP_CLIP))
	return (joint[2] as Quaternion).slerp(joint[3], maxf(a, 0.0) / GRIP_CLIP)


func _apply_curl() -> void:
	for j in _joints:
		_skeleton.set_bone_pose_rotation(j[0], _quat_of(curl[j[1]], j))


func _load_glove() -> void:
	var names := ["Left", "Right"]
	var model := (load("res://models/hands/%sHand.glb" % names[side]) as PackedScene).instantiate() as Node3D
	glove = Node3D.new()
	glove.name = "Glove"
	glove.top_level = true
	add_child(glove)
	glove.add_child(model)
	_skeleton = model.find_child("Skeleton3D", true, false) as Skeleton3D
	mesh = _skeleton.find_children("*", "MeshInstance3D", false, false)[0] as MeshInstance3D
	mesh.material_override = _skin()
	mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mesh.extra_cull_margin = 0.22

	# Read the authored rotations once, so no animation ever fights controller tracking.
	var player := model.find_child("AnimationPlayer", true, false) as AnimationPlayer
	var open := _sample_clip(player.get_animation(&"Open"))
	var gripping := _sample_clip(player.get_animation(&"Grip"))
	var fist := _sample_clip(player.get_animation(&"Fist"))
	player.free()
	var prefix := "b_l_" if side == LEFT else "b_r_"
	for bone: int in open:
		var label := _skeleton.get_bone_name(bone)
		for f in 5:
			if label.begins_with(prefix + BONE_NAMES[f]) and not label.ends_with("_ignore"):
				_joints.append([bone, f, open[bone], gripping.get(bone, open[bone]), fist.get(bone, open[bone])])

	# The wrist was authored at the origin: centre the grip socket on the controller.
	model.rotation.z = PI * (0.5 if side == LEFT else -0.5)
	var bind: Transform3D = model.transform * (_skeleton.get_parent() as Node3D).transform * _skeleton.transform
	model.position = -(bind * _skeleton.get_bone_global_rest(_skeleton.find_bone(prefix + "grip")).origin)
	var to_glove := model.transform * (_skeleton.get_parent() as Node3D).transform * _skeleton.transform
	_measure_tube(prefix, to_glove)
	# The model's wrist is cut off near its origin, looking down -Z along the hand.
	glove.add_child(_cuff(model.transform * Vector3(-0.002, 0.001, 0.004), model.transform.basis * Vector3(0, 0.16, 0.987),
		model.transform.basis.x))


## A ribbed jumper cuff over the end of the wrist.
func _cuff(wrist: Vector3, back: Vector3, broad: Vector3) -> MeshInstance3D:
	back = back.normalized()
	var side_ := back.cross(broad).normalized()   # through the wrist
	var up := side_.cross(back).normalized()      # across it
	# along the arm: distance, radius multiplier
	var rings := [[-0.012, 0.86], [-0.016, 1.0], [-0.010, 1.10], [0.004, 1.12], [0.018, 1.10], [0.030, 1.13],
		[0.038, 1.22], [0.052, 1.30], [0.066, 1.26], [0.080, 1.36], [0.098, 1.33], [0.112, 1.42], [0.116, 1.36], [0.112, 0.0]]
	var n := 40
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for r in rings.size():
		for i in n + 1:
			var a := TAU * float(i) / n
			var rib := 0.0011 * cos(a * 20.0) * (1.0 if r < 6 else 0.35) * (1.0 if r < rings.size() - 1 else 0.0)
			var fold := 0.0022 * sin(a * 2.0 + r * 1.7) * (0.0 if r < 6 or r == rings.size() - 1 else 1.0)
			var k: float = rings[r][1]
			var p := side_ * cos(a) * (0.0262 * k + rib + fold) + up * sin(a) * (0.0302 * k + rib + fold)
			st.set_smooth_group(0 if r < rings.size() - 1 else 1)
			st.set_color(Color(0.55 if r in [6, 8, 10] else 1.0, 0, 0, 1))
			st.set_uv(Vector2(float(i) / n, float(rings[r][0]) * 8.0))
			st.add_vertex(wrist + back * float(rings[r][0]) + p)
	for r in rings.size() - 1:
		for i in n:
			var q := r * (n + 1) + i
			for t in [q, q + 1, q + n + 1, q + 1, q + n + 2, q + n + 1]:
				st.add_index(t)
	st.generate_normals()
	var mi := MeshInstance3D.new()
	mi.name = "Cuff"
	mi.mesh = st.commit()
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	var m := ShaderMaterial.new()
	m.shader = load("res://shaders/prop.gdshader")
	m.set_shader_parameter(&"tint", Vector3(0.12, 0.14, 0.19))
	m.set_shader_parameter(&"wear", 0.0)
	m.set_shader_parameter(&"normal_amt", 0.0)
	mi.material_override = m
	return mi


## The hole through the closed fist, from the skeleton in its Grip pose: the centre of each
## curled finger, and the line through them from the little finger to the index gives the axis.
func _measure_tube(prefix: String, to_glove: Transform3D) -> void:
	for j in _joints:
		_skeleton.set_bone_pose_rotation(j[0], j[3])
	var centres: Array[Vector3] = []
	for chain: Array in [["index1", "index2", "index3", "index_ignore"], ["middle1", "middle2", "middle3", "middle_ignore"],
			["ring1", "ring2", "ring3", "ring_ignore"], ["pinky1", "pinky2", "pinky3", "pinky_ignore"]]:
		var sum := Vector3.ZERO
		for n: String in chain:
			sum += _skeleton.get_bone_global_pose(_skeleton.find_bone(prefix + n)).origin
		centres.append(to_glove * (sum / chain.size()))
	tube_axis = (centres[0] - centres[3]).normalized()
	tube_center = TUBE_CENTRE * Vector3(1.0 if side == RIGHT else -1.0, 1.0, 1.0)
	_apply_curl()


func _sample_clip(clip: Animation) -> Dictionary:
	var result := {}
	for track in clip.get_track_count():
		if clip.track_get_type(track) == Animation.TYPE_ROTATION_3D:
			var bone := _skeleton.find_bone(clip.track_get_path(track).get_concatenated_subnames())
			if bone >= 0:
				result[bone] = clip.rotation_track_interpolate(track, clip.length).normalized()
	return result


func _skin() -> Material:
	var stem := "res://models/hands/skin/%s_" % ("left" if side == LEFT else "right")
	if ResourceLoader.exists("res://shaders/prop.gdshader"):
		var m := ShaderMaterial.new()
		m.shader = load("res://shaders/prop.gdshader")
		m.set_shader_parameter(&"albedo_tex", load(stem + "albedo.png"))
		m.set_shader_parameter(&"normal_tex", load(stem + "normal.png"))
		m.set_shader_parameter(&"orm_tex", load(stem + "orm.png"))
		m.set_shader_parameter(&"tint", Vector3.ONE)
		m.set_shader_parameter(&"wear", 0.0)
		return m
	var s := StandardMaterial3D.new()
	s.albedo_texture = load(stem + "albedo.png")
	s.normal_enabled = true
	s.normal_texture = load(stem + "normal.png")
	s.roughness_texture = load(stem + "roughness.png")
	return s
