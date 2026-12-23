class_name LeverGrab
extends Grabbable
## Pivoting lever. The node origin is the pivot; it turns about local `axis`. `arm` is the pivot
## to handle vector at angle 0. value 0 = min_degrees, 1 = max_degrees.
## Put meshes under `arm_node` to have them swing.

const OVERTRAVEL := 0.02

## A full stroke was completed: direction 1 = reached the top (max), -1 = the bottom.
## speed is the average value units per second over the stroke.
signal stroke_completed(direction: int, speed: float)
signal end_stop(end: int, speed: float)

@export var axis := Vector3.RIGHT
@export var arm := Vector3(0, 0, -0.35)
@export var min_degrees := -30.0
@export var max_degrees := 35.0
@export var start_value := 0.0
@export var spring_return := false
@export var return_value := 0.0
@export var return_omega := 7.0
@export var weight_omega := 18.0
@export var stroke_low := 0.15
@export var stroke_high := 0.85

var value := 0.0
var velocity := 0.0
var angle := 0.0
var strokes := 0
var arm_node: Node3D
var _target := 0.0
var _offset := 0.0
var _emitted := 0.0
var _armed := 0
var _stroke_time := 0.0


func _ready() -> void:
	if arm_node == null:
		arm_node = get_node_or_null(^"Arm") as Node3D
	set_value(start_value)


func set_value(v: float) -> void:
	value = clampf(v, 0.0, 1.0)
	_target = value
	velocity = 0.0
	_armed = 1 if value <= stroke_low else (-1 if value >= stroke_high else 0)
	_update()


func _angle_of(v: float) -> float:
	return deg_to_rad(lerpf(min_degrees, max_degrees, v))


func _swing() -> Basis:
	return Basis(axis.normalized(), _angle_of(value))


func handle_frame() -> Transform3D:
	return global_transform * Transform3D(_swing(), _swing() * arm)


func rod_direction(_point: Vector3) -> Vector3:
	return (global_transform.basis * axis).normalized()


## Hand's position round the pivot, in value units.
func _hand_value(hand: Hand) -> float:
	var n := axis.normalized()
	var p := global_transform.affine_inverse() * hand.grab_point()
	p -= n * p.dot(n)
	var a0 := arm - n * arm.dot(n)
	if p.length() < 0.04 or a0.length() < 0.001:
		return NAN
	var span := deg_to_rad(max_degrees - min_degrees)
	var mid := deg_to_rad((max_degrees + min_degrees) * 0.5)
	# Measured from mid travel so that the wrap point is opposite the working range.
	var a := wrapf(a0.signed_angle_to(p, n) - mid, -PI, PI) + mid
	return (a - deg_to_rad(min_degrees)) / span


func _on_grab(hand: Hand) -> void:
	var h := _hand_value(hand)
	_offset = value - (h if not is_nan(h) else value)
	_target = value


func _step(dt: float) -> void:
	var old := value
	_stroke_time += dt
	if is_held():
		var hand := holders[0]
		var h := _hand_value(hand)
		if hand.tracked and not is_nan(h):
			if hand.reanchored:
				_offset = _target - h
			_target = clampf(h + _offset, -OVERTRAVEL, 1.0 + OVERTRAVEL)
		if weight_omega > 0.0:
			var r := critical_step(value, velocity, _target, weight_omega, dt)
			value = r.x
			velocity = r.y
		else:
			var t := clampf(_target, 0.0, 1.0)
			velocity = (t - value) / dt
			value = t
	elif spring_return:
		var r := critical_step(value, velocity, return_value, return_omega, dt)
		value = r.x
		velocity = r.y
		if absf(value - return_value) < 0.0005 and absf(velocity) < 0.005:
			value = return_value
			velocity = 0.0
	else:
		velocity = 0.0

	if value <= 0.0:
		value = 0.0
		if old > 0.0:
			_stop(0)
		velocity = maxf(velocity, 0.0)
	elif value >= 1.0:
		value = 1.0
		if old < 1.0:
			_stop(1)
		velocity = minf(velocity, 0.0)

	if _armed == 0:
		if value <= stroke_low:
			_armed = 1
			_stroke_time = 0.0
		elif value >= stroke_high:
			_armed = -1
			_stroke_time = 0.0
	elif (_armed == 1 and value >= stroke_high) or (_armed == -1 and value <= stroke_low):
		strokes += 1
		var speed := (stroke_high - stroke_low) / maxf(_stroke_time, dt)
		stroke_completed.emit(_armed, speed)
		pulse_holders(0.4, 0.0, 0.03)
		_armed = -_armed
		_stroke_time = 0.0
	elif (_armed == 1 and value <= stroke_low) or (_armed == -1 and value >= stroke_high):
		_stroke_time = 0.0

	if value != old:
		_update()


func _stop(end: int) -> void:
	var speed := absf(velocity)
	end_stop.emit(end, speed)
	pulse_holders(clampf(0.25 + speed * 0.15, 0.0, 0.8), 0.0, 0.035)


func _update() -> void:
	angle = _angle_of(value)
	if arm_node:
		arm_node.basis = _swing()
	if value != _emitted:
		_emitted = value
		value_changed.emit(value)
