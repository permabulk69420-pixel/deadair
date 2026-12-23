// Inside the glass. Three lights: the cabin lamp, the instruments, and the sea coming in.
#include "sea.gdshaderinc"
global uniform vec3 cabin_col;
global uniform vec3 glow_col;
global uniform vec3 day_col;
global uniform mat4 sub_inv;        // world -> sub

// Somebody else's light, coming in through the glass.
vec3 stranger(vec3 p, vec3 n, vec3 v, float rough, vec3 base, float metal) {
	if (other.w <= 0.001) {
		return vec3(0.0);
	}
	vec3 d = (sub_inv * vec4(other.xyz, 1.0)).xyz - p;
	float l2 = dot(d, d);
	vec3 l = d / sqrt(l2);
	float k = other.w / (1.0 + l2 * 0.05);
	// the back of the sphere is steel: only what faces the window catches it
	k *= smoothstep(-0.35, 0.45, -l.z);
	return other_col * k * (base * (1.0 - metal * 0.6) * max(dot(n, l) * 0.8 + 0.12, 0.0) + mix(0.05, 0.6, metal) * gloss(n, v, l, rough) * 3.0);
}

float cgloss(vec3 n, vec3 v, vec3 l, float rough) {
	return gloss(n, v, l, rough);
}
