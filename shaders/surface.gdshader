shader_type spatial;
render_mode unshaded, cull_disabled, depth_draw_never;
#include "sea.gdshaderinc"
// The underside of the sea: a round bright window straight up, a rippling mirror everywhere else.
varying vec3 wpos;
void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}
void fragment() {
	vec3 cam = (INV_VIEW_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	vec3 d = normalize(wpos - cam);
	vec3 n = vec3(0.0, -1.0, 0.0);
	float far_ = 1.0 - smoothstep(20.0, 90.0, length(wpos - cam));
	for (int i = 0; i < 5; i++) {
		float f = 0.35 + float(i) * 0.47;
		float a = float(i) * 2.39 + 0.4;
		vec2 k = vec2(cos(a), sin(a));
		n.xz += k * cos(dot(wpos.xz, k) * f + TIME * (0.8 + 0.35 * float(i)) + float(i) * 1.7) * 0.075 * mix(0.4, 1.0, far_);
	}
	n = normalize(n);
	float c = max(dot(d, -n), 0.0);
	float open = smoothstep(0.650, 0.690, c);
	vec3 r = refract(d, n, 1.333);
	vec3 sky = mix(vec3(0.75, 0.92, 1.05), vec3(0.32, 0.60, 0.95), clamp(r.y, 0.0, 1.0)) * 3.2;
	sky += vec3(26.0, 23.0, 18.0) * pow(max(dot(normalize(r + vec3(0.0, 1e-4, 0.0)), normalize(vec3(0.33, 0.88, 0.36))), 0.0), 240.0);
	vec3 mirror = water_col(-6.0, reflect(d, n)) * 1.15 + vec3(0.05, 0.12, 0.12) * pow(1.0 - abs(c - 0.66), 14.0);
	vec3 col = mix(mirror, sky, open);
	ALBEDO = finish(through_water(col, cam, wpos), FRAGCOORD.xy);
}
