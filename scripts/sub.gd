class_name Sub
extends Node3D
## The boat. You push a handle; it goes that way, with a little weight behind it.

signal bumped(speed: float, normal: Vector3, what: int)

const RADIUS := 1.45
const CENTRE := Vector3(0, 1.25, -0.2)       ## of the collision ball, in the sub
const AHEAD := 4.3
const ASTERN := 2.4
const RISE := 2.6
const TURN := 0.62                            ## radians a second, about 35 degrees

var bed: Seabed
var velocity := Vector3.ZERO                  ## world
var spin := 0.0
var yaw := 0.0
var wish := Vector3.ZERO                      ## x turn, y rise, z ahead(-)/astern(+), each -1..1
var strain := 0.0
var power := 1.0
var top := -2.2                               ## can't come out of the water
var lean := Vector2.ZERO
var hold := false                             ## director: stay put
var drift := Vector3.INF                      ## director: while held, float over here
var drift_yaw := 0.0
var _t := 0.0


func depth() -> float:
	return maxf(0.0, -(global_position.y + 1.6))


func speed() -> float:
	return velocity.length()


func place(p: Vector3, heading := 0.0) -> void:
	global_position = p
	yaw = heading
	velocity = Vector3.ZERO
	spin = 0.0
	basis = Basis(Vector3.UP, yaw)


func step(dt: float) -> void:
	_t += dt
	var w := wish * power
	if hold:
		w = Vector3.ZERO
	# turning settles quickly; the hull carries on
	spin += (-w.x * TURN - spin) * (1.0 - exp(-dt * 3.4))
	yaw = wrapf(yaw + spin * dt, -PI, PI)
	var face := Basis(Vector3.UP, yaw)
	var ahead := -w.z * (AHEAD if w.z < 0.0 else ASTERN)
	var want := face * Vector3(0, 0, -ahead) + Vector3.UP * w.y * RISE
	if hold and drift.is_finite():
		want = (drift - global_position) * 0.4
		want = want.limit_length(0.95)
		spin += (clampf(angle_difference(yaw, drift_yaw) * 0.6, -0.2, 0.2) - spin) * (1.0 - exp(-dt * 2.0))
	var k := 1.15 if want.length_squared() > velocity.length_squared() else 0.85
	velocity += (want - velocity) * (1.0 - exp(-dt * k))
	# it won't slide sideways like a puck: water grips the hull
	var side := face.x
	velocity -= side * velocity.dot(side) * (1.0 - exp(-dt * 1.6))
	strain = (want - velocity).length() / AHEAD

	var p := global_position + velocity * dt
	if p.y > top:
		p.y = top
		velocity.y = minf(velocity.y, 0.0)
	if bed:
		var c := p + face * CENTRE
		var hit := bed.push_out(c, RADIUS)
		if hit.depth > 0.0:
			p += hit.pos - c
			var into: float = velocity.dot(hit.normal)
			if into < 0.0:
				velocity -= hit.normal * into * 1.25
				if -into > 0.35:
					bumped.emit(-into, hit.normal, hit.what)
	global_position = p
	# A hint of lean, never enough to turn a stomach.
	var fwd := velocity.dot(-face.z) / AHEAD
	lean = lean.lerp(Vector2(fwd * 0.028 + velocity.y / RISE * 0.02, spin * 0.055), 1.0 - exp(-dt * 1.8))
	basis = face * Basis(Vector3.RIGHT, -lean.x + 0.004 * sin(_t * 0.7)) * Basis(Vector3.BACK, lean.y + 0.004 * sin(_t * 0.53))
