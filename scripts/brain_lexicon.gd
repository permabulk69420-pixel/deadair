class_name BrainLexicon
extends RefCounted
## The creature's own words. Different in every save, so nobody can look them up.
## Only rough character is fixed: a warning always falls, a question always lifts.

const HERE := "here"
const COME := "come"
const LIKE := "like"
const NO := "no"
const WARN := "warn"
const ALL := [HERE, COME, LIKE, NO, WARN]

var words := {}


static func make(rng: RandomNumberGenerator) -> BrainLexicon:
	var best: BrainLexicon = null
	var best_worst := 9.0
	for attempt in 24:
		var lx := BrainLexicon.new()
		lx.words = {
			HERE: _here(rng), COME: _come(rng), LIKE: _like(rng), NO: _no(rng), WARN: _warn(rng)}
		var worst := 0.0
		for i in ALL.size():
			for j in range(i + 1, ALL.size()):
				worst = maxf(worst, BrainPhrase.likeness(lx.words[ALL[i]], lx.words[ALL[j]]))
		if worst < best_worst:
			best_worst = worst
			best = lx
		if worst < 0.3:
			break
	return best


func word(w: String) -> BrainPhrase:
	return words[w]


## A stray line for when it thinks nobody is listening: bits of its words, slow.
func song(rng: RandomNumberGenerator) -> BrainPhrase:
	var p := BrainPhrase.new()
	var level := rng.randf_range(0.3, 0.6)
	for i in rng.randi_range(3, 5):
		var from: BrainPhrase = words[ALL[rng.randi() % 3]]
		var s := from.syl[rng.randi() % from.syl.size()]
		var knots := []
		for k in 5:
			knots.append(clampf(level + (s.at(float(k) / 4.0) - s.at(0.0)) * 0.8, 0.05, 0.95))
		p.add(rng.randf_range(0.25, 0.9), maxf(s.d * rng.randf_range(1.6, 2.6), 0.7),
			BrainPhrase.curve(knots, 1.5))
		level = clampf(knots[4] + rng.randf_range(-0.2, 0.2), 0.2, 0.75)
	return p


static func _here(rng: RandomNumberGenerator) -> BrainPhrase:
	var a := rng.randf_range(0.3, 0.42)
	var b := a + rng.randf_range(0.2, 0.3)
	return BrainPhrase.new() \
		.add(0, rng.randf_range(0.35, 0.5), BrainPhrase.curve([a, a + 0.03, a], 0.4)) \
		.add(rng.randf_range(0.12, 0.2), rng.randf_range(0.75, 1.0), BrainPhrase.curve([b, b + 0.04, b - 0.02], 0.9))


static func _come(rng: RandomNumberGenerator) -> BrainPhrase:
	var a := rng.randf_range(0.2, 0.32)
	var dip := rng.randf_range(0.0, 0.14)
	var top := rng.randf_range(0.68, 0.88)
	var p := BrainPhrase.new()
	if rng.randf() < 0.5:
		p.add(0, rng.randf_range(0.25, 0.4), BrainPhrase.curve([a + 0.12, a], 0.3))
		p.add(0.14, rng.randf_range(0.9, 1.2), BrainPhrase.curve([a, a - dip * 0.5, top], 1.0))
	else:
		p.add(0, rng.randf_range(0.9, 1.2), BrainPhrase.curve([a, a - dip, top], 1.0))
		p.add(0.13, rng.randf_range(0.25, 0.4), BrainPhrase.curve([top, top - 0.12], 0.3))
	return p


static func _like(rng: RandomNumberGenerator) -> BrainPhrase:
	var a := rng.randf_range(0.5, 0.62)
	var j := rng.randf_range(0.12, 0.2)
	var p := BrainPhrase.new()
	for i in 3:
		var up := a + j * float(i % 2) + 0.04 * float(i)
		p.add(0.09, 0.2 + 0.14 * float(i), BrainPhrase.curve([up, up + j * 0.7, up + 0.02], 0.3))
	return p


static func _no(rng: RandomNumberGenerator) -> BrainPhrase:
	var a := rng.randf_range(0.14, 0.24)
	return BrainPhrase.new().add(0, rng.randf_range(0.9, 1.2),
		BrainPhrase.curve([a + 0.06, a, a + 0.02, a - 0.06], 1.0), 0.9)


static func _warn(rng: RandomNumberGenerator) -> BrainPhrase:
	var top := rng.randf_range(0.78, 0.92)
	var step := rng.randf_range(0.15, 0.2)
	var drop := rng.randf_range(0.1, 0.18)
	var d := rng.randf_range(0.26, 0.36)
	var p := BrainPhrase.new()
	for i in 4:
		var x := top - step * float(i)
		p.add(0.1, d, BrainPhrase.curve([x, x - drop], d))
	return p


func to_data() -> Dictionary:
	var d := {}
	for w in ALL:
		d[w] = words[w].to_data()
	return d


static func from_data(d: Variant) -> BrainLexicon:
	if not d is Dictionary:
		return null
	var lx := BrainLexicon.new()
	for w in ALL:
		var p := BrainPhrase.from_data(d.get(w))
		if p.syl.is_empty():
			return null
		lx.words[w] = p
	return lx
