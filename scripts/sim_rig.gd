class_name SimRig
extends Node
## Scripted stand-in for the headset and controllers. It only moves the camera and controller
## nodes and sets the analog grip; everything downstream is the same code as on the device.
## Use: `-- --sim`, then rig.sim.move_hand(...), rig.sim.set_grip(...), or rig.sim.run(seconds).

signal move_finished(side: int)

var rig: XRRig
var _moves: Array = [null, null]


func _ready() -> void:
	process_priority = -200
	for side in 2:
		rig.hands[side].controller.transform = rest_pose(side)
		rig.hands[side].grip_override = 0.0


static func rest_pose(side: int) -> Transform3D:
	var x := -0.22 if side == Hand.LEFT else 0.22
	return Transform3D(Basis(Vector3.RIGHT, deg_to_rad(60.0)), Vector3(x, 1.12, -0.32))


## Glide a hand's grip pose to `xform` (tracking space) over `seconds`.
func move_hand(side: int, xform: Transform3D, seconds: float = 0.0) -> void:
	var c: XRController3D = rig.hands[side].controller
	if seconds <= 0.0:
		_moves[side] = null
		c.transform = xform
		return
	_moves[side] = {"from": c.transform.orthonormalized(), "to": xform, "t": 0.0, "d": seconds}


## Move keeping the current orientation.
func move_hand_to(side: int, position: Vector3, seconds: float = 0.0) -> void:
	move_hand(side, Transform3D(rig.hands[side].controller.transform.basis, position), seconds)


func set_grip(side: int, v: float) -> void:
	rig.hands[side].grip_override = clampf(v, 0.0, 1.0)


## Head direction in degrees. yaw 0 = front (-Z), positive = to the right; pitch up positive.
func look_at_yaw(yaw: float, pitch: float = 0.0) -> void:
	rig.camera.basis = Basis(Vector3.UP, deg_to_rad(-yaw)) * Basis(Vector3.RIGHT, deg_to_rad(pitch))


func set_head(position: Vector3) -> void:
	rig.camera.position = position


func is_moving(side: int) -> bool:
	return _moves[side] != null


## Advance the scripted motion by dt (does not step the grab system).
func step(dt: float) -> void:
	for side in 2:
		var m: Variant = _moves[side]
		if m == null:
			continue
		m.t = minf(m.t + dt / m.d, 1.0)
		rig.hands[side].controller.transform = (m.from as Transform3D).interpolate_with(m.to, m.t)
		if m.t >= 1.0:
			_moves[side] = null
			move_finished.emit(side)


## Deterministically run motion and grabbing for `seconds` in fixed steps, right now.
func run(seconds: float, dt: float = 1.0 / 72.0) -> void:
	var was := rig.grabs.auto
	rig.grabs.auto = false
	for i in maxi(1, roundi(seconds / dt)):
		step(dt)
		rig.grabs.step(dt)
	rig.grabs.auto = was


func _process(delta: float) -> void:
	# When a test has taken the clock (grabs.auto off), it drives the motion too.
	if rig.grabs.auto:
		step(delta)
