// Small vector maths shared by the control hand-off and the renderers.
#pragma once
#include "dsp.h"

namespace abyss {

struct V3 {
    float x = 0, y = 0, z = 0;
};
inline V3 operator+(V3 a, V3 b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
inline V3 operator-(V3 a, V3 b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
inline V3 operator*(V3 a, float s) { return {a.x * s, a.y * s, a.z * s}; }
inline float dot(V3 a, V3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
inline float length(V3 a) { return std::sqrt(dot(a, a)); }

// spec convention: yaw 0 = -Z, positive clockwise seen from above
inline V3 cyl(float yaw_deg, float r, float y) {
    float a = yaw_deg * PI / 180.f;
    return {r * std::sin(a), y, -r * std::cos(a)};
}

} // namespace abyss
