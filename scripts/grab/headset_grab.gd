class_name HeadsetGrab
extends Grabbable
## The headphones. Node origin = centre between the two cups, local X = ear to ear.
## Carry them freely; bring them to your head to wear them; grip at either ear to take them off.
## Let go anywhere else and they return to the hook.

signal worn(on: bool)
signal hung

enum State { HOOKED, HELD, WORN, RETURNING }

const WEAR_RADIUS := 0.28
const EAR_REACH := 0.16
const EAR_HALF := 0.09
const RETURN_TIME := 0.6
const HOLD_TO_WEAR := 0.25
const HOLD_RADIUS := 0.2

## The player's head (camera). Set by XRRig.register_headset() or directly.
var head: Node3D
## Meshes to hide from the wearer. Defaults to the child "Visual".
@export var visual: Node3D
var hook_transform := Transform3D.IDENTITY
var state: State = State.HOOKED
var _rel := Transform3D.IDENTITY
var _from := Transform3D.IDENTITY
var _t := 0.0
var _hold := 0.0
var _armed := false
var _last_hand: Hand


func _init() -> void:
	handle_radius = 0.09
	reach = 0.06
	finger_curl = PackedFloat32Array([0.4, 0.5, 0.55, 0.6, 0.62])


func _ready() -> void:
	if visual == null:
		visual = get_node_or_null(^"Visual") as Node3D
	hook_transform = global_transform


func is_worn() -> bool:
	return state == State.WORN


func _head_xform() -> Transform3D:
	return head.global_transform


## Where the cups sit when worn: around the ears, a little behind and below the eyes.
func _worn_transform() -> Transform3D:
	var h := _head_xform()
	return h * Transform3D(Basis.IDENTITY, Vector3(0.0, -0.02, 0.06))


func closest_handle_point(world: Vector3) -> Vector3:
	if state == State.WORN and head:
		var w := _worn_transform()
		var l := w * Vector3(-EAR_HALF, 0, 0)
		var r := w * Vector3(EAR_HALF, 0, 0)
		return l if world.distance_squared_to(l) < world.distance_squared_to(r) else r
	return global_position


func handle_distance(world: Vector3) -> float:
	if state == State.WORN:
		if head == null:
			return INF
		# Reported against the same scale as `reach`, so EAR_REACH is the real limit.
		return world.distance_to(closest_handle_point(world)) - (EAR_REACH - reach)
	return world.distance_to(global_position) - handle_radius


func break_distance(_hand: Hand) -> float:
	return 0.0


func locks_glove() -> bool:
	return false


func _on_grab(hand: Hand) -> void:
	var was_worn := state == State.WORN
	if was_worn and head:
		global_transform = _worn_transform()
	_last_hand = hand
	_rel = hand.pose.affine_inverse() * global_transform
	if _rel.origin.length() > 0.12:
		_rel.origin = _rel.origin.limit_length(0.12)
	state = State.HELD
	_hold = 0.0
	_armed = false
	if visual:
		visual.visible = true
	if was_worn:
		worn.emit(false)


func _on_release(_hand: Hand) -> void:
	if state != State.HELD:
		return
	if head and global_position.distance_to(_head_xform().origin) <= WEAR_RADIUS:
		put_on()
	else:
		# On the hook or dropped anywhere else, they end up on the hook.
		_go_home()


func _go_home() -> void:
	state = State.RETURNING
	_from = global_transform.orthonormalized()
	_t = 0.0


func put_on() -> void:
	if state == State.WORN:
		return
	state = State.WORN
	for h in holders.duplicate():
		end_grab(h)
	if visual:
		visual.visible = false
	if head:
		global_transform = _worn_transform()
		if _last_hand:
			_last_hand.pulse(0.3, 0.0, 0.05)
	worn.emit(true)


## Force them back onto the hook (e.g. for a restart).
func reset_to_hook() -> void:
	var was_worn := state == State.WORN
	state = State.HOOKED
	for h in holders.duplicate():
		end_grab(h)
	global_transform = hook_transform
	if visual:
		visual.visible = true
	if was_worn:
		worn.emit(false)


func _step(dt: float) -> void:
	match state:
		State.HELD:
			if holders.is_empty():
				return
			var hand := holders[0]
			global_transform = hand.pose * _rel
			if head == null:
				return
			var d := global_position.distance_to(_head_xform().origin)
			if d > WEAR_RADIUS + 0.04:
				_armed = true
			if _armed and d < HOLD_RADIUS and hand.tracked:
				_hold += dt
				if _hold >= HOLD_TO_WEAR:
					put_on()
			else:
				_hold = 0.0
		State.WORN:
			if head:
				global_transform = _worn_transform()
		State.RETURNING:
			_t = minf(_t + dt / RETURN_TIME, 1.0)
			global_transform = _from.interpolate_with(hook_transform.orthonormalized(), smoothstep(0.0, 1.0, _t))
			if _t >= 1.0:
				global_transform = hook_transform
				state = State.HOOKED
				hung.emit()
