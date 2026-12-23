// The room has three lights and they are baked separately: R lamp, G emergency, B instruments.
// The colours below are driven every frame, so flicker and power cuts cost nothing.
global uniform vec3 lamp_col;
global uniform vec3 emerg_col;
global uniform vec3 glow_col;
global uniform vec3 lamp_pos;
global uniform vec3 emerg_pos;
global uniform vec3 glow_pos;
global uniform float water_y;

float hash12(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

// Filmic shoulder, then a grain of dither: near-black gradients band badly in a headset.
vec3 finish(vec3 c, vec2 frag) {
	c = c * (1.0 + c * 0.12) / (1.0 + c);
	vec3 g = pow(max(c, vec3(0.0)), vec3(1.0 / 2.2));
	g += (hash12(frag) - 0.5) / 160.0;
	return pow(max(g, vec3(0.0)), vec3(2.2));
}

float spec_lobe(vec3 n, vec3 v, vec3 l, float rough) {
	vec3 h = normalize(v + l);
	float a = max(rough * rough, 0.02);
	float nh = max(dot(n, h), 0.0);
	float d = nh * nh * (a * a - 1.0) + 1.0;
	return a * a / (3.1416 * d * d) * max(dot(n, l), 0.0) * 0.25;
}
