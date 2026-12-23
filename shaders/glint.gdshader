shader_type spatial;
render_mode unshaded, blend_add, cull_disabled, depth_draw_never, shadows_disabled;
// A small catch of light on the thing you came for, so it can be found.
uniform float show = 0.0;
varying float fade;
void vertex() {
	vec3 at = MODEL_MATRIX[3].xyz;
	vec3 cam = INV_VIEW_MATRIX[3].xyz;
	float d = distance(at, cam);
	float size = clamp(d * 0.075, 0.16, 0.9);
	fade = show * smoothstep(20.0, 14.0, d) * smoothstep(0.9, 2.2, d);
	vec3 to = normalize(cam - at);
	vec3 r = normalize(cross(vec3(0.0, 1.0, 0.0), to));
	vec3 u = cross(to, r);
	// a little toward you, so the thing itself doesn't hide it
	vec3 p = at + to * 0.30 + (r * VERTEX.x + u * VERTEX.y) * size;
	VERTEX = (inverse(MODEL_MATRIX) * vec4(p, 1.0)).xyz;
}
void fragment() {
	vec2 p = UV * 2.0 - 1.0;
	float beat = pow(0.5 + 0.5 * sin(TIME * 2.6), 3.0);
	float r = length(p);
	float star = max(1.0 - abs(p.x) * 14.0 - abs(p.y) * 1.3, 0.0) + max(1.0 - abs(p.y) * 14.0 - abs(p.x) * 1.3, 0.0);
	float ring = 1.0 - smoothstep(0.02, 0.07, abs(r - mix(0.25, 0.85, fract(TIME * 0.414))));
	float g = exp(-r * r * 9.0) * 0.35 + star * 0.8 * beat + ring * 0.30 * (1.0 - fract(TIME * 0.414));
	ALBEDO = vec3(1.0, 0.86, 0.55) * g * fade * step(r, 1.0);
}
