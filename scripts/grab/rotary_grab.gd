class_name RotaryGrab
extends Grabbable
## Hand wheel or crank turning about the node's local +Z (point it at the player).
## Positive angle = anticlockwise as seen from +Z.
## WHEEL: take it anywhere on the rim. CRANK: take the orbiting grip.
## Put meshes under `spin_node` to have them turn.

enum Mode { WHEEL, CRANK }

## A limit was reached (-1 = min, 1 = max), with the speed in rad/s.
signal end_stop(end: int, speed: float)

@export var mode: Mode = Mode.WHEEL
## Rim radius, or crank arm length.
@export var radius := 0.14
## Crank grip extends this far along +Z from the wheel plane (offset, then length).
@export var grip_offset := 0.02
@export var grip_length := 0.09
@export var limited := false
@export var min_turns := 0.0
@export var max_turns := 1.0
@export var detent_degrees := 0.0
## Spin-down after release: proportional (1/s) and constant (rad/s2) friction.
@export var friction := 3.0
@export var dry_friction := 1.5
@export var max_speed := 25.0

## Accumulated angle in radians (unbounded unless limited).
var angle := 0.0
## rad/s, signed.
var angular_velocity := 0.0
## Smoothed |angular_velocity|, rad/s; use for the dynamo.
var angular_speed := 0.0
## limited: 0..1 across the range. Otherwise the same as turns.
var value := 0.0
var turns := 0.0
var spin_node: Node3D
var _last: Dictionary = {}
var _detent_index := 0
var _emitted := 0.0


func _init() -> void:
	max_hands = 2
	handle_radius = 0.016
	finger_curl = PackedFloat32Array([0.48, 0.56, 0.57, 0.58, 0.6])


func _ready() -> void:
	if spin_node == null:
		spin_node = get_node_or_null(^"Spin") as Node3D
	if mode == Mode.CRANK:
		max_hands = 1
	set_turns(turns)


func set_turns(t: float) -> void:
	if limited:
		t = clampf(t, min_turns, max_turns)
	angle = t * TAU
	angular_velocity = 0.0
	_detent_index = _detent_of(angle)
	_update()


## Crank grip centre line, local.
func _grip_a() -> Vector3:
	return Vector3(cos(angle) * radius, sin(angle) * radius, grip_offset)


func closest_handle_point(world: Vector3) -> Vector3:
	var t := global_transform
	if mode == Mode.CRANK:
		var a := _grip_a()
		return Geometry3D.get_closest_point_to_segment(world, t * a, t * (a + Vector3(0, 0, grip_length)))
	var p := t.affine_inverse() * world
	var flat := Vector2(p.x, p.y)
	if flat.length_squared() < 1e-8:
		flat = Vector2.RIGHT
	flat = flat.normalized() * radius
	return t * Vector3(flat.x, flat.y, 0.0)


func rod_direction(point: Vector3) -> Vector3:
	var t := global_transform
	if mode == Mode.CRANK:
		return t.basis.z.normalized()
	var p := t.affine_inverse() * point
	return (t.basis * Vector3(-p.y, p.x, 0.0)).normalized()


func lock_frame(_hand: Hand) -> Transform3D:
	if mode == Mode.CRANK:
		# The grip spins freely on its pin: the fist follows it but does not rotate with it.
		var t := global_transform
		return Transform3D(t.basis, t * _grip_a())
	return global_transform * Transform3D(Basis(Vector3.BACK, angle), Vector3.ZERO)


## Angle of the hand round the axis, or NAN too close to it to mean anything.
func _hand_angle(hand: Hand) -> float:
	var p := global_transform.affine_inverse() * hand.grab_point()
	if Vector2(p.x, p.y).length() < 0.03:
		return NAN
	return atan2(p.y, p.x)


func _on_grab(hand: Hand) -> void:
	_last[hand] = _hand_angle(hand)
	angular_velocity = 0.0


func _on_release(hand: Hand) -> void:
	_last.erase(hand)


func _step(dt: float) -> void:
	var old := angle
	if is_held():
		var sum := 0.0
		var weight := 0.0
		for hand in holders:
			var a := _hand_angle(hand)
			var prev: float = _last.get(hand, NAN)
			if not hand.tracked:
				continue
			_last[hand] = a
			if hand.reanchored or is_nan(a) or is_nan(prev):
				continue
			var d := wrapf(a - prev, -PI, PI)
			if absf(d) > 1.6:
				continue
			# Weighted by movement, so a resting second hand does not drag on the first.
			sum += d * absf(d)
			weight += absf(d)
		var delta := sum / weight if weight > 0.0 else 0.0
		angle += delta
		var v := clampf(delta / dt, -max_speed, max_speed)
		angular_velocity = lerpf(angular_velocity, v, 1.0 - exp(-dt * 20.0))
	elif angular_velocity != 0.0:
		angular_velocity *= exp(-friction * dt)
		angular_velocity = move_toward(angular_velocity, 0.0, dry_friction * dt)
		angle += angular_velocity * dt

	if limited:
		var lo := min_turns * TAU
		var hi := max_turns * TAU
		if angle <= lo:
			if old > lo:
				_stop(-1)
			angle = lo
			angular_velocity = maxf(angular_velocity, 0.0)
		elif angle >= hi:
			if old < hi:
				_stop(1)
			angle = hi
			angular_velocity = minf(angular_velocity, 0.0)

	angular_speed = lerpf(angular_speed, absf(angle - old) / dt, 1.0 - exp(-dt * 8.0))
	if angular_speed < 0.01:
		angular_speed = 0.0

	if angle != old:
		if detent_degrees > 0.0:
			var i := _detent_of(angle)
			# One signal per notch passed, so nothing is lost at speed.
			while _detent_index != i:
				_detent_index += signi(i - _detent_index)
				detent.emit(_detent_index)
				pulse_holders(0.25, 0.0, 0.012)
		_update()


func _detent_of(a: float) -> int:
	if detent_degrees <= 0.0:
		return 0
	# Hysteresis of a tenth of a notch, so a resting hand cannot chatter.
	var x := a / deg_to_rad(detent_degrees)
	if x > _detent_index + 1.0 - 1e-4:
		return floori(x + 1e-4)
	if x < _detent_index - 0.1:
		return ceili(x - 1e-4)
	return _detent_index


func _stop(end: int) -> void:
	var speed := absf(angular_velocity)
	end_stop.emit(end, speed)
	pulse_holders(clampf(0.3 + speed * 0.05, 0.0, 0.8), 0.0, 0.035)


func _update() -> void:
	turns = angle / TAU
	value = inverse_lerp(min_turns, max_turns, turns) if limited and max_turns > min_turns else turns
	if spin_node:
		spin_node.rotation = Vector3(0, 0, angle)
	if value != _emitted:
		_emitted = value
		value_changed.emit(value)
