shader_type spatial;
render_mode unshaded, cull_back;
#include "sea.gdshaderinc"
// Nose along -Z. Swims with its whole back half.
uniform vec3 back = vec3(0.055, 0.075, 0.095);
uniform vec3 belly = vec3(0.62, 0.68, 0.70);
uniform sampler2D caustics : hint_default_black, filter_linear_mipmap, repeat_enable;
varying vec3 wpos;
varying vec3 wn;
varying vec3 lp;
void vertex() {
	lp = VERTEX;
	vec3 p = VERTEX;
	float k = smoothstep(-2.0, 7.5, p.z);
	p.y += sin(TIME * 1.15 - p.z * 0.30) * 1.15 * k * k;
	p.y += sin(TIME * 0.6 + 1.0) * 0.35 * smoothstep(1.4, 4.5, abs(p.x)) * step(p.z, 1.0);
	wpos = (MODEL_MATRIX * vec4(p, 1.0)).xyz;
	wn = normalize(mat3(MODEL_MATRIX) * NORMAL);
	VERTEX = p;
}
void fragment() {
	vec3 cam = (INV_VIEW_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	vec3 v = normalize(cam - wpos);
	vec3 n = normalize(wn);
	float mott = noise3(lp * 1.3) * 0.6 + noise3(lp * 4.1) * 0.4;
	float pale = smoothstep(-0.15, -0.55, n.y + (mott - 0.5) * 0.9);
	vec3 base = mix(back * (0.7 + 0.8 * mott), belly, pale);
	float groove = smoothstep(0.6, 1.0, sin(lp.x * 17.0)) * step(lp.z, -0.5) * pale;
	base *= 1.0 - 0.45 * groove;
	base = mix(base, vec3(0.55, 0.56, 0.50), smoothstep(0.72, 0.80, noise3(lp * 7.0)) * smoothstep(-2.0, -5.0, lp.z) * 0.7);
	vec2 c = wpos.xz * 0.085;
	float ca = n.y > 0.0 ? min(texture(caustics, c + TIME * 0.015).r, texture(caustics, c * 1.31 - TIME * 0.014 + 0.4).r) : 0.0;
	Lit l = light_at(wpos, n, v, 1.0, 0.45, ca);
	vec3 col = base * l.diffuse + l.spec * 0.25;
	ALBEDO = finish(through_water(col, cam, wpos), FRAGCOORD.xy);
}
