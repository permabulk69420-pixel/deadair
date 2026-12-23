shader_type spatial;
render_mode unshaded, cull_disabled, blend_add, depth_draw_never;
#include "sea.gdshaderinc"
// Jellies: hardly there at all, except for their edges and their light.
uniform vec3 centre = vec3(0.0);
uniform vec3 spread = vec3(20.0);
uniform int how = 2;
uniform vec3 glow = vec3(0.3, 0.5, 1.0);
varying vec3 wpos;
varying vec3 wn;
varying float down;
varying float seed;
void vertex() {
	vec4 s = INSTANCE_CUSTOM;
	seed = s.x;
	float ph = TIME * (1.1 + 0.5 * s.y) + s.x * 30.0;
	vec3 p = centre + (s.xyz - 0.5) * 2.0 * spread;
	p.y += sin(TIME * 0.05 + s.w * 20.0) * 3.0 + 0.10 * sin(ph);
	p.x += sin(TIME * 0.04 + s.z * 30.0) * 2.5;
	vec3 d = p - sub_pos - vec3(0.0, 1.2, 0.0);
	p += normalize(d) * 2.8 * exp(-dot(d, d) * 0.10);
	float size = length(MODEL_MATRIX[0].xyz);
	vec3 m = VERTEX;
	down = COLOR.b;
	float squeeze = 1.0 - 0.20 * sin(ph) * smoothstep(0.05, 0.4, down) * (1.0 - smoothstep(0.4, 0.9, down) * 0.6);
	m.xz *= squeeze;
	m.y += 0.05 * sin(ph) * (1.0 - down);
	m.xz += vec2(sin(m.y * 4.0 + ph * 0.6), cos(m.y * 3.4 + ph * 0.5)) * 0.12 * COLOR.g * COLOR.g;
	float tilt = 0.25 * sin(s.w * 50.0 + TIME * 0.07);
	m.x += m.y * tilt;
	wpos = p + m * size;
	wn = normalize(NORMAL);
	VERTEX = (inverse(MODEL_MATRIX) * vec4(wpos, 1.0)).xyz;
}
void fragment() {
	vec3 cam = (INV_VIEW_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	vec3 v = normalize(cam - wpos);
	float rim = pow(1.0 - abs(dot(normalize(wn), v)), 2.0);
	Lit l = light_at(wpos, normalize(wn), v, 1.0, 0.4, 0.0);
	float wave = 0.5 + 0.5 * sin(TIME * 1.6 - down * 9.0 + seed * 40.0);
	vec3 c = (l.diffuse * 0.10 + water_col(wpos.y, vec3(0.0, 1.0, 0.0)) * 0.20) * (0.10 + rim) ;
	c += glow * (0.05 + 0.35 * rim + COLOR.a * 1.4) * (0.35 + 0.65 * wave) * (1.0 - exp(min(wpos.y, 0.0) * 0.02) * 0.7);
	float d = length(wpos - cam);
	ALBEDO = c * exp(-d * AIR_K * 1.1) * 0.55;
	ALPHA = 1.0;
}
