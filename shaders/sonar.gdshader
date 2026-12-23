shader_type spatial;
render_mode unshaded, cull_back;
#include "cabin.gdshaderinc"
// The one screen: a picture of what's ahead, drawn by the last ping. You're at the bottom, looking up the glass.
uniform sampler2D echoes : filter_linear, repeat_disable;   // r strength, g kind; polar: x bearing, y range
uniform float age = 99.0;
uniform float power = 1.0;
uniform vec3 goal = vec3(0.0);        // bearing, range 0..1, shown 0/1

void fragment() {
	vec2 p = (UV - 0.5) * 2.0;
	float r = length(p);
	if (r > 1.0) {
		discard;
	}
	// you are at the bottom of the glass, ahead is up
	vec2 q = vec2(p.x, -p.y) + vec2(0.0, 0.62);
	float rr = length(q) / 1.55;
	float an = atan(q.x, q.y);
	float w = max(fwidth(rr), 0.002);
	float g = 0.0;
	for (int i = 1; i <= 4; i++) {
		g += 0.13 * (1.0 - smoothstep(w, w * 2.0, abs(rr - float(i) * 0.25)));
	}
	float fan = step(abs(an), 1.05);
	g *= fan;
	g += 0.10 * (1.0 - smoothstep(0.008, 0.02, abs(abs(an) - 1.05) * rr)) * step(rr, 1.0);
	vec3 c = vec3(0.05, 0.75, 0.62) * g * 1.5;
	if (fan > 0.5 && rr < 1.0) {
		vec4 e = texture(echoes, vec2(an / 2.1 + 0.5, rr));
		float swept = smoothstep(rr - 0.02, rr + 0.02, age * 0.55);
		float keep = exp(-max(age - rr / 0.55, 0.0) * 0.16);
		float grain = 0.75 + 0.5 * hash12(floor(UV * 220.0) + floor(TIME * 12.0));
		vec3 hue = mix(vec3(0.10, 1.0, 0.70), vec3(1.0, 0.62, 0.16), e.g);
		hue = mix(hue, vec3(0.95, 0.95, 1.0), smoothstep(0.75, 1.0, e.g));
		c += hue * e.r * swept * keep * grain * 2.6;
		c += vec3(0.2, 1.0, 0.8) * exp(-abs(rr - age * 0.55) * 42.0) * step(age * 0.55, 1.05) * 0.7;
	}
	if (goal.z > 0.5) {
		float gb = clamp(goal.x, -1.05, 1.05);
		vec2 gp = vec2(sin(gb), cos(gb)) * clamp(goal.y, 0.10, 1.0) * 1.55 - vec2(0.0, 0.62);
		gp *= min(1.0, 0.84 / max(length(gp), 0.001));
		float d = length(vec2(p.x, -p.y) - gp);
		float blink = 0.55 + 0.45 * sin(TIME * 5.0);
		c += vec3(1.0, 0.62, 0.10) * ((1.0 - smoothstep(0.018, 0.034, abs(d - 0.095))) + (1.0 - smoothstep(0.025, 0.045, d))) * blink * 2.6;
	}
	c *= power * (0.9 + 0.1 * sin(UV.y * 500.0));
	c += vec3(0.003, 0.010, 0.010);
	c *= 1.0 - 0.5 * smoothstep(0.85, 1.0, r);
	ALBEDO = finish(c, FRAGCOORD.xy);
}
