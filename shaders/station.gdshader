shader_type spatial;
render_mode unshaded, cull_back;
#include "light.gdshaderinc"

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D orm_tex : hint_default_white, filter_linear_mipmap, repeat_enable;
uniform sampler2D lightmap : hint_default_white, filter_linear_mipmap, repeat_disable;
uniform float lm_scale = 1.0;
uniform vec3 tint = vec3(1.0);
uniform vec3 wear_col = vec3(0.36, 0.34, 0.31);
uniform float wear = 0.5;
uniform float metallic = 0.0;
uniform float rough_mul = 1.0;
uniform float normal_amt = 1.0;
uniform float cutout = 0.0;
uniform float self_lit = 0.0;

varying vec3 wpos;
varying vec3 wn;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wn = normalize(mat3(MODEL_MATRIX) * NORMAL);
}

void fragment() {
	vec4 a = texture(albedo_tex, UV);
	if (cutout > 0.0 && a.a < cutout) {
		discard;
	}
	vec3 gn = normalize(wn);
	// tangent frame from derivatives: no tangents to store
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
	float grime = mix(0.82, 1.0, COLOR.r);   // the baked light already knows about corners
	float edge = clamp(COLOR.g * wear * (0.4 + 1.4 * orm.g), 0.0, 1.0);
	vec3 base = mix(a.rgb * tint, wear_col, edge) * grime;
	float rough = clamp(orm.g * rough_mul * mix(1.0, 0.75, edge), 0.12, 1.0);
	float metal = max(metallic, edge * 0.8) * 0.9;

	// wet below the tide mark, and a hand's breadth above it
	float wet = 1.0 - smoothstep(water_y, water_y + 0.05, wpos.y);
	wet *= step(0.004, water_y);
	base *= mix(1.0, 0.5, wet);
	rough = mix(rough, 0.18, wet);

	vec3 L = texture(lightmap, UV2).rgb;
	L = L * L * lm_scale;
	vec3 V = normalize(CAMERA_POSITION_WORLD - wpos);
	vec3 l0 = normalize(lamp_pos - wpos);
	vec3 l1 = normalize(emerg_pos - wpos);
	vec3 l2 = normalize(glow_pos - wpos);
	// bend the flat baked light round the fine detail
	vec3 relief = vec3(
		(0.35 + max(dot(n, l0), 0.0)) / (0.35 + max(dot(gn, l0), 0.0)),
		(0.35 + max(dot(n, l1), 0.0)) / (0.35 + max(dot(gn, l1), 0.0)),
		(0.5 + max(dot(n, l2), 0.0)) / (0.5 + max(dot(gn, l2), 0.0)));
	L *= min(relief, vec3(2.0));
	vec3 light = L.r * lamp_col + L.g * emerg_col + L.b * glow_col;

	float fres = pow(1.0 - max(dot(n, V), 0.0), 5.0);
	vec3 f0 = mix(vec3(0.04), base, metal);
	vec3 F = f0 + (1.0 - f0) * fres * (1.0 - rough) * 0.6;
	vec3 sp = spec_lobe(n, V, l0, rough) * L.r * lamp_col
		+ spec_lobe(n, V, l1, rough) * L.g * emerg_col
		+ spec_lobe(n, V, l2, rough) * L.b * glow_col;
	vec3 c = base * (1.0 - metal * 0.75) * light * orm.r + F * (sp * 9.0 + light * 0.35 * orm.r);
	c += a.rgb * self_lit * glow_col;
	ALBEDO = finish(c, FRAGCOORD.xy);
}
