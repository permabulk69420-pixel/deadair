shader_type spatial;
render_mode unshaded, cull_disabled, depth_prepass_alpha;
#include "sea.gdshaderinc"
// Kelp and grass: bends with the swell, and leans away from you as you push through.

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform float bend = 1.0;
uniform float cut = 0.4;
varying vec3 wpos;
varying vec3 wn;
varying float up;

void vertex() {
	vec3 w = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec3 root = MODEL_MATRIX[3].xyz;
	up = COLOR.b;
	float t = TIME * 0.55 + root.x * 0.11 + root.z * 0.09;
	float k = up * up * bend;
	w.x += (sin(t + up * 3.0) * 1.1 + sin(t * 2.3 + up * 7.0) * 0.25) * k;
	w.z += (cos(t * 0.8 + up * 2.6) * 0.8 + sin(t * 1.9 + up * 6.0) * 0.2) * k;
	vec3 d = w - sub_pos;
	float l = length(d);
	w += normalize(d + vec3(0.001)) * max(0.0, 2.6 - l) * 0.75 * smoothstep(0.0, 0.1, up);
	wpos = w;
	wn = normalize(mat3(MODEL_MATRIX) * NORMAL);
	VERTEX = (inverse(MODEL_MATRIX) * vec4(w, 1.0)).xyz;
}

void fragment() {
	vec4 a = texture(albedo_tex, UV);
	if (a.a < cut) {
		discard;
	}
	vec3 cam = (INV_VIEW_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	vec3 v = normalize(cam - wpos);
	vec3 n = normalize(wn);
	n = dot(n, v) < 0.0 ? -n : n;
	Lit l = light_at(wpos, n, v, mix(0.45, 1.0, up), 0.55, 0.12);
	// sun coming through the leaf from behind
	float thru = pow(max(dot(-v, SUN) * 0.5 + 0.5, 0.0), 2.5);
	vec3 c = a.rgb * (l.diffuse + sun_at(wpos.y) * thru * vec3(1.10, 1.00, 0.22) * 1.3) + l.spec * 0.12;
	c += sonar_ring(wpos, n) * 0.5;
	ALBEDO = finish(through_water(c, cam, wpos), FRAGCOORD.xy);
}
