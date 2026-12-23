extends SceneTree
## Plays five-minute conversations with the creature as different kinds of people,
## and checks that it's plainly answering *them*.

const DT := 1.0 / 72.0
var fails := 0


func check(ok: bool, what: String) -> void:
	if not ok:
		fails += 1
	print(("  ok    " if ok else "  FAIL  ") + what)


func human_copy(ph: BrainPhrase, rng: RandomNumberGenerator, skill: float) -> BrainPhrase:
	var bad := 1.0 - skill
	var out := ph.stretched(rng.randf_range(1.0 - 0.3 * bad, 1.0 + 0.5 * bad)) \
		.shifted(rng.randfn(0.0, 0.10 * bad)).scaled(rng.randf_range(1.0 - 0.4 * bad, 1.0 + 0.4 * bad))
	var ph1 := rng.randf() * TAU
	for s in out.syl:
		s.t = maxf(0.0, s.t + rng.randfn(0.0, 0.05 * bad))
		for i in s.c.size():
			s.c[i] = clampf(s.c[i] + 0.05 * bad * sin(float(i) * 0.35 + ph1) + rng.randfn(0, 0.008), 0.0, 1.0)
	for i in range(1, out.syl.size()):
		out.syl[i].t = maxf(out.syl[i].t, out.syl[i - 1].t + out.syl[i - 1].d + 0.09)
	return out


func random_gesture(rng: RandomNumberGenerator) -> BrainPhrase:
	var p := BrainPhrase.new()
	for i in rng.randi_range(1, 4):
		var knots := []
		for k in rng.randi_range(2, 5):
			knots.append(rng.randf_range(0.08, 0.92))
		var d := rng.randf_range(0.25, 1.1)
		p.add(rng.randf_range(0.12, 0.4), d, BrainPhrase.curve(knots, d), rng.randf_range(0.0, 0.5))
	return p


func test_likeness() -> void:
	print("likeness")
	var rng := RandomNumberGenerator.new()
	rng.seed = 5
	var good := [0, 0, 0]
	var n := 300
	var falsepos := 0
	var sure := 0
	var sureok := 0
	for i in n:
		var lx := BrainLexicon.make(rng) if i % 20 == 0 else null
		var src: BrainPhrase = lx.word(BrainLexicon.ALL[i % 5]) if lx else random_gesture(rng)
		for k in 3:
			if BrainPhrase.likeness(human_copy(src, rng, [0.2, 0.5, 0.8][k]), src) >= 0.5:
				good[k] += 1
		var u := BrainPhrase.likeness(random_gesture(rng), src)
		if u >= 0.5:
			falsepos += 1
		if u >= CreatureBrain.WORD_SURE:
			sure += 1
		if BrainPhrase.likeness(human_copy(src, rng, 0.5), src) >= CreatureBrain.WORD_SURE:
			sureok += 1
	print("  copies accepted: clumsy %d%%  average %d%%  careful %d%%;  unrelated accepted %d%%" % [
		good[0] * 100 / n, good[1] * 100 / n, good[2] * 100 / n, falsepos * 100 / n])
	print("  at the bar for words: average copies %d%%, unrelated %d%%" % [sureok * 100 / n, sure * 100 / n])
	check(good[1] > n * 0.85, "an average copy is recognised")
	check(good[0] > n * 0.55, "a clumsy copy mostly is")
	check(falsepos < n * 0.06, "an unrelated gesture isn't")
	var a := random_gesture(rng)
	var b := random_gesture(rng)
	var t := Time.get_ticks_usec()
	for i in 200:
		b._shape = PackedFloat32Array()
		BrainPhrase.likeness(a, b)
	print("  one comparison: %.0f us here" % ((Time.get_ticks_usec() - t) / 200.0))


func test_words() -> void:
	print("words")
	var worst := 0.0
	var confused := 0
	var total := 0
	for s in 40:
		var rng := RandomNumberGenerator.new()
		rng.seed = 100 + s
		var lx := BrainLexicon.make(rng)
		for a in BrainLexicon.ALL:
			for b in BrainLexicon.ALL:
				if a < b:
					worst = maxf(worst, BrainPhrase.likeness(lx.word(a), lx.word(b)))
			var c := human_copy(lx.word(a), rng, 0.6)
			var best := ""
			var bs := 0.0
			for b in BrainLexicon.ALL:
				var v := BrainPhrase.likeness(c, lx.word(b))
				if v > bs:
					bs = v
					best = b
			total += 1
			if best != a:
				confused += 1
	print("  most alike pair over 40 vocabularies: %.2f;  copies taken for the wrong word: %d of %d" % [worst, confused, total])
	check(worst < 0.5, "no two words in a vocabulary sound alike")
	check(confused <= total / 25, "a copied word is taken for the right one")


## One five-minute session. Returns what an onlooker would have noticed.
func session(who: String, seed_v: int, minutes := 5.0, verbose := false) -> Dictionary:
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_v
	var b := CreatureBrain.new(seed_v + 1)
	var r := {"phrases": 0, "answered": 0, "lat": [], "rel": [], "rand_rel": [], "events": {}, "duet": 0.0,
		"talk": 0.0, "brain": b, "maxjump": 0.0}
	var play: BrainPhrase = null
	var play_t := 0.0
	var next_play := 3.0
	var heard_from := []
	var st := {"mine": null, "waiting": false}
	var my_end := -1.0
	var old := []
	b.said.connect(func(k: String, ph: BrainPhrase) -> void:
		if ph != null:
			heard_from.append([k, ph])
		if verbose:
			print("    %6.1fs  creature: %-9s %s at %.0f m" % [b.clock, k, "" if ph == null else "(%d syl)" % ph.count(), b.distance])
		if k in ["echo", "vary", "teach", "finish"] and st.mine != null and ph != null and st.waiting:
			r.rel.append(BrainPhrase.likeness(ph, st.mine))
			if old.size() > 3:
				r.rand_rel.append(BrainPhrase.likeness(ph, old[rng.randi() % (old.size() - 1)])))
	b.event.connect(func(e: String) -> void:
		r.events[e] = int(r.events.get(e, 0)) + 1
		if verbose:
			print("    %6.1fs  * %s" % [b.clock, e]))
	b.knocked.connect(func(_s: float, _br: float) -> void: r.events.knock = int(r.events.get("knock", 0)) + 1)
	var t := 0.0
	var last_p := 0.5
	var was_voice := false
	while t < minutes * 60.0:
		t += DT
		b.min_distance = 300.0 if t < 25 else lerpf(110.0, 2.4, clampf((t - 25) / 200.0, 0, 1))
		var on := false
		var p := 0.5
		var tn := 0.1
		if play != null:
			play_t += DT
			var s := play.sample(play_t)
			on = s.y > 0.5
			p = s.x
			if play_t > play.length():
				st.mine = play
				old.append(play)
				play = null
				my_end = t
				st.waiting = true
				r.phrases += 1
				next_play = t + rng.randf_range(3.0, 7.0)
		elif t > next_play and who != "silent" and not b.voice_on:
			match who:
				"fiddler":
					play = random_gesture(rng)
				"copier":
					if heard_from.is_empty():
						play = random_gesture(rng)
					else:
						play = human_copy(heard_from[-1][1], rng, 0.5)
				"holder":
					var k := []
					for q in 4:
						k.append(rng.randf_range(0.2, 0.8))
					var d := rng.randf_range(2.0, 6.0)
					play = BrainPhrase.new().add(0, d, BrainPhrase.curve(k, d))
				"growler":
					play = random_gesture(rng)
					for s in play.syl:
						s.tone = 1.0
			play_t = 0.0
		elif who == "chatterbox" and play == null:
			play = random_gesture(rng)
			play_t = 0.0
		if who == "growler":
			tn = 1.0
		b.tick(DT, on, p, tn, 0.8)
		if b.voice_on and was_voice:
			r.maxjump = maxf(r.maxjump, absf(b.voice_p - last_p))
		last_p = b.voice_p
		was_voice = b.voice_on
		if b.voice_on:
			r.talk += DT
			if b._duet:
				r.duet += DT
		if st.waiting and (b.voice_on or int(r.events.get("knock", 0)) > int(r.get("kn", 0))):
			st.waiting = false
			r.answered += 1
			r.lat.append(t - my_end)
		r.kn = int(r.events.get("knock", 0))
		if st.waiting and t - my_end > 8.0:
			st.waiting = false
	return r


func avg(a: Array) -> float:
	if a.is_empty():
		return 0.0
	var s := 0.0
	for x in a:
		s += x
	return s / a.size()


func test_sessions() -> void:
	for who in ["fiddler", "copier", "holder", "chatterbox", "growler", "silent"]:
		var ph := 0
		var an := 0
		var lat := []
		var rel := []
		var rr := []
		var ev := {}
		var duet := 0.0
		var talk := 0.0
		var trust := 0.0
		var dist := 0.0
		var jump := 0.0
		var cts := {}
		var n := 24
		for s in n:
			var r := session(who, 1000 + s * 7)
			ph += r.phrases
			an += r.answered
			lat += r.lat
			rel += r.rel
			rr += r.rand_rel
			duet += r.duet
			talk += r.talk
			trust += r.brain.trust
			dist += r.brain.distance
			jump = maxf(jump, r.maxjump)
			for e in r.events:
				ev[e] = int(ev.get(e, 0)) + r.events[e]
			for e in r.brain.counts:
				cts[e] = int(cts.get(e, 0)) + r.brain.counts[e]
		for e in ev:
			ev[e] = snappedf(float(ev[e]) / n, 0.1)
		for e in cts:
			cts[e] = snappedf(float(cts[e]) / n, 0.1)
		lat.sort()
		print("%s: %.0f phrases, %d%% answered, reply after %.1f s (slowest 5%% %.1f s), reply likeness to yours %.2f vs %.2f to an older one" % [
			who, float(ph) / n, 0 if ph == 0 else an * 100 / ph, avg(lat), 0.0 if lat.is_empty() else lat[int(lat.size() * 0.95)], avg(rel), avg(rr)])
		print("   duet %.0f s, sings %.0f s, trust %.2f, ends at %.0f m, biggest pitch step %.3f\n   replies %s\n   events %s" % [duet / n, talk / n, trust / n, dist / n, jump, cts, ev])
		match who:
			"fiddler":
				check(an > ph * 0.88, "answers nearly every time")
				check(avg(lat) < 2.2, "answers promptly")
				check(avg(rel) > avg(rr) + 0.3, "the answer is plainly made from what you just did")
			"copier":
				check(trust / n > 0.4, "copying it wins trust")
			"holder":
				check(duet / n > 12.0, "holding a note gets it to join in")
			"chatterbox":
				check(talk / n > 20.0, "gets a word in even if you never shut up")
			"growler":
				check(trust / n < 0.1, "growling at it doesn't")
			"silent":
				check(talk / n > 10.0, "sings to itself when ignored")


func test_memory() -> void:
	print("memory")
	var r := session("copier", 77, 6.0)
	var b: CreatureBrain = r.brain
	var text := JSON.stringify(b.to_data())
	var c := CreatureBrain.new(9)
	check(c.load_data(JSON.parse_string(text)), "loads a saved night (%d bytes)" % text.length())
	check(b.your_name != null and BrainPhrase.likeness(c.your_name, b.your_name) > 0.9, "still has its name for you")
	check(BrainPhrase.likeness(c.lexicon.word("warn"), b.lexicon.word("warn")) > 0.9, "still speaks the same words")
	check(not c.load_data({"words": 3}), "refuses a broken save")
	c.new_night()
	check(c.aware, "knows you already on night two" if c.night > 1 else "night one") if c.night > 1 else null
	b.trust = 0.8
	b.offence = 0.0
	check(b.warn(), "warns you if it likes you")
	b.trust = 0.0
	check(not b.warn(), "doesn't if it doesn't")
	b.trust = 0.8
	b.offence = 0.0
	check(b.rescue(), "comes for you when you're drowning")
	var secs := b.farewell()
	check(secs > 3.0 and secs < 60.0, "farewell lasts %.0f s" % secs)


func _init() -> void:
	test_likeness()
	test_words()
	if OS.get_cmdline_user_args().has("--log"):
		print("one fiddler session")
		session("fiddler", 42, 5.0, true)
		print("one copier session")
		session("copier", 42, 5.0, true)
	test_sessions()
	test_memory()
	print("\n%s" % ("ALL GOOD" if fails == 0 else "%d FAILED" % fails))
	quit(1 if fails > 0 else 0)
