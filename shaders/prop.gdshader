shader_type spatial;
render_mode unshaded, cull_back;
#include "cabin.gdshaderinc"
// Things in the cabin that move: handles, needles, your hands.

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D orm_tex : hint_default_white, filter_linear_mipmap, repeat_enable;
uniform vec3 tint = vec3(1.0);
uniform vec3 wear_col = vec3(0.42, 0.40, 0.37);
uniform float wear = 0.5;
uniform float metallic = 0.0;
uniform float rough_mul = 1.0;
uniform float normal_amt = 1.0;
instance uniform float highlight = 0.0;
varying vec3 lpos;
varying vec3 ln;

void vertex() {
	mat4 m = sub_inv * MODEL_MATRIX;
	lpos = (m * vec4(VERTEX, 1.0)).xyz;
	ln = normalize(mat3(m) * NORMAL);
}

float fall(vec3 d, float k) {
	return k / (k + dot(d, d));
}

void fragment() {
	vec4 a = texture(albedo_tex, UV);
	vec3 gn = normalize(ln);
	vec3 dp1 = dFdx(lpos);
	vec3 dp2 = dFdy(lpos);
	vec2 du1 = dFdx(UV);
	vec2 du2 = dFdy(UV);
	vec3 p2 = cross(dp2, gn);
	vec3 p1 = cross(gn, dp1);
	vec3 T = p2 * du1.x + p1 * du2.x;
	vec3 B = p2 * du1.y + p1 * du2.y;
	float inv = inversesqrt(max(max(dot(T, T), dot(B, B)), 1e-12));
	vec2 nxy = (texture(normal_tex, UV).xy * 2.0 - 1.0) * normal_amt;
	vec3 n = normalize(T * inv * nxy.x - B * inv * nxy.y + gn * sqrt(max(1.0 - dot(nxy, nxy), 0.04)));
	vec3 orm = texture(orm_tex, UV).rgb;
	float edge = clamp(COLOR.g * wear * (0.4 + 1.4 * orm.g), 0.0, 1.0);
	vec3 base = mix(a.rgb * tint, wear_col, edge) * mix(0.45, 1.0, COLOR.r);
	float rough = clamp(orm.g * rough_mul, 0.12, 1.0);
	float metal = max(metallic, edge * 0.8) * 0.9;
	vec3 cam = (sub_inv * INV_VIEW_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	vec3 v = normalize(cam - lpos);
	vec3 d0 = vec3(0.0, 2.3, 0.35) - lpos;
	vec3 d1 = vec3(0.0, 1.05, -0.50) - lpos;
	vec3 l0 = normalize(d0);
	vec3 l1 = normalize(d1);
	vec3 l2 = normalize(vec3(0.15, 1.0, -0.75));
	vec3 amt = vec3(
		(0.16 + 0.84 * max(dot(n, l0) * 0.8 + 0.2, 0.0)) * fall(d0, 0.9),
		(0.20 + 0.80 * max(dot(n, l1) * 0.7 + 0.3, 0.0)) * fall(d1, 0.12),
		0.22 + 0.78 * max(dot(n, l2) * 0.7 + 0.3, 0.0));
	vec3 light = amt.x * cabin_col + amt.y * glow_col + amt.z * day_col;
	vec3 f0 = mix(vec3(0.04), base, metal);
	vec3 F = f0 + (1.0 - f0) * pow(1.0 - max(dot(n, v), 0.0), 5.0) * (1.0 - rough) * 0.6;
	vec3 sp = gloss(n, v, l0, rough) * amt.x * cabin_col + gloss(n, v, l1, rough) * amt.y * glow_col + gloss(n, v, l2, rough) * amt.z * day_col;
	vec3 c = base * (1.0 - metal * 0.75) * light * orm.r + F * (sp * 9.0 + light * 0.35);
	c += highlight * (0.03 + 0.55 * pow(1.0 - max(dot(gn, v), 0.0), 2.0)) * vec3(1.0, 0.72, 0.34);
	c += stranger(lpos, n, v, rough, base, metal);
	ALBEDO = finish(c, FRAGCOORD.xy);
}
