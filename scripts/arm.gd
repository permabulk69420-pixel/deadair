class_name Arm
extends RefCounted
## The claw outside. Your hand moves a little; it moves the same way, bigger.

signal took(item: Node3D)
signal dropped(item: Node3D, in_basket: bool)

const GAIN := 2.2
const SHOULDER := Vector3(0.62, 0.55, -1.15)
const UPPER := 0.95
const FORE := 0.85
const REST := Vector3(0.45, 0.95, -2.15)      ## where the claw floats when nobody's holding it
const BASKET := Vector3(0.0, 0.30, -1.75)
const TOUCH := 0.24

var tip := REST                               ## in the sub
var held: Node3D = null
var closed := 0.0
var moving := 0.0
var elbow := Vector3.ZERO
var _home := REST
var _busy := false


func step(dt: float, handle: Vector3, gripping: bool, sub: Transform3D, items: Array) -> void:
	if gripping and not _busy:
		_home = tip - handle * GAIN
	var goal := (_home + handle * GAIN) if gripping else (tip if held else REST)
	_busy = gripping
	goal = _within(goal)
	var was := tip
	tip = tip.lerp(goal, 1.0 - exp(-dt * (11.0 if gripping else 1.6)))
	moving = lerpf(moving, tip.distance_to(was) / maxf(dt, 1e-4), 1.0 - exp(-dt * 10.0))
	elbow = _bend(tip)
	if held == null and gripping:
		var at := sub * tip
		var best: Node3D = null
		var bd := INF
		for it: Node3D in items:
			var d := it.global_position.distance_to(at) - float(it.get_meta(&"size", 0.15))
			if d < TOUCH and d < bd:
				bd = d
				best = it
		if best:
			held = best
			took.emit(best)
	elif held and not gripping:
		var it := held
		held = null
		dropped.emit(it, over_basket())
	closed = move_toward(closed, 0.85 if held else (0.25 if gripping else 0.45), dt * 4.0)


func over_basket() -> bool:
	var d := tip - BASKET
	return absf(d.x) < 0.48 and absf(d.z) < 0.38 and d.y > -0.25 and d.y < 0.95


## Keep it in reach of the shoulder and out of the glass.
func _within(p: Vector3) -> Vector3:
	var from_glass := p - Vector3(0, 1.42, -0.10)
	if from_glass.length() < 1.32:
		p = Vector3(0, 1.42, -0.10) + from_glass.normalized() * 1.32
	var a := p - SHOULDER
	return SHOULDER + a.limit_length((UPPER + FORE) * 0.985)


func _bend(p: Vector3) -> Vector3:
	var a := p - SHOULDER
	var d := clampf(a.length(), 0.12, UPPER + FORE - 0.001)
	var n := a.normalized()
	var along := (UPPER * UPPER - FORE * FORE + d * d) / (2.0 * d)
	var out := sqrt(maxf(UPPER * UPPER - along * along, 0.0))
	# elbow up and out, like a digger, where you can see it
	var pole := Vector3(0.62, 0.78, 0.05)
	pole = (pole - n * pole.dot(n)).normalized()
	return SHOULDER + n * along + pole * out
