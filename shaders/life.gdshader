shader_type spatial;
render_mode unshaded, cull_disabled;
#include "sea.gdshaderinc"
// Mantas, turtles, squid: each goes round its own slow loop and moves the way its kind does.
uniform vec3 centre = vec3(0.0);
uniform vec3 spread = vec3(20.0, 4.0, 20.0);
uniform int how = 0;
varying vec3 wpos;
varying vec3 wn;
varying vec3 lp;

vec3 where(float t, vec4 s) {
	float sp = how == 3 ? 0.075 : (how == 1 ? 0.040 : 0.050);
	float a = s.x * 6.2832 + t * sp * (0.75 + 0.5 * s.y) * (s.w > 0.5 ? 1.0 : -1.0);
	float r = 0.45 + 0.55 * s.z;
	vec3 p = centre + vec3(cos(a) * r, (s.y - 0.5) + 0.35 * sin(a * 2.0 + s.w * 6.0), sin(a) * r) * spread;
	vec3 d = p - sub_pos - vec3(0.0, 1.2, 0.0);
	return p + normalize(d) * 3.5 * exp(-dot(d, d) * 0.05);
}

void vertex() {
	vec4 s = INSTANCE_CUSTOM;
	vec3 p = where(TIME, s);
	vec3 q = where(TIME + 0.4, s);
	vec3 f = normalize(q - p);
	vec3 r = normalize(cross(f, vec3(0.0, 1.0, 0.0)));
	vec3 u = cross(r, f);
	float size = length(MODEL_MATRIX[0].xyz);
	vec3 m = VERTEX;
	lp = VERTEX;
	float flex = COLOR.g;
	float ph = TIME * (how == 1 ? 1.5 : 1.25) + s.x * 20.0;
	if (how == 0) {
		m.y += sin(ph - abs(m.x) * 1.1) * 0.55 * flex * abs(m.x) * 0.6;
	} else if (how == 1) {
		m.y += sin(ph + m.z * 1.2) * 0.42 * flex;
		m.z += cos(ph) * 0.16 * flex;
	} else {
		m.xy += vec2(sin(ph * 2.0 + m.z * 6.0), cos(ph * 1.7 + m.z * 5.0)) * 0.05 * flex;
	}
	// their nose is -Z
	wpos = p + (r * m.x + u * m.y - f * m.z) * size;
	wn = normalize(r * NORMAL.x + u * NORMAL.y - f * NORMAL.z);
	VERTEX = (inverse(MODEL_MATRIX) * vec4(wpos, 1.0)).xyz;
}

void fragment() {
	vec3 cam = (INV_VIEW_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	vec3 v = normalize(cam - wpos);
	vec3 n = normalize(wn);
	n = dot(n, v) < 0.0 ? -n : n;
	float mott = noise3(lp * 7.0);
	vec3 base;
	vec3 emit = vec3(0.0);
	if (how == 0) {
		base = mix(vec3(0.035, 0.045, 0.060), vec3(0.72, 0.75, 0.74), COLOR.b);
	} else if (how == 1) {
		float sc = noise3(lp * vec3(14.0, 6.0, 14.0));
		base = mix(vec3(0.30, 0.26, 0.14) * (0.6 + 0.8 * mott), mix(vec3(0.10, 0.075, 0.03), vec3(0.42, 0.24, 0.07), sc), COLOR.b);
	} else {
		base = mix(vec3(0.45, 0.10, 0.07), vec3(0.70, 0.42, 0.34), mott);
		emit = vec3(0.25, 0.9, 1.3) * COLOR.a * (0.5 + 0.5 * sin(TIME * 3.0 + lp.z * 9.0));
	}
	Lit l = light_at(wpos, n, v, COLOR.r, 0.45, 0.2);
	vec3 c = base * l.diffuse + l.spec * 0.2 + emit;
	c += sonar_ring(wpos, n);
	ALBEDO = finish(through_water(c, cam, wpos), FRAGCOORD.xy);
}
