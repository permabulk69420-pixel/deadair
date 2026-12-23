class_name Seabed
extends RefCounted
## What the sub can bump into: the lie of the ground, and a list of simple solids. No physics engine.

var _h := PackedFloat32Array()
var _x0 := -200.0
var _z0 := 60.0
var _w := 0
var _d := 0
var _balls: Array = []      ## [centre, radius]
var _rods: Array = []       ## [a, b, radius]
var _boxes: Array = []      ## [inverse transform, half size, transform]
var _grid := {}
const CELL := 16.0


static func open(dir := "res://world/") -> Seabed:
	var s := Seabed.new()
	var m: Variant = JSON.parse_string(FileAccess.get_file_as_string(dir + "height.json"))
	if m is Dictionary:
		var o: Array = m.get("origin", [-200.0, 60.0])
		var n: Array = m.get("size", [0, 0])
		s._x0 = float(o[0])
		s._z0 = float(o[1])
		s._w = int(n[0])
		s._d = int(n[1])
		s._h = FileAccess.get_file_as_bytes(dir + "height.bin").to_float32_array()
	if s._h.size() < s._w * s._d:
		s._w = 0
	if not FileAccess.file_exists(dir + "colliders.json"):
		return s
	var c: Variant = JSON.parse_string(FileAccess.get_file_as_string(dir + "colliders.json"))
	if c is Dictionary:
		s._solids(c)
	return s


## Made from a function instead of a file, for tests.
static func shaped(f: Callable, x0: float, z0: float, w: int, d: int) -> Seabed:
	var s := Seabed.new()
	s._x0 = x0
	s._z0 = z0
	s._w = w
	s._d = d
	s._h.resize(w * d)
	for j in d:
		for i in w:
			s._h[j * w + i] = f.call(x0 + i, z0 - j)
	return s


func _v3(a: Variant) -> Vector3:
	return Vector3(float(a[0]), float(a[1]), float(a[2]))


func _solids(c: Dictionary) -> void:
	for e: Dictionary in c.get("colliders", []):
		match String(e.type):
			"sphere":
				add_ball(_v3(e.c), float(e.r))
			"capsule":
				add_rod(_v3(e.a), _v3(e.b), float(e.r))
			"box":
				var q: Array = e.get("q", [0, 0, 0, 1])
				add_box(Transform3D(Basis(Quaternion(q[0], q[1], q[2], q[3]).normalized()), _v3(e.c)), _v3(e.half))
	for e in c.get("spheres", []):
		add_ball(_v3(e.c), float(e.r))
	for e in c.get("capsules", []):
		add_rod(_v3(e.a), _v3(e.b), float(e.r))
	for e in c.get("boxes", []):
		var q: Array = e.get("q", [0, 0, 0, 1])
		add_box(Transform3D(Basis(Quaternion(q[0], q[1], q[2], q[3]).normalized()), _v3(e.c)), _v3(e.h))


func add_ball(p: Vector3, r: float) -> void:
	_balls.append([p, r])
	_index(["b", _balls.size() - 1], p, r)


func add_rod(a: Vector3, b: Vector3, r: float) -> void:
	_rods.append([a, b, r])
	_index(["r", _rods.size() - 1], (a + b) * 0.5, a.distance_to(b) * 0.5 + r)


func add_box(t: Transform3D, half: Vector3) -> void:
	_boxes.append([t.affine_inverse(), half, t])
	_index(["x", _boxes.size() - 1], t.origin, half.length())


func _index(ref: Array, p: Vector3, r: float) -> void:
	r += 3.0
	for i in range(floori((p.x - r) / CELL), floori((p.x + r) / CELL) + 1):
		for j in range(floori((p.z - r) / CELL), floori((p.z + r) / CELL) + 1):
			var k := Vector2i(i, j)
			if not _grid.has(k):
				_grid[k] = []
			_grid[k].append(ref)


func ground(x: float, z: float) -> float:
	if _w < 2 or _d < 2:
		return -1000.0
	var u := clampf(x - _x0, 0.0, _w - 1.001)
	var v := clampf(_z0 - z, 0.0, _d - 1.001)
	var i := int(u)
	var j := int(v)
	var fu := u - i
	var fv := v - j
	var a := j * _w + i
	return lerpf(lerpf(_h[a], _h[a + 1], fu), lerpf(_h[a + _w], _h[a + _w + 1], fu), fv)


func slope(x: float, z: float) -> Vector3:
	return Vector3(ground(x - 1, z) - ground(x + 1, z), 2.0, ground(x, z - 1) - ground(x, z + 1)).normalized()


## Push a ball out of everything. Returns {pos, normal, depth, what}; depth 0 = free.
func push_out(p: Vector3, r: float) -> Dictionary:
	var out := {"pos": p, "normal": Vector3.ZERO, "depth": 0.0, "what": 0}
	for pass_ in 3:
		var moved := false
		var g := ground(out.pos.x, out.pos.z)
		var n := slope(out.pos.x, out.pos.z)
		# height above ground, corrected for slope, is the distance to it
		var gap: float = (out.pos.y - g) * n.y - r
		if gap < 0.0:
			moved = _shove(out, n, -gap, 0) or moved
		for ref in _grid.get(Vector2i(floori(out.pos.x / CELL), floori(out.pos.z / CELL)), []):
			var c := Vector3.ZERO
			var rr := 0.0
			match ref[0]:
				"b":
					c = _balls[ref[1]][0]
					rr = _balls[ref[1]][1]
				"r":
					var e: Array = _rods[ref[1]]
					c = Geometry3D.get_closest_point_to_segment(out.pos, e[0], e[1])
					rr = e[2]
				"x":
					var e: Array = _boxes[ref[1]]
					var l: Vector3 = (e[0] as Transform3D) * (out.pos as Vector3)
					var h: Vector3 = e[1]
					var q := l.clamp(-h, h)
					if q.is_equal_approx(l):
						# inside: leave by the nearest face
						var best := 0
						for k in 3:
							if h[k] - absf(l[k]) < h[best] - absf(l[best]):
								best = k
						var axis := Vector3.ZERO
						axis[best] = signf(l[best]) if l[best] != 0.0 else 1.0
						moved = _shove(out, ((e[2] as Transform3D).basis * axis).normalized(), h[best] - absf(l[best]) + r, 1) or moved
						continue
					c = (e[2] as Transform3D) * q
			var away: Vector3 = out.pos - c
			var d := away.length()
			if d < r + rr and d > 0.0001:
				moved = _shove(out, away / d, r + rr - d, 1) or moved
		if not moved:
			break
	return out


func _shove(out: Dictionary, n: Vector3, by: float, what: int) -> bool:
	out.pos += n * by
	if by > out.depth:
		out.depth = by
		out.normal = n
		out.what = what
	return by > 0.0005
