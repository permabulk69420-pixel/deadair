class_name CreatureBrain
extends RefCounted
## What's out there. It takes turns, copies, steals, asks, gets bored, gets hurt
## and remembers. It knows nothing about the scene: feed it what it can hear, read
## back what it's doing.

signal said(kind: String, phrase: BrainPhrase)
signal knocked(strength: float, bearing: float)
signal event(what: String)

enum Mode { IDLE, LISTEN, THINK, PERFORM }

const PHRASE_GAP := 0.62       ## silence that ends your turn
const PHRASE_MAX := 9.0
const HEAR_MIN := 0.12
const WORD_SURE := 0.7
const FAR := 340.0
const TOUCH := 2.4             ## metres from the centre of the room: against the hull

# --- in ---
var min_distance := 300.0      ## the night decides how close it's allowed yet
var pinned_away := false       ## director: keep it out of the way

# --- out ---
var voice_on := false
var voice_p := 0.5
var loud := 0.0
var growl := 0.0
var breath := 0.25
var tone := 0.3
var borrow := 0.0
var bearing := 0.0             ## radians, clockwise from the front of the room
var distance := 320.0
var speed := 0.0
var kind := ""                 ## what it's saying right now

# --- what it carries from night to night ---
var night := 1
var trust := 0.0
var lexicon: BrainLexicon
var memory: Array[Dictionary] = []   ## {ph, n, at}
var your_name: BrainPhrase = null    ## what it calls you
var theft := 0.0                     ## how much of your voice it has kept

# --- the present ---
var mode := Mode.IDLE
var exchanges := 0
var aware := false
var offence := 0.0
var tonight: Array[BrainPhrase] = []
var clock := 0.0
var silence := 0.0             ## since you last made a sound it could hear
var quiet := 0.0               ## since it last did anything
var counts := {}

var rng := RandomNumberGenerator.new()

var _plan: Array[Dictionary] = []
var _step := {}
var _step_t := 0.0
var _cap: BrainPhrase = null
var _cap_t := 0.0
var _cap_acc := 0.0
var _cap_gap := 0.0
var _cap_syl: BrainPhrase.Syllable = null
var _cap_tone := 0.0
var _held := 0.0
var _was_on := false
var _overlap := 0.0
var _jobs: Array = []
var _sims := {}
var _thinking_of: BrainPhrase = null
var _asked: BrainPhrase = null
var _asked_at := -99.0
var _misses := 0
var _level := 0                ## how hard a tune it dares ask of you
var _same_word := 0
var _last_word := ""
var _bang_at := -60.0
var _warned_at := -99.0
var _charging := false
var _charge_at := 0.0
var _last_kinds: Array[String] = []
var _dist_target := 320.0
var _bearing_v := 0.0
var _bearing_goal := 0.0
var _duet := false
var _duet_t := 0.0
var _duet_p := 0.5
var _duet_tail := 0.0
var _duet_cool := 0.0
var _next_idle := 6.0
var _your_gap := 0.0
var _rough_run := 0
var _wob := 0.0
var _insist := false
var _loud_v := 0.0
var _hiding := 0.0
var _flags := {}


func _init(seed_value := 0) -> void:
	if seed_value != 0:
		rng.seed = seed_value
	else:
		rng.randomize()
	lexicon = BrainLexicon.make(rng)
	bearing = rng.randf_range(0.6, 1.4) * (1.0 if rng.randf() < 0.5 else -1.0)
	_bearing_goal = bearing


# =============================================================================
#  every frame
# =============================================================================

## on/p/tone: the console voice. ear: 0..1, how much of it reaches the creature.
func tick(dt: float, on: bool, p: float, your_tone: float, ear: float) -> void:
	dt = clampf(dt, 0.0, 0.1)
	clock += dt
	quiet += dt
	_duet_cool -= dt
	_hiding = maxf(0.0, _hiding - dt)
	offence = maxf(0.0, offence - dt * 0.004)
	var heard := on and ear > HEAR_MIN and _hiding <= 0.0
	_listen(dt, heard, p, your_tone)
	_follow(dt, heard, p)
	if mode == Mode.THINK:
		_think()
	if mode == Mode.PERFORM and not _duet:
		_perform(dt)
	if mode == Mode.IDLE:
		_idle()
	_move(dt)
	_shape_voice(dt)


func _listen(dt: float, heard: bool, p: float, your_tone: float) -> void:
	if heard:
		silence = 0.0
		_held += dt
		if not _was_on or _cap_syl == null:
			_begin_syllable()
		_cap_acc += dt
		_cap_tone += (your_tone - _cap_tone) * minf(1.0, dt * 6.0)
		while _cap_acc >= 1.0 / BrainPhrase.RATE:
			_cap_acc -= 1.0 / BrainPhrase.RATE
			_cap_syl.c.append(clampf(p, 0.0, 1.0))
		_cap_t += dt
		_cap_syl.d = _cap_t - _cap_syl.t
		_cap_gap = 0.0
		if mode == Mode.PERFORM and not _duet:
			_overlap += dt
			if _overlap > 0.2 and voice_on and not _step.get("solid", false):
				_hush()
			elif not voice_on and not _step.get("solid", false) and not _next_solid():
				_drop_plan()       # you spoke first, so it lets you
				mode = Mode.LISTEN
		elif (mode == Mode.THINK and not _insist) or mode == Mode.IDLE:
			mode = Mode.LISTEN
		if _cap_t > PHRASE_MAX and not _duet:
			# you won't let it get a word in, so it talks over you
			_end_phrase()
			_insist = mode == Mode.THINK
	else:
		silence += dt
		if _was_on:
			_end_syllable()
		_held = 0.0
		_overlap = maxf(0.0, _overlap - dt)
		if _cap != null:
			_cap_gap += dt
			_cap_t += dt
			if _cap_gap > PHRASE_GAP:
				_end_phrase()
	_was_on = heard


func _begin_syllable() -> void:
	if _cap == null:
		_cap = BrainPhrase.new()
		_cap_t = 0.0
		_cap_acc = 1.0 / BrainPhrase.RATE
	elif _cap_gap > 0.0:
		_your_gap = _cap_gap
	_cap_syl = BrainPhrase.Syllable.new()
	_cap_syl.t = _cap_t


func _end_syllable() -> void:
	if _cap == null or _cap_syl == null:
		return
	if _cap_syl.d >= 0.07 and _cap_syl.c.size() >= 2:
		_cap_syl.tone = _cap_tone
		_cap.syl.append(_cap_syl)
	_cap_syl = null


func _end_phrase() -> void:
	if _cap_syl != null:
		_end_syllable()
	var ph := _cap
	_cap = null
	if ph == null or ph.syl.is_empty():
		if mode == Mode.LISTEN:
			mode = Mode.IDLE
		return
	var t0 := ph.syl[0].t
	for s in ph.syl:
		s.t -= t0
	if ph.count() > 8:
		ph.syl.resize(8)
	if mode == Mode.LISTEN:
		_consider(ph)


# =============================================================================
#  thinking — one comparison a frame, so it never costs a dropped frame
# =============================================================================

func _consider(ph: BrainPhrase) -> void:
	mode = Mode.THINK
	_thinking_of = ph
	_sims = {"word": "", "word_s": 0.0, "mem": -1, "mem_s": 0.0, "ask": 0.0}
	_jobs.clear()
	if _asked != null and clock - _asked_at < 22.0:
		_jobs.append(["ask", _asked])
	for w in BrainLexicon.ALL:
		_jobs.append([w, lexicon.word(w)])
	for i in memory.size():
		_jobs.append([i, memory[i].ph])


func _think() -> void:
	if not _jobs.is_empty():
		var j: Array = _jobs.pop_back()
		var s := BrainPhrase.likeness(_thinking_of, j[1])
		if j[0] is int:
			if s > _sims.mem_s:
				_sims.mem_s = s
				_sims.mem = j[0]
		elif j[0] == "ask":
			_sims.ask = s
		elif s > _sims.word_s:
			_sims.word_s = s
			_sims.word = j[0]
		return
	var ph := _thinking_of
	_thinking_of = null
	_answer(ph)


func _answer(ph: BrainPhrase) -> void:
	exchanges += 1
	theft = minf(1.0, theft + 0.012 + 0.004 * float(ph.count()))
	var idx := _remember(ph)
	var rough := ph.tone() > 0.72
	_rough_run = _rough_run + 1 if rough else maxi(0, _rough_run - 1)
	_plan.clear()

	if not aware:
		_first_contact(ph)
		return

	if _rough_run >= 3:
		_rough_run = 0
		offence = minf(1.0, offence + 0.35)
		_nudge_trust(-0.08)
		_wait(0.25)
		_say(BrainLexicon.NO, lexicon.word(BrainLexicon.NO), {"growl": 1.0, "loud": 1.0})
		if distance < 40.0 and offence > 0.5:
			_wait(0.5)
			_knock(0.9)
		_go(maxf(distance * 1.8, 25.0))
		_begin("no")
		return

	# it asked you something
	if _asked != null and clock - _asked_at < 22.0:
		if _sims.ask >= 0.5:
			_misses = 0
			_asked = null
			_level += 1
			_nudge_trust(0.07)
			_wait(_beat() * 0.6)
			_say(BrainLexicon.LIKE, lexicon.word(BrainLexicon.LIKE), {"loud": 0.95})
			_go(distance * 0.55)
			if rng.randf() < 0.7:
				_wait(rng.randf_range(1.2, 2.0))
				_ask_new()
			_begin("right")
			return
		if _sims.ask >= 0.26:
			# you're trying
			_misses += 1
			_nudge_trust(0.01)
			if _misses >= 3 and clock - _bang_at > 80.0:
				_misses = 0
				_asked = null
				_level = maxi(0, _level - 1)
				_bang_at = clock
				_wait(rng.randf_range(2.5, 3.5))
				_knock(0.75 if distance < 60.0 else 0.35)
				event.emit("lost_patience")
				_begin("bang")
				return
			if _misses < 3:
				_wait(_beat())
				# slower, bigger: the way you'd talk to a child
				_say("teach", _asked.stretched(1.25).scaled(1.15), {"loud": 1.0, "ask": "again", "want": _asked})
				_begin("teach")
				return
		# you're doing your own thing. Fine, that's more interesting.
		_asked = null
		_misses = 0

	# you used one of its words
	if _sims.word_s >= WORD_SURE:
		_same_word = _same_word + 1 if _sims.word == _last_word else 0
		_last_word = _sims.word
		if _same_word < 2:
			_heard_word(_sims.word)
			return
		# bored of that one
		_same_word = 0
		_nudge_trust(0.02)
		_wait(_beat())
		_ask_new()
		_go(distance * 0.75)
		_begin("question")
		return

	_nudge_trust(0.015)
	var choice := _choose(ph, idx)
	match choice:
		"echo":
			_wait(_beat())
			_say("echo", _as_it_hears(ph), {"growl": ph.tone() * 0.85})
			_go(distance * 0.75)
		"vary":
			_wait(_beat())
			_say("vary", _twist(ph), {"growl": ph.tone() * 0.85})
			_go(distance * 0.75)
		"count":
			_wait(_beat() * 0.7)
			_knock_rhythm(ph)
			_go(distance * 0.9)
		"finish":
			var m: BrainPhrase = memory[_sims.mem].ph if _sims.mem >= 0 else ph
			_wait(_beat())
			_say("finish", _sung(m.first(m.count() - 1)), {"ask": "finish", "want": m})
		"question":
			_wait(_beat())
			_say("echo", _sung(ph.last_syllable()), {"loud": 0.7})
			_wait(0.7)
			_ask_new()
		"name":
			_wait(_beat())
			_say("name", _sung(your_name), {"loud": 0.9})
	_begin(choice)


func _first_contact(ph: BrainPhrase) -> void:
	aware = true
	event.emit("noticed")
	# It stops dead. Then, not sure it heard right, it tries your first sound back.
	_wait(1.5)
	_say("echo", _as_it_hears(ph.first(1)), {"loud": 0.7, "breath": 0.7})
	_wait(1.1)
	_say("echo", _as_it_hears(ph), {"loud": 0.85})
	_go(distance * 0.7)
	_begin("first")


func _heard_word(w: String) -> void:
	event.emit("you_said_" + w)
	match w:
		BrainLexicon.WARN when clock - _warned_at < 25.0:
			# you're saying it back: you understood
			_wait(_beat() * 0.6)
			_say(BrainLexicon.LIKE, lexicon.word(BrainLexicon.LIKE).first(2), {"loud": 0.8})
			_nudge_trust(0.05)
		BrainLexicon.WARN:
			# it believes you
			_wait(0.15)
			_say("fright", lexicon.word(w).first(1).shifted(0.1), {"loud": 1.0, "breath": 0.8})
			_go(maxf(180.0, distance * 3.0))
			_hiding = 14.0
			_wait(14.0)
			_say(BrainLexicon.HERE, lexicon.word(BrainLexicon.HERE), {"loud": 0.5, "breath": 0.7})
		BrainLexicon.COME:
			_wait(_beat() * 0.5)
			_say(BrainLexicon.LIKE, lexicon.word(BrainLexicon.LIKE), {})
			_go(distance * 0.4)
			_nudge_trust(0.05)
		BrainLexicon.NO:
			_wait(_beat())
			_say(BrainLexicon.HERE, lexicon.word(BrainLexicon.HERE).shifted(-0.1), {"loud": 0.4, "breath": 0.6})
			_go(distance * 2.2 + 8.0)
		_:
			_wait(_beat() * 0.6)
			_say(w, lexicon.word(w), {})
			_nudge_trust(0.04)
			_go(distance * 0.7)
	_begin("word")


func _choose(ph: BrainPhrase, _idx: int) -> String:
	if exchanges <= 3:
		return "echo"
	if distance < 55.0 and not _flags.has("counted") and ph.count() <= 6:
		_flags.counted = true
		return "count"
	var w := {"echo": 0.8, "vary": 0.75, "question": 0.6}
	if distance < 55.0 and ph.count() <= 6:
		w.count = 0.4
	if exchanges > 6 and _sims.mem >= 0 and _sims.mem_s > 0.45 and memory[_sims.mem].ph.count() >= 3:
		w.finish = 0.6
	if your_name != null and exchanges > 7:
		w.name = 0.12
	for k in w:
		if _last_kinds.size() > 0 and _last_kinds[-1] == k:
			w[k] *= 0.25
		elif _last_kinds.has(k):
			w[k] *= 0.7
	var total := 0.0
	for k in w:
		total += w[k]
	var r := rng.randf() * total
	for k in w:
		r -= w[k]
		if r <= 0.0:
			return k
	return "echo"


## Sings you something and waits. First its own "come here"; after that it makes
## things up out of your gestures and its own, a bit longer each time you get one.
func _ask_new() -> void:
	var ph: BrainPhrase
	if _level == 0 and not _flags.has("asked_come"):
		_flags.asked_come = true
		ph = lexicon.word(BrainLexicon.COME)
	else:
		ph = _invent()
	_say("question", ph, {"ask": "new", "loud": 0.95})


func _invent() -> BrainPhrase:
	var p := BrainPhrase.new()
	var n := clampi(1 + (_level + 1) / 2, 2, 5)
	var level := rng.randf_range(0.35, 0.6)
	for i in n:
		var src: BrainPhrase
		if not memory.is_empty() and rng.randf() < 0.5:
			src = memory[rng.randi() % memory.size()].ph
		else:
			src = lexicon.word(BrainLexicon.ALL[rng.randi() % 3])
		var s: BrainPhrase.Syllable = src.syl[rng.randi() % src.syl.size()]
		var a := s.at(0.0)
		var knots := [level, level + s.at(0.5) - a, level + s.at(1.0) - a]
		if absf(knots[2] - knots[0]) < 0.08 and absf(knots[1] - knots[0]) < 0.08:
			knots[2] = level + 0.2 * (1.0 if level < 0.5 else -1.0)
		for k in 3:
			knots[k] = clampf(knots[k], 0.1, 0.9)
		var d := clampf(s.d, 0.3, 0.9)
		p.add(rng.randf_range(0.14, 0.3), d, BrainPhrase.curve(knots, d))
		level = clampf(knots[2] + rng.randf_range(-0.3, 0.3), 0.2, 0.8)
	return p


# --- turning your gesture into its own ----------------------------------------

## The more it has heard you the better its ear.
func _as_it_hears(ph: BrainPhrase) -> BrainPhrase:
	var ear := clampf(float(exchanges) * 0.22 + trust, 0.25, 1.0)
	return _sung(ph.blurred((1.0 - ear) * 0.35))


## It sings a touch slower than you, and leans into the shape.
func _sung(ph: BrainPhrase) -> BrainPhrase:
	return ph.stretched(rng.randf_range(1.04, 1.16)).shifted(rng.randf_range(-0.04, 0.04))


func _twist(ph: BrainPhrase) -> BrainPhrase:
	var out: BrainPhrase
	var r := rng.randf()
	if r < 0.4:
		out = ph.with_echoed_end(rng.randf_range(0.1, 0.18) * (1.0 if rng.randf() < 0.5 else -1.0))
	elif r < 0.7 and ph.last_syllable().span() > 0.08:
		out = ph.with_inverted_end()
	elif r < 0.85 and ph.count() < 5:
		out = ph.with_echoed_end(0.12).with_echoed_end(0.12)
	elif memory.size() > 2 and ph.count() > 1:
		out = ph.crossed(memory[rng.randi() % memory.size()].ph)
	else:
		out = ph.scaled(1.4)
	return _sung(out)


func _remember(ph: BrainPhrase) -> int:
	if tonight.size() < 40 and ph.voiced() > 0.25:
		tonight.append(ph)
	var idx: int = _sims.mem
	if idx >= 0 and idx < memory.size() and _sims.mem_s > 0.6:
		memory[idx].n += 1
		memory[idx].at = clock
		if memory[idx].n >= 3 and (your_name == null or not _flags.has("named")):
			your_name = memory[idx].ph
			_flags.named = true
			event.emit("named_you")
		return idx
	if ph.voiced() > 0.3 and _sims.word_s < WORD_SURE:
		memory.append({"ph": ph, "n": 1, "at": clock})
		if your_name == null and memory.size() == 3:
			# whichever of your first few gestures had the most shape to it
			var best := 0.0
			for m in memory:
				var s: float = m.ph.span() + 0.12 * float(m.ph.count())
				if s > best:
					best = s
					your_name = m.ph
		if memory.size() > 14:
			var worst := 0
			for i in memory.size():
				if memory[i].ph != your_name and (memory[worst].ph == your_name or memory[i].n * 100.0 + memory[i].at < memory[worst].n * 100.0 + memory[worst].at):
					worst = i
			memory.remove_at(worst)
	return memory.size() - 1


# =============================================================================
#  doing
# =============================================================================

func _beat() -> float:
	# it settles into your tempo; sound also has to cross the water twice
	var own := rng.randf_range(0.25, 0.6)
	return lerpf(own, clampf(_your_gap, 0.15, 0.7), 0.4) + 2.0 * distance / 1500.0


func _wait(t: float) -> void:
	_plan.append({"do": "wait", "t": t})


func _say(k: String, ph: BrainPhrase, how: Dictionary) -> void:
	var s := {"do": "say", "kind": k, "ph": ph}
	s.merge(how)
	_plan.append(s)


func _knock(strength: float) -> void:
	_plan.append({"do": "knock", "s": strength, "solid": true})


## Your rhythm, on your wall.
func _knock_rhythm(ph: BrainPhrase) -> void:
	var last := 0.0
	for i in ph.count():
		if i > 0:
			_wait(clampf((ph.syl[i].t - last) * 1.05, 0.22, 1.4))
		last = ph.syl[i].t
		_knock(0.4 + 0.1 * rng.randf())
	event.emit("counted")


func _go(d: float) -> void:
	_plan.append({"do": "go", "d": d})


func _begin(what: String) -> void:
	_last_kinds.append(what)
	if _last_kinds.size() > 3:
		_last_kinds.pop_front()
	counts[what] = int(counts.get(what, 0)) + 1
	mode = Mode.PERFORM
	_overlap = 0.0
	_step = {}
	if _insist:
		_insist = false
		for s in _plan:
			s.solid = true


func _drop_plan() -> void:
	# finish moving even if it never got to speak
	for s in _plan:
		if s.do == "go":
			_dist_target = clampf(s.d, _floor(), maxf(FAR, _floor()))
	_plan.clear()
	_step = {}
	voice_on = false


func _next_solid() -> bool:
	return _step.is_empty() and not _plan.is_empty() and bool(_plan[0].get("solid", false))


## You talked over it.
func _hush() -> void:
	_drop_plan()
	mode = Mode.LISTEN
	kind = ""
	counts.hushed = int(counts.get("hushed", 0)) + 1
	event.emit("hushed")


func _perform(dt: float) -> void:
	if _step.is_empty():
		if _plan.is_empty():
			voice_on = false
			kind = ""
			mode = Mode.IDLE
			_next_idle = clock + rng.randf_range(7.0, 13.0)
			return
		_step = _plan.pop_front()
		_step_t = 0.0
		match _step.do:
			"say":
				kind = _step.kind
				said.emit(kind, _step.ph)
				if _step.has("ask"):
					_asked = _step.get("want", _step.ph)
			"knock":
				knocked.emit(_step.s, bearing)
			"tell":
				if _step.what == "spent":
					_charging = false
					offence = 0.2
				else:
					event.emit(_step.what)
				_step = {}
				return
			"go":
				_dist_target = clampf(_step.d, _floor(), maxf(FAR, _floor()))
				_step = {}
				return
	_step_t += dt
	quiet = 0.0
	match _step.do:
		"arrive":
			voice_on = false
			if distance < 5.0 or _step_t > 25.0:
				_step = {}
		"wait":
			voice_on = false
			if _step_t >= _step.t:
				_step = {}
		"knock":
			if _step_t > 0.05:
				_step = {}
		"say":
			var ph: BrainPhrase = _step.ph
			var s := ph.sample(_step_t)
			var fresh := not voice_on
			voice_on = s.y > 0.5
			# it slides into notes; a throat, not a switch
			voice_p = s.x - 0.03 if fresh else voice_p + (s.x - voice_p) * minf(1.0, dt * 24.0)
			if _step_t > ph.length() + 0.02:
				voice_on = false
				if _step.has("ask"):
					_asked_at = clock
				_step = {}


## Real-time: you hold a note, it comes and finds it.
func _follow(dt: float, heard: bool, p: float) -> void:
	if _duet:
		_duet_t += dt
		if heard:
			_duet_tail = rng.randf_range(0.5, 1.0)
			# hunts for your pitch, then sits on it
			var hunt := 0.13 * exp(-_duet_t * 1.5) * sin(_duet_t * 9.0)
			_duet_p += (p - _duet_p) * minf(1.0, dt * (2.0 + 4.0 * clampf(_duet_t, 0.0, 1.0)))
			voice_p = clampf(_duet_p + hunt, 0.02, 0.98)
			voice_on = true
		else:
			# and it doesn't stop when you do
			_duet_tail -= dt
			voice_p = clampf(voice_p - dt * 0.05, 0.02, 0.98)
			if _duet_tail <= 0.0:
				_end_duet()
		quiet = 0.0
		return
	if not heard or not aware or exchanges < 2 or _duet_cool > 0.0 or offence > 0.6:
		return
	if _held > 1.3 and (mode == Mode.LISTEN):
		# first chance it gets, then when it feels like it
		var keen := 6.0 if not _flags.has("dueted") else 0.7
		if rng.randf() < keen * dt:
			_duet = true
			_flags.dueted = true
			_duet_t = 0.0
			_duet_p = clampf(p + rng.randf_range(0.1, 0.18) * (1.0 if p < 0.5 else -1.0), 0.05, 0.95)
			kind = "duet"
			counts.duet = int(counts.get("duet", 0)) + 1
			mode = Mode.PERFORM
			event.emit("duet")
			said.emit("duet", null)


func _end_duet() -> void:
	_duet = false
	_duet_cool = rng.randf_range(8.0, 18.0)
	voice_on = false
	kind = ""
	_nudge_trust(0.05)
	exchanges += 1
	theft = minf(1.0, theft + 0.03)
	_cap = null
	_go(distance * 0.7)
	mode = Mode.PERFORM
	_next_idle = clock + rng.randf_range(6.0, 10.0)


# --- when nobody is talking ---------------------------------------------------

func _idle() -> void:
	voice_on = false
	if clock < _next_idle or pinned_away or _hiding > 0.0:
		return
	_next_idle = clock + rng.randf_range(11.0, 20.0)
	_plan.clear()
	if offence > 0.65 and clock > _charge_at:
		_charge()
		return
	if not aware:
		_say("song", lexicon.song(rng), {"loud": 0.75, "breath": 0.3})
		_begin("song")
		return
	# you've gone quiet. It hasn't.
	if silence > 75.0 and distance < 60.0:
		_go(distance * 2.0)
		_say("song", lexicon.song(rng), {"loud": 0.6})
		_begin("wander")
		_bearing_goal = _new_bearing()
	elif silence > 18.0 and your_name != null and rng.randf() < 0.55:
		_say("name", _sung(your_name), {"loud": 0.9})
		_begin("name")
		event.emit("called_you")
	elif silence > 12.0 and distance < 45.0 and rng.randf() < 0.5:
		_knock(0.35)
		_wait(0.45)
		_knock(0.35)
		_begin("knock")
	elif rng.randf() < 0.5:
		_say(BrainLexicon.HERE, lexicon.word(BrainLexicon.HERE), {})
		_begin("here")
	else:
		_ask_new()
		_begin("question")


## Pushed too far. It says nothing at all; you only see the needle fall.
func _charge() -> void:
	_charge_at = clock + 120.0
	_charging = true
	event.emit("charging")
	_plan.append({"do": "arrive", "solid": true})
	_knock(1.0)
	_plan.append({"do": "tell", "what": "struck", "solid": true})
	_wait(0.7)
	_knock(0.8)
	_wait(1.2)
	_say(BrainLexicon.NO, lexicon.word(BrainLexicon.NO), {"growl": 1.0, "loud": 1.0})
	_plan.append({"do": "tell", "what": "spent", "solid": true})
	_go(260.0)
	_begin("charge")
	for s in _plan:
		s.solid = true


## Nobody has said a word, but there's a light on in there.
func break_the_ice() -> void:
	if aware or mode == Mode.LISTEN or mode == Mode.THINK:
		return
	aware = true
	_drop_plan()
	_knock(0.5)
	_wait(0.5)
	_knock(0.5)
	_wait(2.5)
	_say(BrainLexicon.HERE, lexicon.word(BrainLexicon.HERE), {"loud": 1.0})
	_begin("ice")


# =============================================================================
#  body
# =============================================================================

func _floor() -> float:
	return maxf(TOUCH, min_distance)


func _new_bearing() -> float:
	return wrapf(bearing + rng.randf_range(1.0, 2.4) * (1.0 if rng.randf() < 0.5 else -1.0), -PI, PI)


func _move(dt: float) -> void:
	var goal := TOUCH if _charging else maxf(_dist_target, _floor())
	if pinned_away:
		goal = maxf(goal, 160.0)
	var far := distance - goal
	var top := clampf(distance * 0.09, 0.5, 14.0) if not _charging else 24.0
	var v := clampf(far * 0.5, -top * 2.0, top)
	speed += (v - speed) * minf(1.0, dt * (0.8 if not _charging else 1.6))
	distance = maxf(TOUCH, distance - speed * dt)
	# Holds still while you're talking. Between times it circles.
	var talking := mode != Mode.IDLE or silence < 14.0
	if not talking and rng.randf() < dt * 0.03:
		_bearing_goal = _new_bearing()
	var turn := angle_difference(bearing, _bearing_goal)
	var rate := clampf(9.0 / maxf(distance, 6.0), 0.03, 0.5)
	if talking:
		rate *= 0.15
	_bearing_v += (clampf(turn, -1.0, 1.0) * rate - _bearing_v) * minf(1.0, dt * 0.7)
	bearing = wrapf(bearing + _bearing_v * dt, -PI, PI)


func _shape_voice(dt: float) -> void:
	_wob += dt
	var want := 0.0
	var g := offence * 0.5
	var b := 0.22 + 0.08 * sin(_wob * 0.7)
	if voice_on:
		want = float(_step.get("loud", 0.85))
		g = maxf(g, float(_step.get("growl", 0.0)))
		b = float(_step.get("breath", b))
		if _duet:
			want = 0.4 + 0.45 * clampf(_duet_t * 0.5, 0.0, 1.0)
	_loud_v += (want - _loud_v) * minf(1.0, dt * (14.0 if want > _loud_v else 9.0))
	loud = _loud_v
	growl += (g - growl) * minf(1.0, dt * 5.0)
	breath += (b - breath) * minf(1.0, dt * 4.0)
	tone = 0.35 + 0.15 * sin(_wob * 0.31) + 0.2 * growl
	borrow += (clampf(theft * 0.9, 0.0, 0.85) - borrow) * minf(1.0, dt * 0.3)


func _nudge_trust(by: float) -> void:
	trust = clampf(trust + by, 0.0, 1.0)


# =============================================================================
#  things the night asks of it
# =============================================================================

## A surge is coming. Returns true if it cares enough to tell you.
func warn() -> bool:
	if trust < 0.12 or offence > 0.6 or _hiding > 0.0:
		return false
	_drop_plan()
	_duet = false
	_cap = null
	_asked = null
	_say(BrainLexicon.WARN, lexicon.word(BrainLexicon.WARN), {"loud": 1.0, "breath": 0.5})
	_wait(0.8)
	_say(BrainLexicon.WARN, lexicon.word(BrainLexicon.WARN), {"loud": 1.0, "breath": 0.5})
	_begin("warn")
	_warned_at = clock
	for s in _plan:
		s.solid = true
	return true


## You're drowning. Does it come?
func rescue() -> bool:
	if trust < 0.3 or offence > 0.5:
		return false
	_drop_plan()
	_duet = false
	_cap = null
	min_distance = TOUCH
	distance = minf(distance, 14.0)
	_dist_target = TOUCH
	_wait(2.5)
	_knock(1.0)
	_wait(1.6)
	_say("name", _sung(your_name if your_name != null else lexicon.word(BrainLexicon.HERE)), {"loud": 1.0, "breath": 0.4})
	_begin("rescue")
	for s in _plan:
		s.solid = true
	return true


## The last thing you hear: everything you taught it tonight, going away.
func farewell() -> float:
	_drop_plan()
	_charging = false
	_duet = false
	_cap = null
	if trust < 0.15:
		# you gave it nothing it wants to keep
		_go(FAR)
		_wait(3.0)
		var away := lexicon.song(rng)
		_say("song", away, {"loud": 0.5, "breath": 0.4})
		_begin("leave")
		return 3.0 + away.length()
	var total := 0.0
	var picks: Array[BrainPhrase] = []
	var stride := maxi(1, int(ceil(float(tonight.size()) / 6.0)))
	for i in range(0, tonight.size(), stride):
		if tonight[i].length() < 5.0:
			picks.append(tonight[i])
	if picks.is_empty():
		picks.append(lexicon.word(BrainLexicon.HERE))
	min_distance = TOUCH
	for i in picks.size():
		_go(8.0 + 45.0 * float(i))
		_say("farewell", _sung(picks[i]), {"loud": 1.0, "breath": 0.35})
		_wait(0.9)
		total += picks[i].length() * 1.16 + 0.95
	if your_name != null:
		_wait(1.5)
		_say("name", _sung(your_name), {"loud": 0.9, "breath": 0.5})
		total += 1.5 + your_name.length() * 1.16
	_begin("farewell")
	for s in _plan:
		s.solid = true
	return total


func is_solid() -> bool:
	return mode == Mode.PERFORM and bool(_step.get("solid", false))


## It remembers you from before, even from a night you walked out on.
func knows_you() -> bool:
	return not memory.is_empty() and your_name != null and (night > 1 or trust > 0.15)


func new_night() -> void:
	aware = knows_you()
	exchanges = 0
	tonight.clear()
	counts.clear()
	_last_kinds.clear()
	_charging = false
	_charge_at = 0.0
	_flags.erase("counted")
	_flags.erase("dueted")
	_asked = null
	_misses = 0
	_rough_run = 0
	_plan.clear()
	_step = {}
	mode = Mode.IDLE
	clock = 0.0
	_warned_at = -99.0
	_bang_at = -60.0
	_asked_at = -99.0
	silence = 0.0
	offence *= 0.3
	distance = 320.0
	_dist_target = 320.0
	_hiding = 0.0
	_next_idle = 7.0
	voice_on = false


## Later nights open with it calling you, in the thing you taught it.
func greet() -> void:
	if your_name == null:
		return
	_plan.clear()
	_say("name", _sung(your_name), {"loud": 1.0, "breath": 0.35})
	_begin("greet")


func to_data() -> Dictionary:
	var m := []
	for e in memory:
		m.append({"ph": e.ph.to_data(), "n": e.n})
	return {"v": 1, "night": night, "trust": trust, "theft": theft, "words": lexicon.to_data(),
		"memory": m, "name": your_name.to_data() if your_name != null else []}


func load_data(d: Dictionary) -> bool:
	var lx := BrainLexicon.from_data(d.get("words"))
	if lx == null:
		return false
	lexicon = lx
	night = maxi(1, int(d.get("night", 1)))
	trust = clampf(float(d.get("trust", 0.0)), 0.0, 1.0)
	theft = clampf(float(d.get("theft", 0.0)), 0.0, 1.0)
	memory.clear()
	var mem: Variant = d.get("memory", [])
	if mem is Array:
		for e in mem:
			if e is Dictionary:
				var p := BrainPhrase.from_data(e.get("ph"))
				if not p.syl.is_empty():
					memory.append({"ph": p, "n": int(e.get("n", 1)), "at": 0.0})
	var nm := BrainPhrase.from_data(d.get("name"))
	your_name = nm if not nm.syl.is_empty() else null
	return true
