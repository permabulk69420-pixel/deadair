class_name BrainPhrase
extends RefCounted
## A gesture in sound: one or more syllables, each a pitch contour.
## Pitch is 0..1 (lever height), time is in seconds.

const RATE := 30.0
const SHAPE_N := 40
const BAND := 7


class Syllable:
	var t := 0.0
	var d := 0.0
	var c := PackedFloat32Array()
	var tone := 0.0

	func at(u: float) -> float:
		var n := c.size()
		if n == 0:
			return 0.5
		var x := clampf(u, 0.0, 1.0) * float(n - 1)
		var i := int(x)
		if i >= n - 1:
			return c[n - 1]
		return lerpf(c[i], c[i + 1], x - float(i))

	func copy() -> Syllable:
		var s := Syllable.new()
		s.t = t
		s.d = d
		s.c = c.duplicate()
		s.tone = tone
		return s


var syl: Array[Syllable] = []
var _shape := PackedFloat32Array()


func copy() -> BrainPhrase:
	var p := BrainPhrase.new()
	for s in syl:
		p.syl.append(s.copy())
	return p


func count() -> int:
	return syl.size()


func length() -> float:
	return 0.0 if syl.is_empty() else syl[-1].t + syl[-1].d


func voiced() -> float:
	var v := 0.0
	for s in syl:
		v += s.d
	return v


func tone() -> float:
	var v := voiced()
	if v <= 0.0:
		return 0.0
	var a := 0.0
	for s in syl:
		a += s.tone * s.d
	return a / v


func mean() -> float:
	var a := 0.0
	var n := 0
	for s in syl:
		for x in s.c:
			a += x
		n += s.c.size()
	return 0.5 if n == 0 else a / float(n)


func span() -> float:
	var lo := 1.0
	var hi := 0.0
	for s in syl:
		for x in s.c:
			lo = minf(lo, x)
			hi = maxf(hi, x)
	return maxf(0.0, hi - lo)


## x = pitch, y = 1 while sounding, 0 in the gaps.
func sample(time: float) -> Vector2:
	for s in syl:
		if time < s.t:
			return Vector2(s.at(0.0), 0.0)
		if time <= s.t + s.d:
			return Vector2(s.at((time - s.t) / maxf(s.d, 0.001)), 1.0)
	return Vector2(syl[-1].at(1.0) if not syl.is_empty() else 0.5, 0.0)


func add(gap: float, dur: float, contour: PackedFloat32Array, tone_v := 0.0) -> BrainPhrase:
	var s := Syllable.new()
	s.t = length() + (gap if not syl.is_empty() else 0.0)
	s.d = dur
	s.c = contour
	s.tone = tone_v
	syl.append(s)
	_shape = PackedFloat32Array()
	return self


func _touch() -> BrainPhrase:
	_shape = PackedFloat32Array()
	return self


# --- making new gestures out of old ones -------------------------------------

func shifted(by: float) -> BrainPhrase:
	var p := copy()
	for s in p.syl:
		for i in s.c.size():
			s.c[i] = clampf(s.c[i] + by, 0.02, 0.98)
	return p._touch()


func stretched(k: float) -> BrainPhrase:
	var p := copy()
	for s in p.syl:
		s.t *= k
		s.d *= k
	return p._touch()


## Scale pitch movement about the middle: >1 exaggerates, <1 flattens.
func scaled(k: float) -> BrainPhrase:
	var p := copy()
	var m := mean()
	for s in p.syl:
		for i in s.c.size():
			s.c[i] = clampf(m + (s.c[i] - m) * k, 0.02, 0.98)
	return p._touch()


## A poor ear: keeps the broad movement and loses the detail. amount 0..1
func blurred(amount: float) -> BrainPhrase:
	var p := copy()
	for s in p.syl:
		var n := s.c.size()
		var r := int(round(amount * float(n) * 0.35))
		if r < 1:
			continue
		var out := PackedFloat32Array()
		out.resize(n)
		for i in n:
			var a := 0.0
			var w := 0.0
			for j in range(maxi(0, i - r), mini(n, i + r + 1)):
				a += s.c[j]
				w += 1.0
			out[i] = a / w
		s.c = out
	return p._touch()


func first(n: int) -> BrainPhrase:
	var p := copy()
	p.syl.resize(mini(n, p.syl.size()))
	return p._touch()


func last_syllable() -> BrainPhrase:
	var p := BrainPhrase.new()
	if not syl.is_empty():
		var s := syl[-1].copy()
		s.t = 0.0
		p.syl.append(s)
	return p


func with_inverted_end() -> BrainPhrase:
	var p := copy()
	if p.syl.is_empty():
		return p
	var c := p.syl[-1].c
	var a := c[0]
	for i in c.size():
		c[i] = clampf(a - (c[i] - a), 0.02, 0.98)
	p.syl[-1].c = c
	return p._touch()


## Says the end again, moved.
func with_echoed_end(move: float) -> BrainPhrase:
	var p := copy()
	if p.syl.is_empty():
		return p
	var s := p.syl[-1].copy()
	s.t = p.length() + 0.16
	for i in s.c.size():
		s.c[i] = clampf(s.c[i] + move, 0.02, 0.98)
	p.syl.append(s)
	return p._touch()


## A new gesture with this one's rhythm and that one's tune.
func crossed(other: BrainPhrase) -> BrainPhrase:
	var p := copy()
	if other.syl.is_empty():
		return p
	for i in p.syl.size():
		p.syl[i].c = other.syl[i % other.syl.size()].c.duplicate()
	return p._touch()


# --- comparing ---------------------------------------------------------------

## Pitch at SHAPE_N even steps of *voiced* time.
func shape() -> PackedFloat32Array:
	if not _shape.is_empty():
		return _shape
	var out := PackedFloat32Array()
	out.resize(SHAPE_N)
	var total := voiced()
	if total <= 0.0:
		return out
	var k := 0
	var before := 0.0
	for i in SHAPE_N:
		var t := total * (float(i) + 0.5) / float(SHAPE_N)
		while k < syl.size() - 1 and t > before + syl[k].d:
			before += syl[k].d
			k += 1
		out[i] = syl[k].at((t - before) / maxf(syl[k].d, 0.001))
	_shape = out
	return out


## 0..1. Forgiving about key, speed and wobble; strict about shape and rhythm,
## because that is what a person hears as "the same thing".
static func likeness(a: BrainPhrase, b: BrainPhrase) -> float:
	if a == null or b == null or a.syl.is_empty() or b.syl.is_empty():
		return 0.0
	var sa := a.shape()
	var sb := b.shape()
	var ma := 0.0
	var mb := 0.0
	for i in SHAPE_N:
		ma += sa[i]
		mb += sb[i]
	var shift := (mb - ma) / float(SHAPE_N)
	# banded time warp
	var big := 1e9
	var prev := PackedFloat32Array()
	prev.resize(SHAPE_N + 1)
	prev.fill(big)
	prev[0] = 0.0
	for i in range(1, SHAPE_N + 1):
		var cur := PackedFloat32Array()
		cur.resize(SHAPE_N + 1)
		cur.fill(big)
		var x := sa[i - 1] + shift
		for j in range(maxi(1, i - BAND), mini(SHAPE_N, i + BAND) + 1):
			var cost := absf(x - sb[j - 1])
			cur[j] = minf(prev[j - 1] + cost, minf(prev[j], cur[j - 1]) + cost + 0.012)
		prev = cur
	var shape_err := prev[SHAPE_N] / float(SHAPE_N)
	# a flat line "resembles" everything a bit, so measure error against how much it moves
	var move := maxf(0.10, maxf(a.span(), b.span()))
	var shape_score := exp(-pow(shape_err / (0.17 * move + 0.022), 2.0))

	var na := a.syl.size()
	var nb := b.syl.size()
	var rhythm := 1.0
	if na == nb:
		if na > 1:
			var la := maxf(a.length(), 0.01)
			var lb := maxf(b.length(), 0.01)
			var e := 0.0
			for i in na:
				e += absf(a.syl[i].t / la - b.syl[i].t / lb)
				e += 0.5 * absf(a.syl[i].d / la - b.syl[i].d / lb)
			rhythm = exp(-pow(e / float(na) / 0.17, 2.0))
	else:
		rhythm = maxf(0.0, 1.0 - 0.42 * absf(float(na - nb)))
	var tempo := absf(log(maxf(a.length(), 0.05) / maxf(b.length(), 0.05)))
	var tempo_score := 1.0 - clampf((tempo - 0.6) * 0.5, 0.0, 0.4)
	return clampf(shape_score * (0.35 + 0.65 * rhythm) * tempo_score * (1.0 - 0.5 * clampf(absf(shift) - 0.3, 0.0, 1.0)), 0.0, 1.0)


# --- storage -----------------------------------------------------------------

func to_data() -> Array:
	var out := []
	for s in syl:
		var c := []
		for i in 12:
			c.append(snappedf(s.at(float(i) / 11.0), 0.001))
		out.append([snappedf(s.t, 0.001), snappedf(s.d, 0.001), snappedf(s.tone, 0.01), c])
	return out


static func from_data(d: Variant) -> BrainPhrase:
	var p := BrainPhrase.new()
	if not d is Array:
		return p
	for e in d:
		if not (e is Array and e.size() == 4 and e[3] is Array and e[3].size() > 0):
			continue
		var s := Syllable.new()
		s.t = clampf(float(e[0]), 0.0, 60.0)
		s.d = clampf(float(e[1]), 0.03, 12.0)
		s.tone = clampf(float(e[2]), 0.0, 1.0)
		for x in e[3]:
			s.c.append(clampf(float(x), 0.0, 1.0))
		p.syl.append(s)
	return p


## Contour from a few knots with smooth joins, e.g. [0.2, 0.7, 0.4].
static func curve(knots: Array, dur: float) -> PackedFloat32Array:
	var n := maxi(3, int(ceil(dur * RATE)))
	var out := PackedFloat32Array()
	out.resize(n)
	for i in n:
		var x := float(i) / float(n - 1) * float(knots.size() - 1)
		var k := mini(int(x), maxi(0, knots.size() - 2))
		var f := x - float(k)
		f = f * f * (3.0 - 2.0 * f)
		out[i] = knots[0] if knots.size() == 1 else lerpf(knots[k], knots[k + 1], f)
	return out
