class_name StationLook
extends RefCounted
## Gives every mesh in the station its shader. Meshes are grouped by surface: paint, steel...

const LIT := preload("res://shaders/station.gdshader")
const PROP := preload("res://shaders/prop.gdshader")

## metallic, wear, roughness multiplier, relief
const SURFACES := {
	"paint": [0.0, 0.8, 1.05, 0.5],
	"steel": [0.75, 0.6, 0.9, 1.0],
	"dark": [0.0, 0.55, 0.9, 1.0],
	"floor": [0.55, 0.7, 0.9, 1.0],
	"brass": [0.9, 0.35, 0.8, 0.8],
	"rubber": [0.0, 0.0, 1.0, 1.0],
	"wood": [0.0, 0.1, 0.9, 1.0],
	"decal": [0.0, 0.0, 1.0, 0.5],
}

static var _made := {}


static func surface_of(n: String) -> String:
	for s in SURFACES:
		if n.contains(s):
			return s
	return "steel"


static func material(surface: String, lit: bool, meta: Dictionary) -> ShaderMaterial:
	var key := surface + ("L" if lit else "P")
	if _made.has(key):
		return _made[key]
	var m := ShaderMaterial.new()
	m.shader = LIT if lit else PROP
	for slot in ["albedo", "normal", "orm"]:
		var path := "res://textures/%s_%s.png" % [surface, slot]
		if ResourceLoader.exists(path):
			m.set_shader_parameter(slot + "_tex", load(path))
	var s: Array = SURFACES[surface]
	m.set_shader_parameter(&"metallic", s[0])
	m.set_shader_parameter(&"wear", s[1])
	m.set_shader_parameter(&"rough_mul", s[2])
	m.set_shader_parameter(&"normal_amt", s[3])
	if lit:
		if ResourceLoader.exists("res://textures/lightmap.png"):
			m.set_shader_parameter(&"lightmap", load("res://textures/lightmap.png"))
		m.set_shader_parameter(&"lm_scale", float((meta.get("lightmap", {}) as Dictionary).get("scale", 2.0)))
		if surface == "decal":
			m.set_shader_parameter(&"cutout", 0.5)
			m.set_shader_parameter(&"self_lit", 0.03)
	_made[key] = m
	return m


static func lens() -> ShaderMaterial:
	if not _made.has("lens"):
		var m := ShaderMaterial.new()
		m.shader = preload("res://shaders/lens.gdshader")
		_made["lens"] = m
	return _made["lens"]


static func apply(root: Node, meta: Dictionary) -> void:
	_made.clear()
	for mi: MeshInstance3D in root.find_children("*", "MeshInstance3D", true, false):
		if mi.name.begins_with("scr_"):
			continue
		if mi.name.begins_with("static_lens"):
			mi.material_override = lens()
			continue
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		var lit := mi.name.begins_with("static_")
		for i in mi.mesh.get_surface_count():
			var src := mi.mesh.surface_get_material(i)
			if src and src.resource_name == "lens":
				mi.set_surface_override_material(i, lens())
				continue
			var label := String(mi.name) if lit else (src.resource_name if src else String(mi.name))
			mi.set_surface_override_material(i, material(surface_of(label.to_lower()), lit, meta))
