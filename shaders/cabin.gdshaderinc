// Inside the glass. Three lights: the cabin lamp, the instruments, and the sea coming in.
#include "sea.gdshaderinc"
global uniform vec3 cabin_col;
global uniform vec3 glow_col;
global uniform vec3 day_col;
global uniform mat4 sub_inv;        // world -> sub

float cgloss(vec3 n, vec3 v, vec3 l, float rough) {
	return gloss(n, v, l, rough);
}
