class_name Director
extends Node3D
## The night. Decides how close it may come, when the sea leans on the hull, and when
## you're allowed to go.

enum { ARRIVING, SHIFT, ENDING, DROWNING, DARK }

const SAVE := "user://deadair.json"
const SHIFT_LEN := 14.0 * 60.0

var rig: XRRig
var station: Station
var sound: Sound
var brain: CreatureBrain

var phase := ARRIVING
var t := 0.0                ## since the shift began
var met := -1.0             ## when it first noticed you
var surge_at := 1e9
var surge_n := 0
var warned := false
var warn_done := false
var touched := false
var rescued := false
var blackouts := 0
var paused := false
var started := false
var speed := 1.0            ## tests run the night faster

var _end_t := 0.0
var _hour := 0
var _drip := 4.0
var _groan := 25.0
var _brush := -1.0
var _brush_dir := 1.0
var _dark_t := 0.0
var _rng := RandomNumberGenerator.new()
var _no_save := false


func _ready() -> void:
	_rng.randomize()
	_no_save = "--no-save" in OS.get_cmdline_user_args()
	sound = Sound.new()
	sound.name = "Sound"
	add_child(sound)
	rig = XRRig.new()
	rig.name = "Rig"
	add_child(rig)
	rig.fade_to(1.0)
	station = Station.new()
	station.name = "Station"
	add_child(station)
	station.setup(rig, sound)
	brain = CreatureBrain.new()
	_load()
	brain.knocked.connect(_on_knock)
	brain.event.connect(_on_event)
	rig.ready_to_play.connect(begin, CONNECT_ONE_SHOT)
	rig.focus_lost.connect(func() -> void: _pause(true))
	rig.focus_gained.connect(func() -> void: _pause(false))


func _pause(on: bool) -> void:
	paused = on
	sound.paused(on)
	if on and phase == SHIFT:
		_store()


func begin() -> void:
	started = true
	phase = ARRIVING
	t = 0.0
	met = -1.0
	surge_at = 1e9
	surge_n = 0
	touched = false
	rescued = false
	_hour = 0
	_brush = -1.0
	_end_t = 0.0
	station.reset()
	brain.new_night()
	brain.min_distance = 300.0
	# the dish was left pointing somewhere else
	var off := _rng.randf_range(0.9, 1.5) * (1.0 if _rng.randf() < 0.5 else -1.0)
	station.dish_offset = wrapf(brain.bearing + off + station.dish.angle / 3.0, -PI, PI)
	rig.fade_to(1.0)


func _process(delta: float) -> void:
	if paused or not started:
		return
	step(minf(delta, 0.05) * speed)


func step(dt: float) -> void:
	t += dt
	match phase:
		ARRIVING:
			# you hear the place before you see it
			if t > 2.5:
				phase = SHIFT
				t = 0.0
				rig.fade_to(0.0, 3.5)
				sound.event("BELL", Station.at(42, 1.05, 1.75), 0.5)
		SHIFT:
			_shift(dt)
		ENDING:
			_ending(dt)
		DROWNING:
			_drowning(dt)
		DARK:
			_dark_t -= dt
			if _dark_t <= 0.0:
				begin()
	var ear := station.ear(brain) if phase == SHIFT else 0.0
	brain.tick(dt, station.voice_on, station.voice_p, station.tone.value, ear)
	station.clock_frac = clampf(t / SHIFT_LEN, 0.0, 1.0) if phase == SHIFT else (1.0 if phase == ENDING else 0.0)
	station.tick(dt, brain)
	_ambience(dt)


# --- the shift -------------------------------------------------------------------

func _shift(dt: float) -> void:
	if brain.knows_you() and t >= 6.0 and t - dt < 6.0 and brain.mode == CreatureBrain.Mode.IDLE:
		brain.greet()
	if met < 0.0 and brain.aware and brain.exchanges > 0:
		met = t
	if met < 0.0 and t > 170.0 and t - dt <= 170.0:
		brain.break_the_ice()
	_approach()
	_surges(dt)
	_touch(dt)
	if station.water > 0.95:
		_go_under()
		return
	var h := int(t / SHIFT_LEN * 6.0)
	if h > _hour and h < 6:
		_hour = h
		sound.event("BELL", Station.at(42, 1.05, 1.75), 0.18)
	if t >= SHIFT_LEN:
		phase = ENDING
		_end_t = 0.0
		surge_at = 1e9
		station.scrape(0.0)
		sound.event("BELL", Station.at(42, 1.05, 1.75), 0.7)


## It can't simply arrive. The first minutes are a voice a long way off.
func _approach() -> void:
	if met < 0.0:
		# never found it? It gets curious about the light.
		var lonely := clampf((t - 80.0) / 160.0, 0.0, 1.0)
		brain.min_distance = lerpf(300.0, 60.0, lonely)
		if lonely > 0.0:
			brain._dist_target = maxf(brain.min_distance, 60.0)
		return
	var u := t - met
	var hurry := 1.0 + 0.35 * float(mini(brain.night - 1, 3))
	u *= hurry
	if u < 25.0:
		brain.min_distance = 300.0
	else:
		brain.min_distance = lerpf(110.0, CreatureBrain.TOUCH, clampf((u - 25.0) / 190.0, 0.0, 1.0))


func _surges(dt: float) -> void:
	if surge_at > 1e8:
		var first := 235.0 if brain.night == 1 else 120.0
		if (met >= 0.0 and t - met > first) or t > 420.0:
			surge_at = t + 12.0
			warn_done = false
		return
	var left := surge_at - t
	if left < 10.0 and not warn_done:
		warn_done = true
		warned = brain.warn()
		# the sea gives its own notice, but only just
	if left < 3.0 and left + dt >= 3.0:
		sound.event("GROAN", Station.at(_rng.randf_range(0, 360), 1.35, 1.6), 0.7)
	if left > 0.0:
		return
	_surge()
	surge_n += 1
	surge_at = t + _rng.randf_range(105.0, 150.0) / (1.0 + 0.15 * float(brain.night - 1))
	warn_done = false
	if surge_at > SHIFT_LEN - 25.0:
		surge_at = 9e7


func _surge() -> void:
	station.jolt(0.9)
	sound.event("GROAN", Station.at(_rng.randf_range(0, 360), 1.35, 1.2), 1.0)
	sound.event("KNOCK", Station.at(_rng.randf_range(0, 360), 1.35, 0.6), 0.45)
	var open: Array[int] = []
	for i in 2:
		if station.valves[i].value > 0.15:
			open.append(i)
	if open.is_empty():
		sound.event("CREAK", Station.at(135, 0.8, 1.3), 0.8)
		return
	var i: int = open[_rng.randi() % open.size()]
	station.start_leak(i, 1.0)
	if open.size() == 2 and surge_n >= 2 and _rng.randf() < 0.45:
		station.start_leak(1 - i, 0.7)


## The first time it's against the hull.
func _touch(dt: float) -> void:
	if _brush >= 0.0:
		_brush -= dt
		var u := 1.0 - _brush / 7.0
		station.scrape(sin(clampf(u, 0.0, 1.0) * PI) * 0.9)
		brain.bearing = wrapf(brain.bearing + _brush_dir * dt * 0.42, -PI, PI)
		if _rng.randf() < dt * 1.5:
			station.push_lamp(Vector2.from_angle(_rng.randf() * TAU) * 0.35)
		if _brush < 0.0:
			station.scrape(0.0)
		return
	if brain.distance > 3.6 or not brain.aware:
		return
	if not touched and not brain.voice_on:
		touched = true
		_brush = 7.0
		_brush_dir = 1.0 if _rng.randf() < 0.5 else -1.0
		sound.event("GROAN", Station.at(rad_to_deg(brain.bearing), 1.35, 1.2), 0.5)
	elif touched and brain.mode == CreatureBrain.Mode.IDLE and _rng.randf() < dt * 0.02:
		_brush = 7.0
		_brush_dir = -_brush_dir


func _on_knock(strength: float, bearing: float) -> void:
	var near := clampf(1.4 - brain.distance / 60.0, 0.25, 1.0)
	var s := strength * near
	sound.event("KNOCK", Station.at(rad_to_deg(bearing), 1.35, _rng.randf_range(0.7, 1.7)), s)
	station.jolt(s * s * 0.9)


func _on_event(what: String) -> void:
	match what:
		"noticed":
			_store()
		"struck":
			station.jolt(1.0)
			for i in 2:
				if station.valves[i].value > 0.15 and station.line_damage[i] < 0.5:
					station.start_leak(i, 0.9)
					break


func _ambience(dt: float) -> void:
	_drip -= dt
	if _drip <= 0.0:
		_drip = _rng.randf_range(2.5, 11.0)
		sound.event("DRIP", Station.at(_rng.randf_range(0, 360), _rng.randf_range(0.4, 1.2), maxf(0.02, station.water)), _rng.randf_range(0.2, 0.6))
	_groan -= dt
	if _groan <= 0.0:
		_groan = _rng.randf_range(28.0, 75.0)
		sound.event("GROAN" if _rng.randf() < 0.4 else "CREAK", Station.at(_rng.randf_range(0, 360), 1.35, _rng.randf_range(0.5, 2.2)), _rng.randf_range(0.12, 0.35))


# --- how it ends -------------------------------------------------------------------

func _ending(dt: float) -> void:
	var was := _end_t
	_end_t += dt
	if was < 4.0 and _end_t >= 4.0:
		_dark_t = brain.farewell() + 3.0
	if _end_t > 4.0:
		station.lamp_on = lerpf(1.0, 0.25, clampf((_end_t - 4.0) / 20.0, 0.0, 1.0))
		if _end_t > 4.0 + _dark_t:
			rig.fade_to(1.0, 4.0)
			brain.night += 1
			_store()
			phase = DARK
			_dark_t = 9.0


func _go_under() -> void:
	phase = DROWNING
	_end_t = 0.0
	station.battery = 0.0
	sound.event("GROAN", Vector3(0, 1.8, 1.2), 1.0)


func _drowning(dt: float) -> void:
	var was := _end_t
	_end_t += dt
	station.battery = minf(station.battery, 3.0)
	if was < 5.0 and _end_t >= 5.0:
		if not rescued and brain.rescue():
			rescued = true
		else:
			_end_t = 100.0
	if _end_t < 100.0:
		# something heavy lies down across the leaks
		if _end_t > 7.5:
			station.rescue_seal = minf(1.0, station.rescue_seal + dt * 0.8)
			station.water = maxf(0.45, station.water - dt * 0.035)
			station.scrape(0.5 * exp(-(_end_t - 7.5) * 0.6))
		if _end_t > 22.0:
			station.line_damage = [0.0, 0.0]
			station.rescue_seal = 0.0
			station.battery = 14.0
			surge_at = t + 120.0
			phase = SHIFT
	else:
		station.water = minf(1.5, station.water + dt * 0.11)
		if was < 100.5 and _end_t >= 100.5:
			rig.fade_to(1.0, 3.5)
			sound.event("KNOCK", Vector3(0, 2.2, 0), 1.0)
		if _end_t > 105.0:
			blackouts += 1
			_store()
			phase = DARK
			_dark_t = 6.0


# --- memory --------------------------------------------------------------------------

func _load() -> void:
	if _no_save or not FileAccess.file_exists(SAVE):
		return
	var d: Variant = JSON.parse_string(FileAccess.get_file_as_string(SAVE))
	if d is Dictionary:
		brain.load_data(d)


func _store() -> void:
	if _no_save:
		return
	var f := FileAccess.open(SAVE + ".tmp", FileAccess.WRITE)
	if f == null:
		return
	f.store_string(JSON.stringify(brain.to_data()))
	f.close()
	DirAccess.rename_absolute(ProjectSettings.globalize_path(SAVE + ".tmp"), ProjectSettings.globalize_path(SAVE))
