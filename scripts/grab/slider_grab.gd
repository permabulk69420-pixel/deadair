class_name SliderGrab
extends Grabbable
## A handle on a straight rail. The node origin is the handle's position at value 0; value 1 is
## `length` metres along `axis` (local). Put meshes under `handle_node` to have them ride along.

const OVERTRAVEL := 0.02

## end: 0 or 1; speed: value units per second when it hit.
signal end_stop(end: int, speed: float)

@export var axis := Vector3.UP
@export var length := 0.3
@export var start_value := 0.0
@export var spring_return := false
@export var return_value := 0.0
@export var return_omega := 9.0
## 0 = follows the hand exactly; otherwise natural frequency of the lag (10 heavy .. 40 light).
@export var weight_omega := 0.0
## Values with a notch, e.g. [0, 0.25, 0.5, 0.75, 1].
@export var detent_values := PackedFloat32Array()
## Direction of the bar across the handle (local), for the glove.
@export var rod_axis := Vector3.RIGHT

var value := 0.0
var velocity := 0.0
var handle_node: Node3D
var _target := 0.0
var _offset := 0.0
var _emitted := 0.0
var _speed := 0.0


func _ready() -> void:
	if handle_node == null:
		handle_node = get_node_or_null(^"Handle") as Node3D
	set_value(start_value)


func set_value(v: float) -> void:
	value = clampf(v, 0.0, 1.0)
	_target = value
	velocity = 0.0
	_place()
	_emit()


func handle_local() -> Vector3:
	return axis.normalized() * length * value


func handle_frame() -> Transform3D:
	return global_transform * Transform3D(Basis.IDENTITY, handle_local())


func rod_direction(_point: Vector3) -> Vector3:
	return (global_transform.basis * rod_axis).normalized()


func _along(world: Vector3) -> float:
	return (global_transform.affine_inverse() * world).dot(axis.normalized()) / maxf(length, 0.001)


func _on_grab(hand: Hand) -> void:
	_offset = value - _along(hand.grab_point())
	_target = value


func _step(dt: float) -> void:
	var old := value
	if is_held():
		var hand := holders[0]
		if hand.reanchored:
			_offset = clampf(_target, 0.0, 1.0) - _along(hand.grab_point())
		if hand.tracked:
			# A little past the ends, so a weighted handle meets its stop firmly.
			_target = clampf(_along(hand.grab_point()) + _offset, -OVERTRAVEL, 1.0 + OVERTRAVEL)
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

	_speed = lerpf(_speed, absf(value - old) / dt, 0.35)
	var hit := maxf(absf(velocity), _speed)
	if value <= 0.0:
		value = 0.0
		if old > 0.0:
			_stop(0, hit)
		velocity = maxf(velocity, 0.0)
	elif value >= 1.0:
		value = 1.0
		if old < 1.0:
			_stop(1, hit)
		velocity = minf(velocity, 0.0)

	if value != old:
		for i in detent_values.size():
			var m := detent_values[i]
			if (old < m and value >= m) or (old > m and value <= m):
				detent.emit(i)
				pulse_holders(0.3, 0.0, 0.015)
		_place()
		_emit()


func _stop(end: int, speed: float) -> void:
	end_stop.emit(end, speed)
	pulse_holders(clampf(0.25 + speed * 0.2, 0.0, 0.8), 0.0, 0.035)


func _place() -> void:
	if handle_node:
		handle_node.position = handle_local()


func _emit() -> void:
	if absf(value - _emitted) > 1e-5 or ((value == 0.0 or value == 1.0) and value != _emitted):
		_emitted = value
		value_changed.emit(value)
