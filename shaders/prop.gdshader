shader_type spatial;
render_mode unshaded, cull_back;
#include "light.gdshaderinc"
// Things that move: same three lights, worked out on the spot.

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D orm_tex : hint_default_white, filter_linear_mipmap, repeat_enable;
uniform vec3 tint = vec3(1.0);
uniform vec3 wear_col = vec3(0.36, 0.34, 0.31);
uniform float wear = 0.5;
uniform float metallic = 0.0;
uniform float rough_mul = 1.0;
uniform float normal_amt = 1.0;
uniform float self_lit = 0.0;
instance uniform float highlight = 0.0;

varying vec3 wpos;
varying vec3 wn;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wn = normalize(mat3(MODEL_MATRIX) * NORMAL);
}

float fall(vec3 d, float k) {
	return k / (k + dot(d, d));
}

void fragment() {
	vec4 a = texture(albedo_tex, UV);
	vec3 gn = normalize(wn);
	vec3 dp1 = dFdx(wpos);
	vec3 dp2 = dFdy(wpos);
	vec2 du1 = dFdx(UV);
	vec2 du2 = dFdy(UV);
	vec3 p2 = cross(dp2, gn);
	vec3 p1 = cross(gn, dp1);
	vec3 T = p2 * du1.x + p1 * du2.x;
	vec3 B = p2 * du1.y + p1 * du2.y;
	float inv = inversesqrt(max(max(dot(T, T), dot(B, B)), 1e-12));
	// compressed normal maps keep only x and y
	vec2 nxy = (texture(normal_tex, UV).xy * 2.0 - 1.0) * normal_amt;
	float nz = sqrt(max(1.0 - dot(nxy, nxy), 0.04));
	vec3 n = normalize(T * inv * nxy.x - B * inv * nxy.y + gn * nz);
	vec3 orm = texture(orm_tex, UV).rgb;
	float edge = clamp(COLOR.g * wear * (0.4 + 1.4 * orm.g), 0.0, 1.0);
	vec3 base = mix(a.rgb * tint, wear_col, edge) * mix(0.45, 1.0, COLOR.r);
	float rough = clamp(orm.g * rough_mul, 0.12, 1.0);
	float metal = max(metallic, edge * 0.8) * 0.9;

	vec3 V = normalize(CAMERA_POSITION_WORLD - wpos);
	vec3 d0 = lamp_pos - wpos;
	vec3 d1 = emerg_pos - wpos;
	vec3 d2 = glow_pos - wpos;
	vec3 l0 = normalize(d0);
	vec3 l1 = normalize(d1);
	vec3 l2 = normalize(d2);
	vec3 amt = vec3(
		(0.16 + 0.84 * max(dot(n, l0) * 0.8 + 0.2, 0.0)) * fall(d0, 0.9),
		(0.16 + 0.84 * max(dot(n, l1) * 0.8 + 0.2, 0.0)) * fall(d1, 1.1),
		(0.20 + 0.80 * max(dot(n, l2) * 0.7 + 0.3, 0.0)) * fall(d2, 0.35));
	vec3 light = amt.x * lamp_col + amt.y * emerg_col + amt.z * glow_col;
	float fres = pow(1.0 - max(dot(n, V), 0.0), 5.0);
	vec3 f0 = mix(vec3(0.04), base, metal);
	vec3 F = f0 + (1.0 - f0) * fres * (1.0 - rough) * 0.6;
	vec3 sp = spec_lobe(n, V, l0, rough) * amt.x * lamp_col
		+ spec_lobe(n, V, l1, rough) * amt.y * emerg_col
		+ spec_lobe(n, V, l2, rough) * amt.z * glow_col;
	vec3 c = base * (1.0 - metal * 0.75) * light * orm.r + F * (sp * 9.0 + light * 0.35);
	// a warm edge when your hand is close enough to take it
	c += highlight * (0.02 + 0.22 * pow(1.0 - max(dot(gn, V), 0.0), 2.5)) * vec3(1.0, 0.72, 0.4);
	c += a.rgb * self_lit * glow_col;
	ALBEDO = finish(c, FRAGCOORD.xy);
}
