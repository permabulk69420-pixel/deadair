class_name Sound
extends Node
## Keeps the sound engine fed. Every call is safe when the engine or a feature is missing.

var fx: Object = null
var ok := false
var _player: AudioStreamPlayer
var _k := {}
var _has := {}


func _ready() -> void:
	if not ClassDB.class_exists(&"AbyssStream"):
		push_error("sound engine missing")
		return
	fx = ClassDB.instantiate(&"AbyssStream")
	for c in ClassDB.class_get_integer_constant_list(&"AbyssStream"):
		_k[c] = ClassDB.class_get_integer_constant(&"AbyssStream", c)
	_player = AudioStreamPlayer.new()
	_player.stream = fx as AudioStream
	add_child(_player)
	_player.play()
	ok = true


func put(method: StringName, args: Array) -> void:
	if not ok:
		return
	if not _has.has(method):
		_has[method] = fx.has_method(method)
		if not _has[method]:
			push_warning("sound engine has no " + method)
	if _has[method]:
		fx.callv(method, args)


## The engine wants cabin sounds in the sub's own space and everything else in the world's.
## Callers always speak in world positions.
const INSIDE := ["HULL_GROAN", "GLASS_TICK", "LIGHT_SWITCH", "POWER_DOWN", "POWER_UP", "CHIME", "RADIO_CLICK", "KNOB", "GRAB", "CLOTH",
	"THRUSTER", "CABIN_HUM", "ARM_SERVO", "RADIO_LINE", "WATER_RUSH", "AIR", "SONAR_IDLE", "KELP"]
var cabin := Transform3D.IDENTITY


func _where(n: String, p: Vector3) -> Vector3:
	return cabin.affine_inverse() * p if n in INSIDE else p


func event(n: String, pos: Vector3, strength := 1.0, param := 0.0) -> void:
	if _k.has("EVENT_" + n):
		put(&"event", [_k["EVENT_" + n], _where(n, pos), clampf(strength, 0.0, 1.0), param])


func loop(n: String, pos: Vector3, level: float, param := 0.0, param2 := 0.0) -> void:
	if _k.has("LOOP_" + n):
		put(&"set_loop", [_k["LOOP_" + n], clampf(level, 0.0, 2.0), param, param2, _where(n, pos)])


func load_clip(id: String, pcm: PackedByteArray, rate: int) -> void:
	put(&"load_clip", [id, pcm, rate])


func play_clip(id: String, route := "RADIO", pos := Vector3.ZERO, gain := 1.0, speed := 1.0) -> void:
	put(&"play_clip", [id, _k.get("ROUTE_" + route, 0), pos, gain, speed])


func stop_clip(fade: float) -> void:
	put(&"stop_clip", [fade])


func paused(on: bool) -> void:
	if _player:
		_player.stream_paused = on
