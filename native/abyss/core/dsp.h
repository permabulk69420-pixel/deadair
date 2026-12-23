// Small real-time-safe DSP primitives. No allocation after construction.
#pragma once
#include <cmath>
#include <cstdint>
#include <cstring>
#if defined(__SSE__) || defined(_M_X64)
#include <xmmintrin.h>
#endif

namespace abyss {

constexpr float PI = 3.14159265358979f;
constexpr float TAU = 6.28318530717959f;
constexpr int BLOCK = 64;       // control block
constexpr float SOUND_C = 343.0f;

inline float db(float d) { return std::pow(10.0f, d * 0.05f); }
inline float clampf(float x, float a, float b) { return x < a ? a : (x > b ? b : x); }
inline float lerpf(float a, float b, float t) { return a + (b - a) * t; }
inline float smooth01(float t) { t = clampf(t, 0.f, 1.f); return t * t * (3.f - 2.f * t); }
// NaN/Inf test that survives -ffast-math
inline bool finitef(float x) {
    uint32_t u; std::memcpy(&u, &x, 4);
    return (u & 0x7f800000u) != 0x7f800000u;
}
inline float guard(float x, float fallback = 0.f) { return finitef(x) ? x : fallback; }

// Linear up to t, then bends smoothly towards c.
inline float knee(float x, float t, float c) {
    float a = std::fabs(x);
    if (a <= t) return x;
    float y = t + (c - t) * std::tanh((a - t) / (c - t));
    return x < 0 ? -y : y;
}

// Flush-to-zero for the duration of an audio callback.
struct DenormalGuard {
#if defined(__SSE__) || defined(_M_X64)
    unsigned int old;
    DenormalGuard() : old(_mm_getcsr()) { _mm_setcsr(old | 0x8040); }
    ~DenormalGuard() { _mm_setcsr(old); }
#elif defined(__aarch64__)
    uint64_t old;
    DenormalGuard() {
        __asm__ __volatile__("mrs %0, fpcr" : "=r"(old));
        uint64_t v = old | (1ull << 24);
        __asm__ __volatile__("msr fpcr, %0" : : "r"(v));
    }
    ~DenormalGuard() { __asm__ __volatile__("msr fpcr, %0" : : "r"(old)); }
#endif
};

struct Rng {
    uint32_t s = 0x9e3779b9u;
    void seed(uint32_t v) { s = v ? v : 1u; next(); next(); }
    inline uint32_t next() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return s; }
    inline float uni() { return (next() >> 8) * (1.0f / 16777216.0f); }          // [0,1)
    inline float bi() { return uni() * 2.f - 1.f; }                              // [-1,1)
    inline float range(float a, float b) { return a + (b - a) * uni(); }
};

// Fast sine of a phase in cycles.
struct SineTable {
    static constexpr int N = 4096;
    float t[N + 1];
    SineTable() { for (int i = 0; i <= N; i++) t[i] = (float)std::sin(2.0 * 3.141592653589793 * i / N); }
    static const SineTable &get() { static const SineTable s; return s; }
};
inline float sinc1(float cycles) {
    const SineTable &s = SineTable::get();
    // floor by hand: std::floor is slow on baseline x86
    float w = (float)(int)cycles;
    float f = cycles - w;
    if (f < 0.f) f += 1.f;
    f *= SineTable::N;
    int i = (int)f;
    if (i >= SineTable::N) i = SineTable::N - 1;
    return s.t[i] + (s.t[i + 1] - s.t[i]) * (f - i);
}

struct OnePole {
    float a = 1.f, z = 0.f;
    void set(float hz, float fs) { a = 1.f - std::exp(-TAU * clampf(hz, 0.01f, fs * 0.49f) / fs); }
    inline float lp(float x) { z += a * (x - z); return z; }
    inline float hp(float x) { z += a * (x - z); return x - z; }
    void reset() { z = 0.f; }
};

// Zavalishin / Simper state variable filter: stable under audio-rate modulation.
struct Svf {
    float a1 = 0, a2 = 0, a3 = 0, k = 1, ic1 = 0, ic2 = 0;
    void set(float hz, float q, float fs) {
        float g = std::tan(PI * clampf(hz, 5.f, fs * 0.45f) / fs);
        k = 1.f / clampf(q, 0.3f, 200.f);
        a1 = 1.f / (1.f + g * (g + k));
        a2 = g * a1;
        a3 = g * a2;
    }
    inline void tick(float x, float &v1, float &v2) {
        float v3 = x - ic2;
        v1 = a1 * ic1 + a2 * v3;
        v2 = ic2 + a2 * ic1 + a3 * v3;
        ic1 = 2.f * v1 - ic1;
        ic2 = 2.f * v2 - ic2;
    }
    inline float lp(float x) { float v1, v2; tick(x, v1, v2); return v2; }
    inline float bp(float x) { float v1, v2; tick(x, v1, v2); return k * v1; }   // unity peak
    inline float hp(float x) { float v1, v2; tick(x, v1, v2); return x - k * v1 - v2; }
    void reset() { ic1 = ic2 = 0.f; }
};

struct DcBlock {
    float x1 = 0, y1 = 0, r = 0.999f;
    void set(float hz, float fs) { r = std::exp(-TAU * hz / fs); }
    inline float tick(float x) { float y = x - x1 + r * y1; x1 = x; y1 = y; return y; }
    void reset() { x1 = y1 = 0.f; }
};

// Power-of-two delay line over externally sized storage.
template <int N>
struct Delay {
    static_assert((N & (N - 1)) == 0, "power of two");
    float buf[N] = {0};
    int w = 0;
    inline void write(float x) { w = (w + 1) & (N - 1); buf[w] = x; }
    inline float tap(int d) const { return buf[(w - d) & (N - 1)]; }
    inline float read(float d) const {
        int i = (int)d;
        float f = d - i;
        float a = buf[(w - i) & (N - 1)];
        float b = buf[(w - i - 1) & (N - 1)];
        return a + (b - a) * f;
    }
    void reset() { std::memset(buf, 0, sizeof(buf)); }
};

// Slow smooth random signal in [-1,1]: cubic interpolation between random points.
struct Wander {
    float p0 = 0, p1 = 0, p2 = 0, p3 = 0, ph = 0, rate = 1;
    void init(Rng &r, float hz) { rate = hz; p0 = r.bi(); p1 = r.bi(); p2 = r.bi(); p3 = r.bi(); ph = r.uni(); }
    inline float tick(Rng &r, float dt) {
        ph += rate * dt;
        while (ph >= 1.f) { ph -= 1.f; p0 = p1; p1 = p2; p2 = p3; p3 = r.bi(); }
        float a = -0.5f * p0 + 1.5f * p1 - 1.5f * p2 + 0.5f * p3;
        float b = p0 - 2.5f * p1 + 2.f * p2 - 0.5f * p3;
        float c = -0.5f * p0 + 0.5f * p2;
        return ((a * ph + b) * ph + c) * ph + p1;
    }
};

// Block-rate exponential smoother.
struct Smooth {
    float v = 0, t = 0;
    void snap(float x) { v = t = x; }
    // tau seconds, dt seconds per step
    inline float step(float dt, float tau) { v += (t - v) * (1.f - std::exp(-dt / tau)); if (std::fabs(t - v) < 1e-6f) v = t; return v; }
};

} // namespace abyss
