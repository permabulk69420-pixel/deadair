shader_type spatial;
render_mode unshaded, cull_disabled, depth_draw_never, fog_disabled;
#include "sea.gdshaderinc"
// What you see when there's nothing there.
varying vec3 dir;
void vertex() {
	dir = VERTEX;
}
void fragment() {
	vec3 cam = (INV_VIEW_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	vec3 d = normalize(dir);
	vec3 c = water_col(cam.y + d.y * 12.0, d);
	// slow shafts of light, only where there's sun to make them
	float sh = exp(min(cam.y, 0.0) * 0.045);
	if (sh > 0.02 && d.y > 0.05) {
		vec2 q = d.xz / (abs(d.y) + 0.55);
		float a = noise3(vec3(q * 5.0 + sub_pos.xz * 0.02, TIME * 0.10));
		float b = noise3(vec3(q * 11.0 + sub_pos.xz * 0.03, TIME * 0.16 + 5.0));
		float ray = smoothstep(0.45, 0.95, a * 0.65 + b * 0.45);
		c += vec3(0.22, 0.62, 0.58) * ray * sh * smoothstep(0.05, 0.75, d.y);
	}
	ALBEDO = finish(c, FRAGCOORD.xy);
}
