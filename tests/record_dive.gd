extends "res://tests/test_dive.gd"
## The whole dive's sound, written to a file. -- --sim --wav=/tmp/dive.raw
var _out: FileAccess
var _acc := 0.0


func tick(secs: float) -> void:
	if _out == null:
		var p := "/tmp/dive.raw"
		for a in OS.get_cmdline_user_args():
			if a.begins_with("--wav="):
				p = a.get_slice("=", 1)
		_out = FileAccess.open(p, FileAccess.WRITE)
	var n := maxi(1, roundi(secs / DT))
	for i in n:
		super.tick(DT)
		_acc += DT
		if _acc >= 0.05:
			var pcm: PackedVector2Array = g.sound.fx.render_offline(_acc)
			_out.store_buffer(pcm.to_byte_array())
			_acc = 0.0
