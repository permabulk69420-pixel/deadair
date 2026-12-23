shader_type spatial;
render_mode unshaded, cull_disabled, blend_add, depth_draw_never;
#include "sea.gdshaderinc"
// Specks in the water. A box of them follows you and wraps round, so they never run out.
uniform float box = 22.0;
varying vec3 wpos;
varying float seed;
varying float fade;
void vertex() {
	vec3 home = MODEL_MATRIX[3].xyz;
	seed = hash13(home * 17.0);
	vec3 cam = (INV_VIEW_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	vec3 drift = vec3(sin(TIME * 0.11 + seed * 40.0) * 0.5, -TIME * (0.05 + 0.06 * seed), cos(TIME * 0.09 + seed * 30.0) * 0.5);
	vec3 p = home + drift;
	p = cam + mod(p - cam + box * 0.5, box) - box * 0.5;
	fade = 1.0 - smoothstep(box * 0.32, box * 0.5, length(p - cam));
	fade *= smoothstep(1.15, 1.9, length(p - (sub_pos + vec3(0.0, 1.4, 0.0))));
	float size = mix(0.004, 0.014, seed * seed);
	vec3 r = INV_VIEW_MATRIX[0].xyz;
	vec3 u = INV_VIEW_MATRIX[1].xyz;
	wpos = p + (r * VERTEX.x + u * VERTEX.y) * size;
	VERTEX = (inverse(MODEL_MATRIX) * vec4(wpos, 1.0)).xyz;
}
void fragment() {
	float d = 1.0 - smoothstep(0.2, 1.0, length(UV - 0.5) * 2.0);
	vec3 l = water_col(wpos.y, vec3(0.0, 1.0, 0.0)) * 0.55;
	l += lamp_pow * (cone(lamp_l, wpos) + cone(lamp_r, wpos)) * vec3(0.9, 1.0, 0.95) * 0.16;
	l += other_col * other.w / (1.0 + dot(other.xyz - wpos, other.xyz - wpos) * 0.05) * 0.5;
	ALBEDO = l * d * fade;
	ALPHA = 1.0;
}
