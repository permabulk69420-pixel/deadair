shader_type spatial;
render_mode unshaded, cull_back, blend_add, depth_draw_never;
#include "cabin.gdshaderinc"
// Thick acrylic: you mostly notice it at the edges, and when the cabin's brighter than the sea.
varying vec3 lpos;
void vertex() {
	lpos = VERTEX;
}
void fragment() {
	vec3 cam = (sub_inv * INV_VIEW_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	vec3 v = normalize(cam - lpos);
	vec3 n = normalize(vec3(0.0, 1.42, -0.10) - lpos);
	float f = pow(1.0 - max(dot(n, v), 0.0), 3.0);
	vec3 r = reflect(-v, n);
	vec3 lamp = normalize(vec3(0.0, 2.3, 0.35) - lpos);
	vec3 dash = normalize(vec3(0.0, 1.0, -0.6) - lpos);
	vec3 c = cabin_col * pow(max(dot(r, lamp), 0.0), 380.0) * 0.55;
	c += cabin_col * pow(max(dot(r, lamp), 0.0), 9.0) * 0.010;
	c += glow_col * pow(max(dot(r, dash), 0.0), 40.0) * 0.012;
	c += (day_col * 0.05 + cabin_col * 0.012) * f;
	float s = noise3(lpos * vec3(70.0, 9.0, 70.0));
	c += (day_col * 0.012 + cabin_col * 0.005) * smoothstep(0.80, 0.95, s) * (0.3 + f);
	ALBEDO = c;
	ALPHA = 1.0;
}
