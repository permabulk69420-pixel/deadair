shader_type spatial;
render_mode unshaded, cull_back;
#include "light.gdshaderinc"
// Strip chart. Your trace in blue-black, its trace in rust. Pitch is height; now is the right edge.

uniform sampler2D history : filter_nearest, repeat_enable;   // row 0 you, row 1 it: r pitch, g ink, b roughness
uniform float head = 0.0;          // newest column, fractional
uniform float columns = 512.0;
uniform float cols_shown = 480.0;
uniform float scroll = 0.0;        // seconds of paper fed
uniform float backlight = 1.0;
const vec2 SIZE = vec2(0.62, 0.42);

float seg(vec2 p, vec2 a, vec2 b) {
	vec2 pa = p - a;
	vec2 ba = b - a;
	float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-9), 0.0, 1.0);
	return length(pa - ba * h);
}

float trace(vec2 uv, float row, float width) {
	vec2 p = uv * SIZE;
	float age = (1.0 - uv.x) * cols_shown;
	float c = floor(head - age);
	float frac_head = head - floor(head);
	float best = 0.0;
	for (int i = -3; i <= 3; i++) {
		float c0 = c + float(i);
		if (c0 + 1.0 > floor(head) || c0 < 0.0) {
			continue;
		}
		vec4 s0 = texelFetch(history, ivec2(int(mod(c0, columns)), int(row)), 0);
		vec4 s1 = texelFetch(history, ivec2(int(mod(c0 + 1.0, columns)), int(row)), 0);
		float ink = min(s0.g, s1.g);
		if (ink < 0.02) {
			continue;
		}
		float x0 = (1.0 - (head - c0) / cols_shown) * SIZE.x;
		float x1 = (1.0 - (head - c0 - 1.0) / cols_shown) * SIZE.x;
		float d = seg(p, vec2(x0, s0.r * SIZE.y), vec2(x1, s1.r * SIZE.y));
		float w = width * (0.75 + 0.7 * ink) * (1.0 + s0.b * 0.9);
		float aa = max(fwidth(uv.x) * SIZE.x, 0.0004);
		best = max(best, (1.0 - smoothstep(w - aa, w + aa, d)) * (0.35 + 0.65 * ink));
		// ink wicking into damp paper
		best = max(best, 0.16 * ink * (1.0 - smoothstep(0.0, w * 4.5, d)));
	}
	return best;
}

float rule(float x, float w) {
	float aa = max(fwidth(x), 1e-5);
	return 1.0 - smoothstep(w, w + aa, abs(x));
}

void fragment() {
	vec2 uv = vec2(UV.x, UV.y);
	vec2 q = vec2(uv.x * SIZE.x + scroll * SIZE.x * 40.0 / cols_shown, uv.y * SIZE.y);
	float fibre = hash12(floor(q * 1700.0)) * 0.05 + hash12(floor(q * vec2(260.0, 900.0))) * 0.05;
	float blot = sin(q.x * 9.0 + sin(q.y * 23.0)) * sin(q.y * 14.0 + sin(q.x * 5.0)) * 0.035;
	vec3 paper = vec3(0.80, 0.74, 0.60) * (0.93 + fibre + blot);
	// printed rules: five numbered pitch lines and a tick every second
	float v = uv.y * 4.0;
	float major = rule((fract(v + 0.5) - 0.5) * 0.25 * SIZE.y, 0.0007);
	float minor = rule((fract(uv.y * 20.0 + 0.5) - 0.5) * 0.05 * SIZE.y, 0.0003);
	float sec = SIZE.x * 40.0 / cols_shown;
	float tick = rule((fract(q.x / sec + 0.5) - 0.5) * sec, 0.0003);
	float five = rule((fract(q.x / (sec * 5.0) + 0.5) - 0.5) * sec * 5.0, 0.0006);
	paper = mix(paper, vec3(0.42, 0.55, 0.42), clamp(major * 0.55 + minor * 0.18 + tick * 0.16 + five * 0.35, 0.0, 0.7));
	// sprocket holes
	vec2 sp = vec2((fract(q.x / 0.0155 + 0.5) - 0.5) * 0.0155, min(uv.y, 1.0 - uv.y) * SIZE.y - 0.007);
	float hole = 1.0 - smoothstep(0.0022, 0.0028, length(sp));
	float you = trace(uv, 0.0, 0.0011);
	float it = trace(uv, 1.0, 0.0015);
	paper = mix(paper, vec3(0.42, 0.07, 0.03), clamp(it, 0.0, 0.95));
	paper = mix(paper, vec3(0.03, 0.05, 0.16), clamp(you, 0.0, 0.95));
	paper *= 1.0 - 0.9 * hole;
	// fed under a roller at each side
	float curl = smoothstep(0.0, 0.05, uv.x) * smoothstep(0.0, 0.012, 1.0 - uv.x);
	float lit = 0.35 + 0.65 * smoothstep(1.15, 0.0, distance(uv, vec2(0.62, 1.02)));
	vec3 light = glow_col * (0.10 + 0.95 * lit * backlight) + lamp_col * 0.045 + emerg_col * 0.03;
	ALBEDO = finish(paper * light * (0.35 + 0.65 * curl), FRAGCOORD.xy);
}
