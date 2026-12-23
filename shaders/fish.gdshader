shader_type spatial;
render_mode unshaded, cull_disabled;
#include "sea.gdshaderinc"
// A whole school in one draw. Each fish works out for itself where it is, and gets out of your way.
uniform vec3 centre = vec3(0.0);
uniform vec3 spread = vec3(6.0, 2.5, 6.0);
uniform float roam = 14.0;
uniform float pace = 0.10;
uniform vec3 back = vec3(0.10, 0.22, 0.34);
uniform vec3 flank = vec3(0.75, 0.85, 0.92);
uniform vec3 stripe = vec3(1.0, 0.75, 0.10);
uniform float stripe_amt = 0.5;
uniform float glow = 0.0;
varying vec3 wpos;
varying vec3 wn;
varying vec3 lp;

vec3 where(float t, vec4 s) {
	float a = t * pace * 6.28;
	vec3 c = centre + vec3(sin(a) * roam, sin(a * 1.7) * roam * 0.14, sin(a * 2.0) * roam * 0.5);
	float r = 0.35 + 0.65 * s.x;
	float w = s.y * 6.2832 + t * (0.55 + 0.35 * s.z);
	return c + vec3(cos(w) * r, (s.w - 0.5) * 1.4 + 0.18 * sin(t * 0.9 + s.z * 9.0), sin(w) * r) * spread;
}

vec3 dodge(vec3 p) {
	vec3 d = p - sub_pos - vec3(0.0, 1.2, 0.0);
	float l = length(d);
	return p + d / max(l, 0.01) * 4.5 * exp(-l * l * 0.075);
}

void vertex() {
	vec4 s = INSTANCE_CUSTOM;
	vec3 p = dodge(where(TIME, s));
	vec3 q = dodge(where(TIME + 0.12, s));
	vec3 f = normalize(q - p);
	vec3 r = normalize(cross(vec3(0.0, 1.0, 0.0), f));
	vec3 u = cross(f, r);
	lp = VERTEX;
	float size = 0.75 + 0.5 * s.z;
	vec3 m = VERTEX;
	m.x += sin(TIME * (9.0 + 4.0 * s.x) + m.z * 9.0 + s.y * 20.0) * 0.10 * smoothstep(0.25, -0.5, m.z) * 0.6;
	wpos = p + (r * m.x + u * m.y + f * m.z) * size * length(MODEL_MATRIX[0].xyz);
	wn = normalize(r * NORMAL.x + u * NORMAL.y + f * NORMAL.z);
	VERTEX = (inverse(MODEL_MATRIX) * vec4(wpos, 1.0)).xyz;
}

void fragment() {
	vec3 cam = (INV_VIEW_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	vec3 v = normalize(cam - wpos);
	vec3 n = normalize(wn);
	n = dot(n, v) < 0.0 ? -n : n;
	vec3 base = mix(flank, back, smoothstep(-0.02, 0.10, lp.y));
	base = mix(base, stripe, stripe_amt * smoothstep(0.035, 0.015, abs(lp.y - 0.02)));
	float eye = 1.0 - smoothstep(0.016, 0.022, length(lp.zy - vec2(0.36, 0.035)));
	base = mix(base, vec3(0.01), eye);
	Lit l = light_at(wpos, n, v, 1.0, 0.30, 0.15);
	vec3 c = base * l.diffuse + l.spec * 0.8 + base * glow * vec3(0.2, 0.9, 1.0);
	c += sonar_ring(wpos, n);
	ALBEDO = finish(through_water(c, cam, wpos), FRAGCOORD.xy);
}
