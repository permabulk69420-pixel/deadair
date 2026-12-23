shader_type spatial;
render_mode unshaded, cull_back;
#include "light.gdshaderinc"
// Passive sonar: it only shows what makes a noise. Up is the front of the room.

const int N = 24;
uniform vec4 echo[24];            // bearing, radius 0..1, brightness, smear
uniform float dish = 0.0;         // where it's pointing, radians clockwise
uniform float power = 1.0;
uniform float hiss = 0.0;

void fragment() {
	vec2 p = (UV - 0.5) * 2.0;
	float r = length(p);
	if (r > 1.0) {
		discard;
	}
	float ang = atan(p.x, p.y);
	float aa = max(fwidth(r), 0.002);
	float g = 0.0;
	for (int i = 1; i <= 4; i++) {
		g += 0.10 * (1.0 - smoothstep(0.004, 0.004 + aa, abs(r - float(i) * 0.235)));
	}
	float spoke = abs(fract(ang / 0.5236 + 0.5) - 0.5) * 0.5236 * r;
	g += 0.07 * (1.0 - smoothstep(0.003, 0.003 + aa, spoke)) * step(0.08, r);
	float da = abs(mod(ang - dish + 9.42477, 6.28318) - 3.14159);
	float beam = exp(-pow(da / 0.42, 2.0));
	g += beam * 0.10 * (1.0 - r * 0.45);
	g += 0.55 * (1.0 - smoothstep(0.005, 0.005 + aa * 1.5, da * r)) * step(da, 1.0) * step(r, 0.95);
	float n = hash12(floor(p * 90.0) + floor(TIME * 13.0));
	g += pow(n, 14.0) * (0.10 + hiss * 0.7) * (0.3 + beam);
	float e = 0.0;
	for (int i = 0; i < N; i++) {
		if (echo[i].z <= 0.003) {
			continue;
		}
		vec2 c = vec2(sin(echo[i].x), cos(echo[i].x)) * echo[i].y;
		float d = length(p - c);
		float w = 0.030 + echo[i].w;
		e += echo[i].z * exp(-d * d / (w * w));
	}
	g += e;
	float scan = 0.88 + 0.12 * sin(UV.y * 620.0);
	vec3 green = mix(vec3(0.05, 0.95, 0.42), vec3(0.75, 1.0, 0.85), clamp(g - 0.8, 0.0, 1.0));
	vec3 c = green * g * scan * power * 1.5;
	c += vec3(0.004, 0.012, 0.009) * (0.4 + power);
	// glass
	vec3 V = normalize(VIEW);
	float f = pow(1.0 - max(dot(normalize(NORMAL), V), 0.0), 4.0);
	c += (lamp_col * 0.02 + emerg_col * 0.02) * (0.15 + f);
	c *= 1.0 - 0.55 * smoothstep(0.82, 1.0, r);
	ALBEDO = finish(c, FRAGCOORD.xy);
}
