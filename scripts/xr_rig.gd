class_name XRRig
extends XROrigin3D
## The player: XR start-up, camera, two hands, the grab system and the fade quad.
## Add one to the main scene (an XROrigin3D with this script, at the world origin).

## Emitted once, after the first calibration.
signal ready_to_play
signal recentred
## Headset taken off / system menu / app paused, and back again.
signal focus_lost
signal focus_gained
signal fade_finished(alpha: float)

const EYE_MIN := 1.45
const EYE_MAX := 1.75
const EYE_TARGET := 1.60
const SETTLE_FRAMES := 12
const REFRESH_RATE := 72.0

var xr: OpenXRInterface
var is_sim := false
var camera: XRCamera3D
## [left, right]
var hands: Array[Hand] = []
var grabs: GrabSystem
## Only in sim mode: the SimRig driver.
var sim: SimRig
var calibrated := false
var focused := true
var fade_alpha := 0.0

var _fade: MeshInstance3D
var _fade_mat: ShaderMaterial
var _fade_from := 0.0
var _fade_to := 0.0
var _fade_time := 0.0
var _fade_t := 1.0
var _settle := 0
var _session_focused_once := false
var _played := false


func _ready() -> void:
	process_priority = -100
	camera = XRCamera3D.new()
	camera.name = "Head"
	camera.near = 0.04
	camera.far = 400.0
	add_child(camera)

	xr = XRServer.find_interface("OpenXR") as OpenXRInterface
	is_sim = "--sim" in OS.get_cmdline_user_args() or xr == null or not xr.is_initialized()

	grabs = GrabSystem.new()
	grabs.name = "Grabs"
	for side in [Hand.LEFT, Hand.RIGHT]:
		var c := XRController3D.new()
		c.name = "LeftController" if side == Hand.LEFT else "RightController"
		if not is_sim:
			c.tracker = &"left_hand" if side == Hand.LEFT else &"right_hand"
			c.pose = &"grip"
		add_child(c)
		var h := Hand.new()
		h.name = "LeftHand" if side == Hand.LEFT else "RightHand"
		h.side = side
		h.controller = c
		add_child(h)
		hands.append(h)
	grabs.hands = hands
	add_child(grabs)
	_build_fade()

	if is_sim:
		camera.position = Vector3(0, EYE_TARGET, 0)
		sim = SimRig.new()
		sim.name = "Sim"
		sim.rig = self
		add_child(sim)
		calibrated = true
		ready_to_play.emit.call_deferred()
	else:
		_start_xr()


func _start_xr() -> void:
	get_viewport().use_xr = true
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
	xr.environment_blend_mode = XRInterface.XR_ENV_BLEND_MODE_OPAQUE
	xr.session_visible.connect(_set_focus.bind(false))
	xr.session_stopping.connect(_set_focus.bind(false))
	xr.session_focussed.connect(_set_focus.bind(true))
	xr.session_focussed.connect(_request_refresh)
	xr.pose_recentered.connect(recentre)


## 72 Hz, the rate proven on the owner's headset.
func _request_refresh() -> void:
	for r: float in xr.get_available_display_refresh_rates():
		if is_equal_approx(r, REFRESH_RATE):
			xr.display_refresh_rate = r
			break
	Engine.physics_ticks_per_second = roundi(REFRESH_RATE)


func _set_focus(on: bool) -> void:
	# Start-up passes through "visible" on the way to the first focus: not a loss.
	if not _session_focused_once:
		_session_focused_once = on
		return
	if on == focused:
		return
	focused = on
	if on:
		focus_gained.emit()
	else:
		_stop_hands()
		focus_lost.emit()


func _stop_hands() -> void:
	for h in hands:
		h.stop_haptics()


func _notification(what: int) -> void:
	if grabs == null:
		return
	if what == NOTIFICATION_APPLICATION_PAUSED:
		_set_focus(false)
	elif what == NOTIFICATION_APPLICATION_RESUMED:
		_set_focus(true)


## The head (camera) node.
func head() -> Node3D:
	return camera


func head_transform() -> Transform3D:
	return camera.global_transform


## Give a HeadsetGrab the head it can be worn on.
func register_headset(headset: HeadsetGrab) -> void:
	headset.head = camera


## Ask for the calibration to be redone (next few frames).
func recentre() -> void:
	calibrated = false
	_settle = 0


## The origin transform that puts a head at `head_local` (tracking space) at the room centre,
## facing -Z, with a believable eye height.
static func calibration(head_local: Transform3D) -> Transform3D:
	var f := -head_local.basis.z
	if Vector2(f.x, f.z).length() < 0.2:
		# Looking straight up or down: the top of the head gives the heading.
		f = head_local.basis.y * (1.0 if f.y < 0.0 else -1.0)
	var yaw := atan2(-f.x, -f.z)
	var b := Basis(Vector3.UP, -yaw)
	var at := b * head_local.origin
	var eye := head_local.origin.y
	# a cockpit has one seat: your eyes go where the pilot's eyes go, however you're sitting
	var lift := EYE_TARGET - eye
	return Transform3D(b, Vector3(-at.x, lift, -at.z))


func apply_calibration(head_local: Transform3D) -> void:
	grabs.release_all()
	transform = calibration(head_local)
	for h in hands:
		h.reset_tracking()
	calibrated = true
	recentred.emit()


func _head_tracked() -> bool:
	var tracker := XRServer.get_tracker(&"head") as XRPositionalTracker
	if tracker == null:
		return false
	var p := tracker.get_pose(&"default")
	return p != null and p.has_tracking_data


func _process(delta: float) -> void:
	if not is_sim and not calibrated:
		if _head_tracked() and camera.transform.origin.length() > 0.05 and Hand.pose_is_sane(camera.transform):
			_settle += 1
			if _settle >= SETTLE_FRAMES:
				apply_calibration(camera.transform)
				if not _played:
					_played = true
					ready_to_play.emit()
		else:
			_settle = 0
	_step_fade(delta)


# ---- fade ------------------------------------------------------------------

## Fade the view to black (1) or clear (0) over `seconds`.
func fade_to(alpha: float, seconds: float = 0.0) -> void:
	_fade_from = fade_alpha
	_fade_to = clampf(alpha, 0.0, 1.0)
	_fade_time = maxf(seconds, 0.0)
	_fade_t = 0.0
	_step_fade(0.0)


func _step_fade(dt: float) -> void:
	if _fade_t >= 1.0:
		return
	_fade_t = 1.0 if _fade_time <= 0.0 else minf(_fade_t + dt / _fade_time, 1.0)
	fade_alpha = lerpf(_fade_from, _fade_to, _fade_t)
	_fade.visible = fade_alpha > 0.001
	_fade_mat.set_shader_parameter(&"alpha", fade_alpha)
	if _fade_t >= 1.0:
		fade_finished.emit(fade_alpha)


func _build_fade() -> void:
	var shader := Shader.new()
	shader.code = """shader_type spatial;
render_mode unshaded, blend_mix, depth_test_disabled, depth_draw_never, cull_disabled, fog_disabled;
uniform float alpha = 0.0;
void fragment() {
	ALBEDO = vec3(0.0);
	ALPHA = alpha;
}
"""
	_fade_mat = ShaderMaterial.new()
	_fade_mat.shader = shader
	_fade_mat.render_priority = 127
	var quad := QuadMesh.new()
	quad.size = Vector2(3.0, 3.0)
	quad.material = _fade_mat
	_fade = MeshInstance3D.new()
	_fade.name = "Fade"
	_fade.mesh = quad
	_fade.position = Vector3(0, 0, -0.2)
	_fade.sorting_offset = 100.0
	_fade.visible = false
	camera.add_child(_fade)
