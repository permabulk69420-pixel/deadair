class_name Sound
extends Node
## One stream carries the whole soundscape; this just keeps it fed.

var ok := false
var fx: Object = null
var K := {}
var _player: AudioStreamPlayer

const LOOPS := ["ROOM_TONE", "LAMP_BUZZ", "RECORDER", "DYNAMO", "LEAK_A", "LEAK_B", "WATER", "PUMP_SUCK", "DISH_MOTOR", "SCRAPE"]
const EVENTS := ["KNOCK", "GROAN", "CREAK", "BURST", "DRIP", "RATCHET", "CLUNK", "RELAY", "CLOTH", "BELL", "GRAB", "TICK"]


func _ready() -> void:
	if not ClassDB.class_exists(&"AbyssStream"):
		push_error("sound engine missing")
		return
	fx = ClassDB.instantiate(&"AbyssStream")
	for n in LOOPS:
		K[n] = ClassDB.class_get_integer_constant(&"AbyssStream", "LOOP_" + n)
	for n in EVENTS:
		K[n] = ClassDB.class_get_integer_constant(&"AbyssStream", "EVENT_" + n)
	_player = AudioStreamPlayer.new()
	_player.stream = fx as AudioStream
	add_child(_player)
	_player.play()
	ok = true


func event(n: String, pos: Vector3, strength := 1.0, param := 0.0) -> void:
	if ok:
		fx.call(&"event", K[n], pos, clampf(strength, 0.0, 1.0), param)


func loop(n: String, pos: Vector3, level: float, param := 0.0) -> void:
	if ok:
		fx.call(&"set_loop", K[n], pos, clampf(level, 0.0, 1.0), param)


func listener(x: Transform3D) -> void:
	if ok:
		fx.call(&"set_listener", x)


func headphones(a: float) -> void:
	if ok:
		fx.call(&"set_headphones", a)


func hydrophone(gain: float, noise: float) -> void:
	if ok:
		fx.call(&"set_hydrophone", gain, noise)


func you(on: bool, p: float, tone: float, power: float) -> void:
	if ok:
		fx.call(&"set_player_voice", on, p, tone, power)


func it(b: CreatureBrain) -> void:
	if ok:
		fx.call(&"set_creature", Vector3(sin(b.bearing), 0.0, -cos(b.bearing)) * b.distance + Vector3(0, 1.3, 0),
			b.voice_on, b.voice_p, b.loud, b.growl, b.breath, b.tone, b.borrow)


func room(flood: float, power: float) -> void:
	if ok:
		fx.call(&"set_flood", flood)
		fx.call(&"set_power", power)


func paused(on: bool) -> void:
	if _player:
		_player.stream_paused = on
