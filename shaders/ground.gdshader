shader_type spatial;
render_mode unshaded, cull_back;
#include "sea.gdshaderinc"
// Sea floor: rock and sand by the vertex mask, encrusted where it's alive, no UVs needed.

uniform sampler2D sand_a : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D sand_n : hint_normal, filter_linear_mipmap, repeat_enable;
uniform sampler2D rock_a : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D rock_n : hint_normal, filter_linear_mipmap, repeat_enable;
uniform sampler2D reef_a : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D caustics : hint_default_black, filter_linear_mipmap, repeat_enable;

varying vec3 wpos;
varying vec3 wn;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wn = normalize(mat3(MODEL_MATRIX) * NORMAL);
}

void fragment() {
	vec3 cam = (INV_VIEW_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	float dist = length(wpos - cam);
	vec3 n = normalize(wn);
	// project from the side the ground faces most: one sample, not three
	vec3 an = abs(normalize(cross(dFdy(wpos), dFdx(wpos))));
	vec2 uv = an.y > 0.62 ? wpos.xz : (an.x > an.z ? wpos.zy : wpos.xy);
	vec3 tx = an.y > 0.62 ? vec3(1, 0, 0) : (an.x > an.z ? vec3(0, 0, 1) : vec3(1, 0, 0));
	vec3 ty = an.y > 0.62 ? vec3(0, 0, 1) : vec3(0, 1, 0);
	float wob = noise3(wpos * 0.23);
	vec3 sand = texture(sand_a, uv * 0.42).rgb;
	vec3 rock = texture(rock_a, uv * 0.21 + wob * 0.12).rgb;
	vec3 reef = texture(reef_a, uv * 0.33 + 0.3).rgb;
	float s = smoothstep(0.35, 0.65, COLOR.g + (wob - 0.5) * 0.35 + (rock.g - 0.4) * 0.4);
	float alive = smoothstep(0.25, 0.75, COLOR.b + (wob - 0.5) * 0.5) * (1.0 - s * 0.7);
	vec3 base = mix(rock, sand, s);
	base = mix(base, reef * vec3(1.12, 0.96, 0.98), alive);
	// large slow patches so that nothing repeats
	base *= 0.72 + 0.56 * noise3(wpos * 0.055 + 9.0);
	vec2 nm = mix(texture(rock_n, uv * 0.21 + wob * 0.12).xy, texture(sand_n, uv * 0.42).xy, s) * 2.0 - 1.0;
	float near_ = 1.0 - smoothstep(18.0, 45.0, dist);
	vec3 nn = normalize(n + (tx * nm.x + ty * nm.y) * near_ * 0.95);
	float ca = 0.0;
	if (wpos.y > -62.0 && nn.y > 0.0) {
		vec2 c = wpos.xz * 0.085 + SUN.xz * wpos.y * 0.03;
		float a = texture(caustics, c + TIME * vec2(0.016, 0.011)).r;
		float b = texture(caustics, c * 1.31 - TIME * vec2(0.012, 0.017) + 0.4).r;
		ca = min(a, b);
	}
	vec3 v = normalize(cam - wpos);
	Lit l = light_at(wpos, nn, v, COLOR.r, mix(0.75, 0.62, alive), ca);
	vec3 c = base * l.diffuse + l.spec * 0.10;
	c += sonar_ring(wpos, nn);
	ALBEDO = finish(through_water(c, cam, wpos), FRAGCOORD.xy);
}
