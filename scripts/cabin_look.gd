class_name CabinLook
extends RefCounted
## Surfaces inside and on the sub: metallic, wear, roughness.
const SURFACES := {
	"white": [0.0, 0.7, 0.9], "orange": [0.0, 0.7, 0.9], "paint": [0.0, 0.7, 1.0], "steel": [0.8, 0.5, 0.9], "dark": [0.0, 0.5, 0.95],
	"rubber": [0.0, 0.0, 1.0], "leather": [0.0, 0.3, 0.9], "fabric": [0.0, 0.0, 1.0], "brass": [0.9, 0.35, 0.8], "decal": [0.0, 0.0, 1.0], "lens": [0.0, 0.0, 0.4]}
static var _made := {}


static func plain() -> ShaderMaterial:
	return _mat("dark", "prop")


static func _mat(surface: String, shader: String) -> ShaderMaterial:
	var key := surface + shader
	if _made.has(key):
		return _made[key]
	var m := ShaderMaterial.new()
	m.shader = load("res://shaders/%s.gdshader" % shader)
	for slot in ["albedo", "normal", "orm"]:
		var p := "res://textures/sub_%s_%s.png" % [surface, slot]
		if ResourceLoader.exists(p):
			m.set_shader_parameter(slot + "_tex", load(p))
	var s: Array = SURFACES.get(surface, [0.0, 0.4, 1.0])
	m.set_shader_parameter(&"metallic", s[0])
	m.set_shader_parameter(&"rough_mul", s[2])
	if shader != "thing":
		m.set_shader_parameter(&"wear", s[1])
	if shader == "cabin":
		if ResourceLoader.exists("res://textures/sub_lightmap.png"):
			m.set_shader_parameter(&"lightmap", load("res://textures/sub_lightmap.png"))
		var d: Variant = JSON.parse_string(FileAccess.get_file_as_string("res://sub/sub_meta.json")) if FileAccess.file_exists("res://sub/sub_meta.json") else null
		var lm: Variant = d.get("lightmap", {}) if d is Dictionary else {}
		m.set_shader_parameter(&"lm_scale", float(lm.get("scale", 1.0)) if lm is Dictionary else 1.0)
		if surface == "decal":
			m.set_shader_parameter(&"cutout", 0.5)
	_made[key] = m
	return m


static func surface_of(label: String) -> String:
	var best := ""
	for s: String in SURFACES:
		if label.to_lower().contains(s) and s.length() > best.length():
			best = s
	return best if best != "" else "dark"


static func apply(root: Node) -> void:
	for mi: MeshInstance3D in root.find_children("*", "MeshInstance3D", true, false):
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		if mi.name.begins_with("scr_") or mi.name.begins_with("glass"):
			continue
		var kind := "cabin" if mi.name.begins_with("static_") and not mi.name.contains("ext") else ("thing" if mi.name.contains("ext") or mi.name.begins_with("arm_") or mi.name.begins_with("claw_") else "prop")
		for i in mi.mesh.get_surface_count():
			var src := mi.mesh.surface_get_material(i)
			mi.set_surface_override_material(i, _mat(surface_of(src.resource_name if src and src.resource_name != "" else String(mi.name)), kind))
