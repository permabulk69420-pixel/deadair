shader_type spatial;
render_mode unshaded, cull_disabled, blend_mix, depth_draw_never;
#include "light.gdshaderinc"
uniform float agitation = 0.2;
uniform float fade = 1.0;
varying vec3 wpos;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

vec3 waves(vec2 p, float t) {
	vec3 n = vec3(0.0, 1.0, 0.0);
	float a = 0.35 + agitation;
	for (int i = 0; i < 6; i++) {
		float f = 5.0 + float(i) * 6.3;
		float th = float(i) * 2.4 + 0.7;
		vec2 d = vec2(cos(th), sin(th));
		float w = cos(dot(p, d) * f + t * (1.1 + float(i) * 0.45) + float(i));
		n.xz -= d * w * 0.045 * a;
	}
	return normalize(n);
}

void fragment() {
	vec3 V = normalize(CAMERA_POSITION_WORLD - wpos);
	vec3 n = waves(wpos.xz, TIME);
	if (!FRONT_FACING) {
		n = -n;
	}
	float f = 0.03 + 0.97 * pow(1.0 - max(dot(n, V), 0.0), 5.0);
	vec3 R = reflect(-V, n);
	vec3 c = vec3(0.0);
	vec3 l0 = normalize(lamp_pos - wpos);
	vec3 l1 = normalize(emerg_pos - wpos);
	vec3 l2 = normalize(glow_pos - wpos);
	c += lamp_col * (pow(max(dot(R, l0), 0.0), 220.0) * 3.0 + pow(max(dot(R, l0), 0.0), 14.0) * 0.10);
	c += emerg_col * (pow(max(dot(R, l1), 0.0), 160.0) * 2.0 + pow(max(dot(R, l1), 0.0), 10.0) * 0.10);
	c += glow_col * (pow(max(dot(R, l2), 0.0), 60.0) * 0.6 + pow(max(dot(R, l2), 0.0), 8.0) * 0.08);
	vec3 murk = vec3(0.020, 0.030, 0.024) * (lamp_col * 0.45 + emerg_col * 0.35 + glow_col * 0.20);
	// the room, roughly, lying on the surface
	murk += (vec3(0.055, 0.060, 0.045) * lamp_col + vec3(0.06, 0.004, 0.003) * emerg_col + vec3(0.02, 0.022, 0.016) * glow_col) * f * smoothstep(-0.1, 0.9, R.y);
	ALBEDO = finish(murk + c * (0.25 + f * 2.0), FRAGCOORD.xy);
	ALPHA = clamp(0.72 + f * 0.3, 0.0, 0.97) * fade;
}
