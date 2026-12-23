shader_type spatial;
render_mode unshaded, cull_disabled, blend_add, depth_draw_never;
#include "sea.gdshaderinc"
// The headlamps' own glow in the water.
varying vec3 wpos;
varying float along;
void vertex() {
	along = UV.y;
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}
void fragment() {
	vec3 v = normalize(VIEW);
	float rim = pow(abs(dot(normalize(NORMAL), v)), 1.8);
	float a = rim * exp(-along * 3.4) * smoothstep(0.0, 0.05, along) * (1.0 - smoothstep(0.75, 1.0, along));
	a *= 0.75 + 0.5 * noise3(wpos * 0.9 + vec3(0.0, TIME * 0.12, 0.0));
	// in bright water you don't see them
	float dark = 1.0 - exp(min(wpos.y, 0.0) * 0.016);
	// looking straight down the beam there is no edge to see
	a *= smoothstep(0.02, 0.30, 1.0 - abs(dot(v, normalize(mat3(VIEW_MATRIX) * lamp_dir))));
	ALBEDO = vec3(0.30, 0.46, 0.46) * a * lamp_pow * (0.04 + 0.30 * dark);
	ALPHA = 1.0;
}
