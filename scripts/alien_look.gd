class_name AlienLook
extends RefCounted
## Things that come out of items.glb and machine.glb.
static var seam := Vector3(0.35, 1.5, 1.9)


static func dress(mi: MeshInstance3D, what: String) -> void:
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	for i in mi.mesh.get_surface_count():
		var src := mi.mesh.surface_get_material(i)
		var label := (src.resource_name if src else what).to_lower()
		var set_ := "alien"
		for s in ["antifoul", "alien", "orange", "white", "steel", "rubber", "dark", "decal", "paint", "brass"]:
			if label.contains(s):
				set_ = s
				break
		var m := ShaderMaterial.new()
		m.shader = load("res://shaders/thing.gdshader")
		for slot in ["albedo", "normal", "orm"]:
			var p := "res://textures/sub_%s_%s.png" % [set_, slot]
			if ResourceLoader.exists(p):
				m.set_shader_parameter(slot + "_tex", load(p))
		m.set_shader_parameter(&"growth_amt", 0.0)
		m.set_shader_parameter(&"metallic", 0.85 if set_ in ["alien", "steel"] else 0.0)
		if what == "piece":
			m.set_shader_parameter(&"tint", Vector3(0.16, 0.17, 0.20))
		if set_ == "alien":
			m.set_shader_parameter(&"emit", seam)
			m.set_shader_parameter(&"emit_pulse", 0.35)
		mi.set_surface_override_material(i, m)


static func glow(root: Node, k: float) -> void:
	for mi: MeshInstance3D in ([root] if root is MeshInstance3D else []) + root.find_children("*", "MeshInstance3D", true, false):
		for i in mi.get_surface_override_material_count():
			var m := mi.get_surface_override_material(i) as ShaderMaterial
			if m:
				m.set_shader_parameter(&"emit", seam * k)
