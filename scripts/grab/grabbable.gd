class_name Grabbable
extends Node3D
## Base of everything a hand can take hold of. No physics engine: a handle is a capsule
## (segment + radius) and a hand can take it when within `reach` of its surface.
## The node's scale should stay 1.

signal grabbed(hand: Hand)
signal released(hand: Hand)
signal value_changed(value: float)
signal detent(index: int)
signal highlight_changed(amount: float)

## Handle capsule, relative to handle_frame().
@export var handle_a := Vector3.ZERO
@export var handle_b := Vector3.ZERO
@export var handle_radius := 0.02
@export var reach := 0.07
@export var enabled := true
## thumb, index, middle, ring, little (0 open .. 0.65 controller grip .. 1 fist).
## A 17 mm bar fits at about 0.55; thicker bars need less.
@export var finger_curl := PackedFloat32Array([0.45, 0.53, 0.55, 0.56, 0.58])
@export var max_hands := 1

var holders: Array[Hand] = []
var highlight := 0.0
var highlight_target := 0.0
var _locks: Dictionary = {}
var _highlight_meshes: Array[GeometryInstance3D] = []


func _enter_tree() -> void:
	add_to_group(&"grabbable")


## World-space frame the handle capsule is defined in. Moving parts override this.
func handle_frame() -> Transform3D:
	return global_transform


## Closest point on the handle's centre line.
func closest_handle_point(world: Vector3) -> Vector3:
	var f := handle_frame()
	var a := f * handle_a
	var b := f * handle_b
	if a.is_equal_approx(b):
		return a
	return Geometry3D.get_closest_point_to_segment(world, a, b)


## Distance from the handle's surface (negative inside).
func handle_distance(world: Vector3) -> float:
	return world.distance_to(closest_handle_point(world)) - handle_radius


## Used for the forced release when the real hand strays too far.
func break_distance(hand: Hand) -> float:
	return hand.grab_point().distance_to(closest_handle_point(hand.grab_point()))


func is_held() -> bool:
	return not holders.is_empty()


func can_grab(hand: Hand) -> bool:
	return enabled and not holders.has(hand)


# ---- glove lock ------------------------------------------------------------

func locks_glove() -> bool:
	return true


## Direction (world) of the bar the fist closes round, at `point`. Zero = keep hand's own.
func rod_direction(_point: Vector3) -> Vector3:
	var f := handle_frame()
	return (f.basis * (handle_b - handle_a)).normalized()


## Frame that carries the glove while held (part of the object that the hand rides).
func lock_frame(_hand: Hand) -> Transform3D:
	return handle_frame()


func _capture_lock(hand: Hand) -> void:
	var point := closest_handle_point(hand.grab_point())
	var basis_ := hand.visual_pose().basis
	var rod := rod_direction(point)
	if rod.length_squared() > 0.5:
		# Lay the hole through the fist along the bar, keeping the thumb on the side it was.
		var mine := (basis_ * hand.tube_axis).normalized()
		if rod.dot(mine) < 0.0:
			rod = -rod
		basis_ = Basis(Quaternion(mine, rod)) * basis_
	_locks[hand] = lock_frame(hand).affine_inverse() * Transform3D(basis_, point - basis_ * hand.tube_center)


## World transform for the locked glove.
func grab_point_transform(hand: Hand) -> Transform3D:
	if not _locks.has(hand):
		return hand.visual_pose()
	return lock_frame(hand) * (_locks[hand] as Transform3D)


# ---- driven by GrabSystem --------------------------------------------------

func begin_grab(hand: Hand) -> void:
	holders.append(hand)
	hand.holding = self
	_on_grab(hand)
	_capture_lock(hand)
	hand.pulse(0.35, 0.0, 0.025)
	grabbed.emit(hand)
	hand.grabbed_something.emit(self)


func end_grab(hand: Hand) -> void:
	if not holders.has(hand):
		return
	holders.erase(hand)
	if hand.holding == self:
		hand.holding = null
	_on_release(hand)
	_locks.erase(hand)
	released.emit(hand)
	hand.released_something.emit(self)


func step(dt: float) -> void:
	var h := move_toward(highlight, highlight_target, dt / 0.12)
	if h != highlight:
		highlight = h
		for m in _highlight_meshes:
			m.set_instance_shader_parameter(&"highlight", h)
		highlight_changed.emit(h)
	_step(dt)


## Meshes whose shader has `instance uniform float highlight`.
func add_highlight_mesh(mesh: GeometryInstance3D) -> void:
	_highlight_meshes.append(mesh)


func pulse_holders(amplitude: float, frequency: float = 0.0, seconds: float = 0.02) -> void:
	for h in holders:
		h.pulse(amplitude, frequency, seconds)


func _on_grab(_hand: Hand) -> void:
	pass


func _on_release(_hand: Hand) -> void:
	pass


func _step(_dt: float) -> void:
	pass


## Exact critically damped step towards a fixed target; returns Vector2(position, velocity).
static func critical_step(x: float, v: float, target: float, omega: float, dt: float) -> Vector2:
	var y := x - target
	var c := v + omega * y
	var e := exp(-omega * dt)
	return Vector2(target + (y + c * dt) * e, (v - omega * c * dt) * e)
