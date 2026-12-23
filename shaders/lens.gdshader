shader_type spatial;
render_mode unshaded, cull_back;
#include "light.gdshaderinc"
// Lamp glass: takes the colour of whichever light it belongs to.
varying vec3 wpos;
varying vec3 wn;
varying float own;
void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wn = normalize(mat3(MODEL_MATRIX) * NORMAL);
	own = COLOR.b;
}
void fragment() {
	vec3 V = normalize(CAMERA_POSITION_WORLD - wpos);
	float core = pow(max(dot(normalize(wn), V), 0.0), 1.5);
	float to_lamp = 1.0 - smoothstep(0.20, 0.26, distance(wpos, lamp_pos));
	float to_em = 1.0 - smoothstep(0.16, 0.22, distance(wpos, emerg_pos));
	vec3 pip = mix(vec3(1.0, 0.45, 0.12), vec3(1.0, 0.12, 0.05), step(0.6, own)) * glow_col.r;
	vec3 c = pip * (0.25 + 1.1 * core);
	c = mix(c, lamp_col * (0.7 + 9.0 * core), to_lamp);
	c = mix(c, vec3(0.05, 0.004, 0.003) + emerg_col * (0.6 + 5.0 * core), to_em);
	ALBEDO = finish(c, FRAGCOORD.xy);
}
