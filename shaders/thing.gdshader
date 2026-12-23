shader_type spatial;
render_mode unshaded, cull_back;
#include "sea.gdshaderinc"
// Anything solid out in the water: rocks, coral, wreck, the arm.

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D orm_tex : hint_default_white, filter_linear_mipmap, repeat_enable;
uniform sampler2D caustics : hint_default_black, filter_linear_mipmap, repeat_enable;
uniform vec3 tint = vec3(1.0);
uniform vec3 growth = vec3(0.16, 0.20, 0.10);
uniform float growth_amt = 0.0;
uniform float metallic = 0.0;
uniform float rough_mul = 1.0;
uniform vec3 emit = vec3(0.0);
uniform float emit_pulse = 0.0;
uniform float vary = 0.12;
instance uniform float highlight = 0.0;

varying vec3 wpos;
varying vec3 wn;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wn = normalize(mat3(MODEL_MATRIX) * NORMAL);
}

void fragment() {
	vec3 cam = (INV_VIEW_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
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
	vec2 nxy = texture(normal_tex, UV).xy * 2.0 - 1.0;
	float nz = sqrt(max(1.0 - dot(nxy, nxy), 0.04));
	vec3 n = normalize(T * inv * nxy.x - B * inv * nxy.y + gn * nz);
	vec3 orm = texture(orm_tex, UV).rgb;
	vec3 base = texture(albedo_tex, UV).rgb * tint;
	base *= 1.0 + (COLOR.b - 0.5) * vary * 2.0;
	float g = clamp(COLOR.g * growth_amt + (gn.y * 0.5) * growth_amt * noise3(wpos * 1.7), 0.0, 1.0);
	base = mix(base, growth * (0.6 + 0.8 * noise3(wpos * 6.0)), g);
	float rough = clamp(mix(orm.g * rough_mul, 0.9, g), 0.12, 1.0);
	float metal = metallic * (1.0 - g);
	float ca = 0.0;
	if (wpos.y > -62.0 && n.y > 0.0) {
		vec2 c = wpos.xz * 0.085 + SUN.xz * wpos.y * 0.03;
		ca = min(texture(caustics, c + TIME * vec2(0.016, 0.011)).r, texture(caustics, c * 1.31 - TIME * vec2(0.012, 0.017) + 0.4).r);
	}
	vec3 v = normalize(cam - wpos);
	Lit l = light_at(wpos, n, v, COLOR.r * orm.r, rough, ca);
	vec3 f0 = mix(vec3(0.04), base, metal);
	vec3 c = base * (1.0 - metal * 0.8) * l.diffuse + l.spec * f0 * 9.0 + metal * f0 * water_col(wpos.y, reflect(-v, n)) * 0.8;
	float beat = 1.0 - emit_pulse * (0.5 + 0.5 * sin(TIME * 1.7 + COLOR.b * 6.28 + wpos.x));
	c += emit * COLOR.a * beat;
	c += highlight * vec3(1.0, 0.72, 0.30) * (0.05 + 0.6 * pow(1.0 - max(dot(gn, v), 0.0), 2.0));
	c += sonar_ring(wpos, n);
	ALBEDO = finish(through_water(c, cam, wpos), FRAGCOORD.xy);
}
