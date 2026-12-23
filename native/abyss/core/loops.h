// Continuous machinery and water. Each is synthesised, never sampled, and keeps
// wandering so it does not repeat.
#pragma once
#include "spatial.h"

namespace abyss {

struct Bubble {
    float t = 1, dec = 0.02f, f = 500, rise = 10, amp = 0, ph = 0, delay = 0;
    void start(float freq, float decay, float a, float rs) { t = 0; f = freq; dec = decay; amp = a; rise = rs; ph = 0; }
    inline float tick(float inv) {
        if (t > dec * 6.f) return 0.f;
        float env = std::exp(-t / dec) * smooth01(t / 0.003f) * smooth01((dec * 6.f - t) / dec);
        ph += f * (1.f + rise * t) * inv; ph -= std::floor(ph);
        t += inv;
        return sinc1(ph) * env * amp;
    }
};

struct Loops {
    float fs = 48000.f;
    Rng rng;
    float lvl[LOOP_COUNT] = {0}, prm[LOOP_COUNT] = {0};
    Spatializer sp[LOOP_COUNT];
    Spatializer wsp[3];
    Wander w[24];
    Svf f[24];
    OnePole op[12];
    float ph[24] = {0};
    Bubble bub[16];
    float next[16] = {0};
    float env[16] = {0}, envt[16] = {0};
    Mode scr[7];
    float scr_amp[7];
    float scr_f[7] = {118, 173, 262, 391, 557, 830, 1290};
    float scr_pulse = 0.f;

    void init(float sr, uint32_t seed) {
        fs = sr; rng.seed(seed);
        const float wr[24] = {0.13f, 0.09f, 7.f, 3.f, 0.8f, 11.f, 5.f, 0.6f, 9.f, 0.4f, 6.f, 0.7f, 13.f, 0.5f, 0.3f, 2.f, 1.7f, 0.21f, 4.f, 23.f, 0.35f, 1.1f, 8.f, 0.17f};
        for (int i = 0; i < 24; i++) w[i].init(rng, wr[i]);
        op[0].set(160.f, fs); op[1].set(160.f, fs); op[2].set(700.f, fs); op[3].set(700.f, fs);
        op[4].set(30.f, fs); op[5].set(30.f, fs);
        for (int k = 0; k < 7; k++) { scr[k].set(scr_f[k], 0.45f - 0.04f * k, fs); scr[k].re = scr[k].im = 0.f; scr_amp[k] = 1.f - 0.1f * k; }
    }

    static inline void adv(float &p, float hz, float inv) { p += hz * inv; p -= std::floor(p); }

    // diffuse bed: stereo, not positional
    void room_tone(const LoopCtl &c, float power, float *l, float *r, int n) {
        float &g = lvl[LOOP_ROOM_TONE];
        float tgt = c.level * db(mix::LOOP_DB[LOOP_ROOM_TONE]);
        if (tgt < 1e-5f && g < 1e-5f) { g = 0; return; }
        float inv = 1.f / fs, dt = n * inv;
        float sw = 1.f + 0.18f * w[0].tick(rng, dt), sw2 = 1.f + 0.25f * w[1].tick(rng, dt);
        float hum = smooth01(power * 3.f);
        for (int i = 0; i < n; i++) {
            g += (tgt - g) * 0.002f;
            float wl = rng.bi(), wr = rng.bi();
            float al = op[0].lp(wl), ar = op[1].lp(wr);
            float bl = op[2].lp(wl), br = op[3].lp(wr);
            adv(ph[0], 50.f, inv);
            float h = (0.5f * sinc1(2 * ph[0]) + 0.3f * sinc1(3 * ph[0]) + 0.22f * sinc1(4 * ph[0] + 0.2f) + 0.08f * sinc1(6 * ph[0])) * 0.0035f * hum;
            float ol = (al - op[4].lp(al)) * 0.040f * sw + (bl - al) * 0.0042f * sw2 + h;
            float orr = (ar - op[5].lp(ar)) * 0.040f * sw2 + (br - ar) * 0.0042f * sw + h * 0.9f;
            l[i] += ol * g; r[i] += orr * g;
        }
    }

    // mono generator for a positional loop; returns false if silent
    bool gen(int kind, const LoopCtl &c, float power, float flood, float *out, int n) {
        float tgt = c.level * db(mix::LOOP_DB[kind]);
        float &g = lvl[kind];
        float &p = prm[kind];
        if (tgt < 1e-5f && g < 1e-4f) { g = 0.f; p = c.param; return false; }
        float inv = 1.f / fs, dt = n * inv;
        float param = p;
        p += (clampf(c.param, 0.f, 1.f) - p) * (1.f - std::exp(-dt / 0.06f));
        float dp = (p - param) / n;
        switch (kind) {
            case LOOP_LAMP_BUZZ: {
                float fl = 1.f + 0.25f * w[2].tick(rng, dt) + 0.15f * w[3].tick(rng, dt);
                float pw = smooth01(power * 4.f);
                f[0].set(2300.f, 2.f, fs);
                for (int i = 0; i < n; i++) {
                    adv(ph[1], 100.f, inv);
                    float s = sinc1(ph[1]) * 0.25f + sinc1(2 * ph[1] + .1f) * 0.35f + sinc1(3 * ph[1] + .4f) * 0.3f +
                              sinc1(5 * ph[1] + .2f) * 0.18f + sinc1(7 * ph[1]) * 0.12f + sinc1(11 * ph[1]) * 0.08f;
                    float edge = std::max(0.f, sinc1(2.f * ph[1])); edge = edge * edge * edge * edge;
                    float crack = rng.uni() < 1.5f * inv ? rng.bi() * 6.f : 0.f;
                    out[i] = (s * 0.010f + f[0].bp(rng.bi() * edge + crack) * 0.012f) * fl * pw;
                }
            } break;
            case LOOP_RECORDER: {
                float wow = 1.f + 0.006f * w[4].tick(rng, dt);
                float sc = w[5].tick(rng, dt);
                f[1].set(3400.f, 0.8f, fs); f[2].set(1150.f + 300.f * w[6].tick(rng, dt), 3.f, fs);
                for (int i = 0; i < n; i++) {
                    adv(ph[2], 93.f * wow, inv); adv(ph[3], 6.3f * wow, inv);
                    float motor = sinc1(2 * ph[2]) * 0.3f + sinc1(3 * ph[2]) * 0.45f + sinc1(7 * ph[2]) * 0.12f + sinc1(13 * ph[2]) * 0.05f;
                    float tick = std::max(0.f, sinc1(ph[3])); tick = std::pow(tick, 40.f);
                    float x = rng.bi();
                    float paper = f[1].bp(x) * (0.35f + 0.25f * sc);
                    float pen = f[2].bp(x) * std::max(0.f, sc) * 0.3f;
                    out[i] = motor * 0.0055f + paper * 0.010f + pen * 0.012f + tick * x * 0.035f;
                }
            } break;
            case LOOP_DYNAMO: {
                float grit = w[7].tick(rng, dt);
                for (int i = 0; i < n; i++) {
                    float sp_ = param; param += dp;
                    float fr = 55.f + 640.f * sp_ * (0.6f + 0.4f * sp_);
                    adv(ph[4], fr * (1.f + 0.004f * grit), inv);
                    adv(ph[5], 3.f + 17.f * sp_, inv);
                    float amp = smooth01(sp_ * 4.f) * (0.25f + 0.75f * sp_);
                    float rip = 1.f + 0.22f * sinc1(ph[5]);
                    float s = sinc1(ph[4]) * 0.5f + sinc1(2 * ph[4]) * 0.28f + sinc1(3.01f * ph[4]) * 0.14f + sinc1(5 * ph[4]) * 0.06f;
                    float x = rng.bi();
                    if ((i & 15) == 0) f[3].set(300.f + 2200.f * sp_, 1.4f, fs);
                    float brush = f[3].bp(x) * (0.5f + 0.5f * std::max(0.f, sinc1(ph[5] * 1.f)));
                    float gear = std::pow(std::max(0.f, sinc1(ph[5] * 1.f + 0.3f)), 30.f) * x;
                    out[i] = (s * 0.055f * rip + brush * 0.06f + gear * 0.09f) * amp;
                }
            } break;
            case LOOP_LEAK_A:
            case LOOP_LEAK_B: {
                int k = kind - LOOP_LEAK_A;
                float a = w[8 + k * 2].tick(rng, dt), b = w[9 + k * 2].tick(rng, dt);
                f[4 + k].set((k ? 3300.f : 4100.f) * (1.f + 0.18f * a), 0.9f, fs);
                f[6 + k].set((k ? 880.f : 1150.f) * (1.f + 0.3f * b), 5.f, fs);
                next[k] -= dt;
                if (next[k] <= 0.f) {
                    next[k] = rng.range(0.03f, 0.22f);
                    envt[k] = rng.uni() < 0.3f ? rng.range(0.1f, 0.5f) : rng.range(0.75f, 1.2f);
                    if (rng.uni() < 0.25f) bub[k].start(rng.range(700.f, 1900.f), 0.012f, 0.06f, 14.f);
                }
                for (int i = 0; i < n; i++) {
                    env[k] += (envt[k] - env[k]) * 0.004f;
                    float x = rng.bi();
                    float hiss = f[4 + k].bp(x) * 0.8f + f[6 + k].bp(x) * 0.45f * (0.6f + 0.4f * b);
                    out[i] = hiss * env[k] * 0.11f + bub[k].tick(inv);
                }
            } break;
            case LOOP_PUMP_SUCK: {
                float a = w[12].tick(rng, dt), b = w[13].tick(rng, dt);
                f[8].set(320.f + 190.f * a + 120.f * b, 5.f, fs);
                f[9].set(900.f + 500.f * b, 3.f, fs);
                next[2] -= dt;
                if (next[2] <= 0.f) {
                    next[2] = rng.range(0.02f, 0.11f);
                    for (int k = 2; k < 6; k++)
                        if (bub[k].t > bub[k].dec * 6.f) { bub[k].start(rng.range(170.f, 620.f), rng.range(0.012f, 0.05f), rng.range(0.04f, 0.13f), rng.range(5.f, 16.f)); break; }
                }
                for (int i = 0; i < n; i++) {
                    float x = rng.bi();
                    float s = f[8].bp(x) * 0.16f + f[9].bp(x) * 0.05f * (1.f + a);
                    for (int k = 2; k < 6; k++) s += bub[k].tick(inv);
                    out[i] = s;
                }
            } break;
            case LOOP_DISH_MOTOR: {
                float wob = w[14].tick(rng, dt);
                for (int i = 0; i < n; i++) {
                    float sp_ = param; param += dp;
                    float amp = smooth01(sp_ * 5.f) * (0.4f + 0.6f * sp_);
                    adv(ph[6], 70.f + 210.f * sp_ * (1.f + 0.02f * wob), inv);
                    adv(ph[7], 7.f + 31.f * sp_, inv);
                    float s = sinc1(ph[6]) * 0.3f + sinc1(2 * ph[6]) * 0.35f + sinc1(4 * ph[6] + .3f) * 0.18f + sinc1(9 * ph[6]) * 0.07f;
                    float tooth = std::pow(std::max(0.f, sinc1(ph[7])), 16.f);
                    float x = rng.bi();
                    if ((i & 31) == 0) f[10].set(1500.f + 500.f * sp_, 4.f, fs);
                    float gear = f[10].bp(tooth * (1.f + x));
                    out[i] = (s * 0.030f * (1.f + 0.15f * sinc1(ph[7] * 0.25f)) + gear * 0.08f) * amp;
                }
            } break;
            case LOOP_SCRAPE: {
                float sp_ = param;
                float a = w[15].tick(rng, dt), b = w[16].tick(rng, dt), heave = w[17].tick(rng, dt);
                for (int k = 0; k < 7; k++) scr[k].set(scr_f[k] * (1.f + 0.035f * (k & 1 ? a : b)), 0.55f - 0.055f * k, fs);
                f[11].set(240.f + 420.f * sp_ + 130.f * a, 2.2f, fs);
                float press = clampf(0.55f + 0.75f * heave + 0.25f * b, 0.05f, 1.3f);
                for (int i = 0; i < n; i++) {
                    next[3] -= inv;
                    if (next[3] <= 0.f) {
                        float rate = (11.f + 70.f * sp_) * (1.f + 0.45f * a);
                        next[3] = (1.f + 0.35f * rng.bi()) / std::max(rate, 4.f);
                        scr_pulse += press * rng.range(0.15f, 1.f) * 0.05f;
                    }
                    float imp = scr_pulse * 0.08f; scr_pulse -= imp;
                    float y = 0;
                    for (int k = 0; k < 7; k++) { scr[k].re += imp * scr_amp[k]; y += scr[k].tick(); }
                    float x = rng.bi();
                    float grind = f[11].bp(x) * press * (0.6f + 0.4f * std::min(1.f, scr_pulse * 40.f));
                    y = y * 0.9f + grind * 0.11f;
                    out[i] = y / std::sqrt(1.f + 3.f * y * y);
                }
            } break;
            default:
                for (int i = 0; i < n; i++) out[i] = 0.f;
                break;
        }
        for (int i = 0; i < n; i++) {
            g += (tgt - g) * 0.0015f;
            out[i] = guard(out[i]) * g;
        }
        return true;
    }

    // water on the floor around the listener; three patches, each lapping on its own time
    bool water(const LoopCtl &c, float flood, float out[3][BLOCK], int n) {
        float depth = clampf(flood, 0.f, 1.f);
        float tgt = c.level * db(mix::LOOP_DB[LOOP_WATER]) * smooth01(depth * 12.f) * (0.45f + 0.55f * std::sqrt(depth));
        float &g = lvl[LOOP_WATER];
        if (tgt < 1e-5f && g < 1e-4f) { g = 0.f; return false; }
        float inv = 1.f / fs, dt = n * inv;
        float ag = clampf(c.param, 0.f, 1.f);
        float big = 1.f - 0.55f * std::sqrt(depth);
        for (int z = 0; z < 3; z++) {
            int j = 6 + z;
            next[j] -= dt;
            if (next[j] <= 0.f) {
                next[j] = rng.range(0.25f, 1.3f) * (1.2f - 0.85f * ag) * (1.f + depth * 0.5f);
                envt[j] = rng.range(0.35f, 1.f) * (0.45f + 0.8f * ag);
                f[14 + z].set(rng.range(380.f, 1000.f) * big, rng.range(1.0f, 2.4f), fs);
                int nb = (int)rng.range(0.f, 2.5f + 3.f * ag);
                for (int b = 0; b < nb; b++) {
                    int k = 8 + z * 2 + (b & 1);
                    if (bub[k].t > bub[k].dec * 6.f) bub[k].start(rng.range(240.f, 1100.f) * big, rng.range(0.012f, 0.045f) / big, rng.range(0.015f, 0.07f) * (0.5f + ag), rng.range(4.f, 14.f));
                }
            }
            envt[j] *= std::exp(-dt / (0.17f + 0.25f * depth));
            OnePole &slosh = op[6 + z];
            slosh.set(300.f * big, fs);
            for (int i = 0; i < n; i++) {
                env[j] += (envt[j] - env[j]) * (60.f * inv);
                float x = rng.bi();
                float s = f[14 + z].bp(x) * env[j] * 0.13f + slosh.lp(x) * env[j] * env[j] * 0.22f * depth;
                s += bub[8 + z * 2].tick(inv) + bub[9 + z * 2].tick(inv);
                out[z][i] = guard(s);
            }
        }
        float gs = g;
        for (int z = 0; z < 3; z++) {
            gs = g;
            for (int i = 0; i < n; i++) { gs += (tgt - gs) * 0.0015f; out[z][i] *= gs; }
        }
        g = gs;
        return true;
    }
};

} // namespace abyss
