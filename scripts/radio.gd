class_name Radio
extends Node
## The voice on the line. Says one thing at a time, in order, and knows when it's done.

signal said(id: String)

var lines := {}
var queue: Array[String] = []
var now := ""
var left := 0.0
var gap := 0.0
var pace := 1.0                 ## tests talk faster
var spoken: Array[String] = []
var sound: Sound
var _ids := {}


func open(s: Sound) -> void:
	sound = s
	var d: Variant = JSON.parse_string(FileAccess.get_file_as_string("res://voice/lines.json")) if FileAccess.file_exists("res://voice/lines.json") else null
	if d is Dictionary:
		lines = d
	var i := 0
	for id: String in lines:
		var pcm := pcm_of("res://voice/%s.wav" % id)
		if not pcm.is_empty():
			_ids[id] = i
			sound.load_clip(i, pcm.data, pcm.rate)
			i += 1


static func pcm_of(path: String) -> Dictionary:
	if not FileAccess.file_exists(path):
		return {}
	var b := FileAccess.get_file_as_bytes(path)
	var p := 12
	var rate := 24000
	while p + 8 <= b.size():
		var id := b.slice(p, p + 4).get_string_from_ascii()
		var n := b.decode_u32(p + 4)
		if id == "fmt ":
			rate = b.decode_u32(p + 12)
		elif id == "data":
			return {"data": b.slice(p + 8, mini(p + 8 + n, b.size())), "rate": rate}
		p += 8 + n + (n & 1)
	return {}


func seconds(id: String) -> float:
	var l: Variant = lines.get(id)
	return float(l.get("seconds", 2.5)) if l is Dictionary else 2.5


func say(id: String) -> void:
	queue.append(id)


## Drop what's waiting and say this next.
func cut_in(id: String) -> void:
	queue.clear()
	queue.append(id)


func hush() -> void:
	queue.clear()
	now = ""
	left = 0.0
	sound.stop_clip(0.08)


func busy() -> bool:
	return now != "" or not queue.is_empty()


func tick(dt: float) -> void:
	if now != "":
		left -= dt * pace
		if left <= 0.0:
			var was := now
			now = ""
			gap = 0.35
			said.emit(was)
		return
	gap -= dt * pace
	if gap > 0.0 or queue.is_empty():
		return
	now = queue.pop_front()
	spoken.append(now)
	left = seconds(now) + 0.1
	if _ids.has(now):
		sound.play_clip(_ids[now])
