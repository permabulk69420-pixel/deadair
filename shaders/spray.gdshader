shader_type spatial;
render_mode unshaded, cull_disabled, blend_add, depth_draw_never;
#include "light.gdshaderinc"
uniform float stretch = 1.0;
varying float life;
void vertex() {
	life = COLOR.a;
}
void fragment() {
	vec2 p = (UV - 0.5) * 2.0;
	float d = 1.0 - smoothstep(0.1, 1.0, length(p));
	vec3 l = lamp_col * 0.05 + emerg_col * 0.04 + glow_col * 0.03;
	ALBEDO = l * d * life;
	ALPHA = d * life;
}
