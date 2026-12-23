shader_type spatial;
render_mode unshaded, cull_disabled, blend_add, depth_draw_never;
#include "light.gdshaderinc"
varying float life;
varying float near_lamp;
void vertex() {
	life = COLOR.a;
	vec3 w = MODEL_MATRIX[3].xyz;
	vec3 d = lamp_pos - w;
	near_lamp = 0.25 / (0.25 + dot(d, d));
	mat4 bb = mat4(normalize(INV_VIEW_MATRIX[0]), normalize(INV_VIEW_MATRIX[1]), normalize(INV_VIEW_MATRIX[2]), MODEL_MATRIX[3]);
	MODELVIEW_MATRIX = VIEW_MATRIX * bb;
}
void fragment() {
	float d = 1.0 - smoothstep(0.0, 1.0, length((UV - 0.5) * 2.0));
	ALBEDO = lamp_col * near_lamp * d * life * 0.55;
	ALPHA = d * life;
}
