// Light under water. Red goes first, then green; blue lasts. Everything outside the glass uses this.
global uniform vec3 sub_pos;
global uniform vec3 lamp_l;
global uniform vec3 lamp_r;
global uniform vec3 lamp_dir;
global uniform float lamp_pow;
global uniform float murk;          // 1 normal, higher = thicker water
global uniform vec4 pulse;          // xyz centre, w radius of the sonar ring (0 = none)
global uniform vec4 other;          // xyz, w strength: one roaming light that isn't yours
global uniform vec3 other_col;
global uniform vec4 dawn;           // xyz direction, w strength: light coming from somewhere it shouldn't

const vec3 SUN = vec3(0.24, 0.93, 0.27);
const vec3 SUN_K = vec3(0.034, 0.0220, 0.0195);
const vec3 AIR_K = vec3(0.052, 0.0275, 0.0235);

float hash12(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float hash13(vec3 p) {
	p = fract(p * 0.1031);
	p += dot(p, p.zyx + 31.32);
	return fract((p.x + p.y) * p.z);
}

float noise3(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(mix(hash13(i), hash13(i + vec3(1, 0, 0)), f.x), mix(hash13(i + vec3(0, 1, 0)), hash13(i + vec3(1, 1, 0)), f.x), f.y),
		mix(mix(hash13(i + vec3(0, 0, 1)), hash13(i + vec3(1, 0, 1)), f.x), mix(hash13(i + vec3(0, 1, 1)), hash13(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}

vec3 finish(vec3 c, vec2 frag) {
	c = c * (1.0 + c * 0.10) / (1.0 + c * 0.85);
	vec3 g = pow(max(c, vec3(0.0)), vec3(1.0 / 2.2));
	g += (hash12(frag) - 0.5) / 150.0;
	return pow(max(g, vec3(0.0)), vec3(2.2));
}

vec3 sun_at(float y) {
	return vec3(6.4, 5.2, 4.0) * exp(min(y, 0.0) * SUN_K);
}

// The colour of the water itself, looking along dir from height y.
vec3 water_col(float y, vec3 dir) {
	float up = dir.y * 0.5 + 0.5;
	float yy = min(y + (up - 0.62) * 34.0, 0.0);
	vec3 c = vec3(0.060, 0.560, 0.840) * exp(yy * vec3(0.052, 0.0330, 0.0255));
	// brighter toward the sun
	float s = max(dot(dir, SUN), 0.0);
	c += vec3(0.50, 0.95, 0.85) * pow(s, 6.0) * exp(min(y, 0.0) * 0.045);
	if (dawn.w > 0.001) {
		float k = max(dot(dir, dawn.xyz), 0.0);
		float low = exp(-max(dir.y + 0.06, 0.0) * 3.2);
		c += vec3(0.07, 0.30, 0.38) * dawn.w * (pow(k, 5.0) * 0.55 + pow(k, 28.0) * 1.1) * low;
	}
	return c + vec3(0.0006, 0.0016, 0.0026);
}

vec3 through_water(vec3 c, vec3 cam, vec3 p) {
	vec3 d = p - cam;
	float len = length(d);
	vec3 dir = d / max(len, 1e-3);
	// deep water is dark but clear
	float thick = murk * mix(0.62, 1.0, exp(min(cam.y, 0.0) * 0.02));
	vec3 t = exp(-len * AIR_K * thick);
	// and nothing at all past the edge of what we draw
	t *= 1.0 - smoothstep(66.0, 100.0, len);
	vec3 w = water_col(cam.y + dir.y * min(len, 30.0) * 0.4, dir);
	return c * t + w * (1.0 - t);
}

// One headlamp: a soft-edged cone with a hot middle.
float cone(vec3 from, vec3 p) {
	vec3 d = p - from;
	float l2 = dot(d, d);
	float l = sqrt(l2);
	float c = dot(d / l, lamp_dir);
	float spot = smoothstep(0.62, 0.95, c) * 0.62 + smoothstep(0.93, 0.996, c) * 0.9 + smoothstep(0.1, 0.85, c) * 0.06;
	return spot * 240.0 / (12.0 + l2 * 0.55);
}

struct Lit {
	vec3 diffuse;
	vec3 spec;
};

float gloss(vec3 n, vec3 v, vec3 l, float rough) {
	vec3 h = normalize(v + l);
	float a = max(rough * rough, 0.03);
	float nh = max(dot(n, h), 0.0);
	float d = nh * nh * (a * a - 1.0) + 1.0;
	return a * a / (3.1416 * d * d) * max(dot(n, l), 0.0) * 0.25;
}

Lit light_at(vec3 p, vec3 n, vec3 v, float ao, float rough, float caustic) {
	Lit o;
	vec3 sun = sun_at(p.y);
	float nl = max(dot(n, SUN), 0.0);
	float shallow = exp(min(p.y, 0.0) * 0.040);
	vec3 amb = (water_col(p.y, normalize(n + vec3(0.0, 0.35, 0.0))) * 0.85 + sun * 0.055);
	o.diffuse = sun * nl * (0.55 + caustic * 2.3 * shallow) * mix(0.55, 1.0, ao) + amb * ao;
	o.spec = sun * gloss(n, v, SUN, rough) * (0.4 + caustic * shallow);
	if (lamp_pow > 0.001) {
		// light travels out and back through the water, so distance costs red twice
		float dl = length(p - lamp_l);
		vec3 tint = exp(-dl * AIR_K * 0.75) * lamp_pow * vec3(1.12, 1.02, 0.86);
		vec3 ll = normalize(lamp_l - p);
		vec3 lr = normalize(lamp_r - p);
		float cl = cone(lamp_l, p);
		float cr = cone(lamp_r, p);
		o.diffuse += tint * (cl * max(dot(n, ll) * 0.9 + 0.1, 0.0) + cr * max(dot(n, lr) * 0.9 + 0.1, 0.0)) * mix(0.35, 1.0, ao);
		o.spec += tint * (cl * gloss(n, v, ll, rough) + cr * gloss(n, v, lr, rough));
	}
	if (other.w > 0.001) {
		vec3 d = other.xyz - p;
		float l2 = dot(d, d);
		vec3 l = d / sqrt(l2);
		float k = other.w / (1.0 + l2 * 0.05);
		o.diffuse += other_col * k * max(dot(n, l) * 0.8 + 0.2, 0.0) * ao;
		o.spec += other_col * k * gloss(n, v, l, rough);
	}
	return o;
}

// The sonar ring sweeping over things.
vec3 sonar_ring(vec3 p, vec3 n) {
	if (pulse.w <= 0.0) {
		return vec3(0.0);
	}
	float d = distance(p, pulse.xyz);
	float behind = pulse.w - d;
	float edge = exp(-abs(behind) * 1.6) + step(0.0, behind) * exp(-behind * 0.22) * 0.30;
	float lines = 0.55 + 0.45 * smoothstep(0.75, 1.0, fract(p.y * 0.5));
	return vec3(0.10, 0.85, 0.75) * edge * lines * exp(-pulse.w * 0.020) * 0.9;
}
