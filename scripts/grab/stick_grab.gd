class_name StickGrab
extends Grabbable
## A handle that moves freely in a small box round its home, in all three directions.
## Put meshes under `handle_node`. `offset` is where it's been pushed, in this node's own space.

signal let_go(offset: Vector3)

@export var reach_box := Vector3(0.12, 0.12, 0.12)
@export var spring_home := true
@export var spring_omega := 11.0
@export var weight_omega := 32.0
## Direction of the bar in the fist (local).
@export var rod_axis := Vector3.UP

var offset := Vector3.ZERO
var velocity := Vector3.ZERO
var handle_node: Node3D
var _target := Vector3.ZERO
var _from := Vector3.ZERO


func _ready() -> void:
	if handle_node == null:
		handle_node = get_node_or_null(^"Handle") as Node3D


func handle_frame() -> Transform3D:
	return global_transform * Transform3D(Basis.IDENTITY, offset)


func rod_direction(_point: Vector3) -> Vector3:
	return (global_transform.basis * rod_axis).normalized()


func _local(hand: Hand) -> Vector3:
	return global_transform.affine_inverse() * hand.grab_point()


func _on_grab(hand: Hand) -> void:
	_from = offset - _local(hand)
	_target = offset


func _on_release(_hand: Hand) -> void:
	let_go.emit(offset)


func _step(dt: float) -> void:
	var goal := Vector3.ZERO if spring_home else offset
	var omega := spring_omega
	if is_held():
		var hand := holders[0]
		if hand.reanchored:
			_from = _target - _local(hand)
		if hand.tracked:
			_target = (_local(hand) + _from).clamp(-reach_box, reach_box)
		goal = _target
		omega = weight_omega
	for i in 3:
		var r := critical_step(offset[i], velocity[i], goal[i], omega, dt)
		offset[i] = clampf(r.x, -reach_box[i], reach_box[i])
		velocity[i] = r.y
	if handle_node:
		handle_node.position = offset
	value_changed.emit(offset.length())


## -1..1 on each axis, with a dead spot in the middle and a gentle start.
func steer() -> Vector3:
	var v := Vector3.ZERO
	for i in 3:
		var x := offset[i] / reach_box[i]
		var a := clampf((absf(x) - 0.12) / 0.80, 0.0, 1.0)
		v[i] = signf(x) * a * (0.45 + 0.55 * a)
	return v
