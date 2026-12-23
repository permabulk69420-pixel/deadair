// Continuous sources. Each is synthesised and keeps wandering so it does not
// repeat. gen() writes one mono block at unit level; the engine places it.
#pragma once
#include "control.h"
#include "events.h"
#include "mix.h"
#include "tones.h"

namespace abyss {

struct Bubble {
    float t = 1, dec = 0.02f, f = 500, rise = 10, amp = 0, ph = 0;
    bool idle() const { return t > dec * 6.f; }
    void start(float freq, float decay, float a, float rs) { t = 0; f = freq; dec = decay; amp = a; rise = rs; ph = 0; }
    inline float tick(float inv) {
        if (idle()) return 0.f;
        float env = std::exp(-t / dec) * smooth01(t / 0.003f) * smooth01((dec * 6.f - t) / dec);
        ph += f * (1.f + rise * t) * inv; ph -= (float)(int)ph;
        t += inv;
        return sinc1(ph) * env * amp;
    }
};

struct Loops {
    float fs = 48000.f;
    Rng rng;
    float lvl[LOOP_COUNT] = {0}, prm[LOOP_COUNT] = {0}, prm2[LOOP_COUNT] = {0};
    Wander w[24];
    Svf f[24];
    float ph[24] = {0};
    Bubble bub[8];
    // thruster: one per side
    // air
    float air_t = 0.f, air_dur = 4.6f;
    // sonar idle
    float son_t = 0.f;
    // radio
    float crackle = 0.f;
    // machine
    float mach_ph = 0.f, mach_hit = 10.f;
    Mode mach[10];
    Svf mach_bp, mach_bp2, mach_hp;
    // seeker
    CreatureVoice throat;
    float seek_t = 0.f, seek_dur = 0.f, seek_gap = 0.5f, seek_p0 = .3f, seek_p1 = .3f, click_next = 0.f, click_imp = 0.f;
    // kelp
    float kelp_next = 0.f, kelp_env = 0.f, kelp_tgt = 0.f, sq_t = 9.f, sq_f = 600.f, sq_ph = 0.f;

    void init(float sr, uint32_t seed) {
        fs = sr; rng.seed(seed);
        const float wr[24] = {0.13f, 0.09f, 7.f, 3.f, 0.8f, 11.f, 5.f, 0.6f, 9.f, 0.4f, 6.f, 0.7f, 13.f, 0.5f, 0.3f, 2.f, 1.7f, 0.21f, 4.f, 23.f, 0.35f, 1.1f, 8.f, 0.17f};
        for (int i = 0; i < 24; i++) w[i].init(rng, wr[i]);
        throat.init(fs, seed * 3u + 5u);
        const float mh[10] = {331.f, 397.f, 532.f, 655.f, 811.f, 1057.f, 1330.f, 1721.f, 2210.f, 2873.f};
        for (int i = 0; i < 10; i++) { mach[i].set(mh[i], 1.6f / (1.f + 0.22f * i), fs); mach[i].re = mach[i].im = 0.f; }
    }

    static inline void adv(float &p, float hz, float inv) { p += hz * inv; p -= (float)(int)p; }   // hz >= 0

    // returns false if silent. level is the control level (before the mix table)
    bool gen(int kind, const LoopCtl &c, float *outl, float *outr, int n) {
        float tgt = clampf(guard(c.level), 0.f, 2.f) * db(mix::LOOP_DB[kind]);
        float &g = lvl[kind];
        float &p = prm[kind], &p2 = prm2[kind];
        float want = clampf(guard(c.param), -1.f, 40.f), want2 = clampf(guard(c.param2), 0.f, 1.f);
        if (tgt < 1e-5f && g < 1e-4f) { g = 0.f; p = want; p2 = want2; return false; }
        float inv = 1.f / fs, dt = n * inv;
        // motors at rest and a still sub make no sound and cost nothing
        if ((kind == LOOP_THRUSTER || kind == LOOP_ARM_SERVO || kind == LOOP_WATER_RUSH) && std::fabs(p) < 0.01f && std::fabs(want) < 0.01f) { p = 0.f; return false; }
        const float a0 = p, b0 = p2;
        float tau = kind == LOOP_THRUSTER ? 0.18f : (kind == LOOP_WATER_RUSH ? 0.35f : (kind == LOOP_MACHINE ? 1.2f : 0.08f));
        p += (want - p) * (1.f - std::exp(-dt / tau));
        p2 += (want2 - p2) * (1.f - std::exp(-dt / 0.15f));
        const float dp = (p - a0) / n, dp2 = (p2 - b0) / n;
        float a = a0, b = b0;
        for (int i = 0; i < n; i++) outr[i] = 0.f;
        switch (kind) {
            case LOOP_THRUSTER: {
                float wob = w[0].tick(rng, dt), wob2 = w[1].tick(rng, dt);
                float th = std::fabs(clampf(p, -1.f, 1.f));
                f[0].set(600.f + 800.f * th, 1.3f, fs); f[1].set(640.f + 820.f * th, 1.3f, fs);
                f[2].set(1900.f + 600.f * b0, 3.f, fs);
                for (int i = 0; i < n; i++) {
                    float t = clampf(a, -1.f, 1.f), m = std::fabs(t), astern = t < 0.f ? 1.f : 0.f;
                    float run = smooth01(m * 6.f);
                    float base = (112.f + 190.f * m) * (astern > 0 ? 0.86f : 1.f) * (1.f - 0.12f * b);
                    float o[2];
                    for (int s = 0; s < 2; s++) {
                        float &q = ph[s], &blade = ph[2 + s];
                        adv(q, base * (s ? 1.009f : 0.994f) * (1.f + 0.006f * (s ? wob : wob2) * (1.f + 4.f * b)), inv);
                        adv(blade, (5.f + 17.f * m) * (s ? 1.04f : 1.f), inv);
                        // harmonics by recurrence: two lookups instead of six
                        float h1 = sinc1(q), c2 = 2.f * sinc1(q + .25f);
                        float h2 = c2 * h1, h3 = c2 * h2 - h1, h4 = c2 * h3 - h2, h5 = c2 * h4 - h3, h6 = c2 * h5 - h4;
                        float whine = h1 * 0.2f + h2 * 0.25f + h3 * 0.34f + h4 * 0.22f + h6 * 0.14f + h5 * 0.05f;
                        float beat = 1.f + (0.22f + 0.2f * astern) * sinc1(blade);
                        float wash = f[s].bp(rng.bi()) * (0.45f + 0.55f * std::max(0.f, sinc1(blade + 0.2f)));
                        float labour = 0.f;
                        if (b > 0.001f) {
                            float x = sinc1(q * 0.5f) * sinc1(7.f * q);
                            labour = (x * 0.25f + f[2].bp(rng.bi()) * 0.35f * std::max(0.f, sinc1(blade * 2.f))) * b;
                        }
                        o[s] = (whine * 0.085f * beat * (0.55f + 0.45f * m) + wash * 0.16f * m * m + labour * 0.13f) * run;
                    }
                    outl[i] = o[0]; outr[i] = o[1];
                    a += dp; b += dp2;
                }
            } break;
            case LOOP_WATER_RUSH: {
                float u = w[2 + 0].tick(rng, dt), v = w[4].tick(rng, dt), s = w[7].tick(rng, dt);
                float sp = clampf(p / 4.f, 0.f, 1.f);   // m/s
                f[3].set(420.f + 500.f * sp + 90.f * v, 0.8f, fs); f[4].set(450.f + 520.f * sp - 80.f * v, 0.8f, fs);
                f[5].set(1500.f + 900.f * sp + 300.f * s, 1.5f, fs); f[6].set(1650.f + 900.f * sp - 300.f * s, 1.5f, fs);
                for (int k = 0; k < 2; k++)
                    if (bub[k].idle() && rng.uni() < sp * 3.f * dt) bub[k].start(rng.range(500.f, 1500.f), rng.range(0.01f, 0.03f), rng.range(0.02f, 0.06f), 12.f);
                for (int i = 0; i < n; i++) {
                    float m = clampf(a / 4.f, 0.f, 1.f);
                    float amp = std::pow(m + 1e-6f, 1.4f);
                    float x = rng.bi(), y = rng.bi();
                    outl[i] = (f[3].bp(x) * (0.20f + 0.05f * u) + f[5].bp(x) * 0.085f * m) * amp + bub[0].tick(inv) * amp;
                    outr[i] = (f[4].bp(y) * (0.20f - 0.05f * u) + f[6].bp(y) * 0.085f * m) * amp + bub[1].tick(inv) * amp;
                    a += dp;
                }
            } break;
            case LOOP_CABIN_HUM: {
                float u = w[9].tick(rng, dt);
                f[7].set(560.f + 30.f * u, 1.1f, fs); f[8].set(1480.f, 4.f, fs);
                for (int i = 0; i < n; i++) {
                    float pw = clampf(a, 0.f, 1.f);
                    adv(ph[4], 100.f * (0.75f + 0.25f * pw), inv);
                    float h1 = sinc1(ph[4]), c2 = 2.f * sinc1(ph[4] + .25f);
                    float h2 = c2 * h1, h3 = c2 * h2 - h1, h4 = c2 * h3 - h2, h5 = c2 * h4 - h3, h6 = c2 * h5 - h4;
                    float h = h1 * 0.30f + h2 * 0.20f + h3 * 0.22f + h4 * 0.14f + h5 * 0.09f + h6 * 0.035f;
                    float x = rng.bi();
                    outl[i] = (h * 0.030f + f[7].bp(x) * 0.030f + f[8].bp(x) * 0.008f) * smooth01(pw * 4.f) * (0.5f + 0.5f * pw);
                    a += dp;
                }
            } break;
            case LOOP_AIR: {
                // a slow regulator: a soft draw of air, a pause, a low return
                air_t += dt;
                if (air_t >= air_dur) { air_t -= air_dur; air_dur = rng.range(4.2f, 5.2f); }
                float u = air_t / air_dur;
                auto hump = [](float x, float s0, float s1) { if (x < s0 || x > s1) return 0.f; float q = std::sin(PI * (x - s0) / (s1 - s0)); return q * q; };
                float in_e = hump(u, 0.02f, 0.38f), out_e = hump(u, 0.47f, 0.86f);
                f[9].set(2100.f + 600.f * in_e, 1.0f, fs); f[10].set(3600.f, 1.6f, fs); f[11].set(720.f - 200.f * out_e, 1.4f, fs);
                if (out_e > 0.3f)
                    for (int k = 2; k < 5; k++)
                        if (bub[k].idle() && rng.uni() < 7.f * dt) bub[k].start(rng.range(260.f, 700.f), rng.range(0.012f, 0.035f), rng.range(0.012f, 0.03f), 9.f);
                for (int i = 0; i < n; i++) {
                    env_air += (in_e - env_air) * 0.002f; env_out += (out_e - env_out) * 0.002f;
                    float x = rng.bi();
                    float y = (f[9].bp(x) * 0.070f + f[10].bp(x) * 0.028f) * env_air + f[11].bp(x) * 0.060f * env_out + 0.002f * f[10].bp(x);
                    outl[i] = y + bub[2].tick(inv) + bub[3].tick(inv) + bub[4].tick(inv);
                }
            } break;
            case LOOP_SONAR_IDLE: {
                for (int i = 0; i < n; i++) {
                    son_t += inv; if (son_t >= 2.4f) son_t -= 2.4f;
                    float y = 0.f;
                    if (son_t < 0.6f) {   // the tick
                        float e = std::exp(-son_t / 0.09f) * smooth01(son_t / 0.004f);
                        float tk = std::exp(-son_t / 0.004f) * smooth01(son_t / 0.0005f);
                        adv(ph[5], 1568.f, inv); adv(ph[6], 2352.f, inv);
                        y = (sinc1(ph[5]) * 0.8f + sinc1(ph[6]) * 0.25f) * e * 0.05f + rng.bi() * tk * 0.03f;
                    }
                    adv(ph[7], 392.f, inv);
                    outl[i] = y + sinc1(ph[7]) * (0.5f - 0.5f * sinc1(son_t / 2.4f + 0.25f)) * 0.0035f;
                }
            } break;
            case LOOP_ARM_SERVO: {
                float u = w[11].tick(rng, dt);
                float r = clampf(p, 0.f, 1.f);
                f[12].set(1300.f + 1100.f * r, 5.f, fs);
                for (int i = 0; i < n; i++) {
                    float m = clampf(a, 0.f, 1.f);
                    float fr = 260.f + 330.f * m;
                    adv(ph[8], fr * (1.f + 0.008f * u), inv);
                    adv(ph[9], 17.f + 38.f * m, inv);
                    float s = sinc1(ph[8]) * 0.35f + sinc1(2 * ph[8]) * 0.45f + sinc1(3 * ph[8] + .2f) * 0.25f + sinc1(5 * ph[8]) * 0.12f;
                    float tooth = std::max(0.f, sinc1(ph[9])); tooth *= tooth; tooth *= tooth; tooth *= tooth;
                    float gear = f[12].bp(tooth * (1.f + rng.bi()));
                    outl[i] = (s * 0.075f + gear * 0.20f) * smooth01(m * 8.f) * (0.45f + 0.55f * m);
                    a += dp;
                }
            } break;
            case LOOP_RADIO_LINE: {
                float u = w[18].tick(rng, dt), v = w[19].tick(rng, dt), slow = w[20].tick(rng, dt);
                float st = clampf(p, 0.f, 1.f);   // static
                f[13].set(1800.f + 350.f * slow, 0.7f, fs); f[14].set(2900.f, 2.5f, fs);
                for (int i = 0; i < n; i++) {
                    float x = rng.bi();
                    if (rng.uni() < (3.f + 30.f * st + 3.f * v) * inv) crackle += rng.bi() * rng.uni() * (0.5f + st);
                    crackle *= 0.93f;
                    adv(ph[10], 1017.f + 260.f * slow, inv);
                    outl[i] = f[13].bp(x) * (0.030f + 0.11f * st) * (1.f + 0.3f * u) + f[14].bp(crackle) * 0.26f + sinc1(ph[10]) * 0.004f * st * std::max(0.f, v);
                }
            } break;
            case LOOP_MACHINE: {
                float wake = clampf(p, 0.f, 1.f), u = w[14].tick(rng, dt);
                float rate = 0.26f + 0.75f * wake;
                mach_bp.set(360.f + 90.f * u, 1.6f, fs); mach_bp2.set(760.f + 260.f * wake, 2.5f, fs); mach_hp.set(95.f, 0.7f, fs);
                for (int i = 0; i < n; i++) {
                    mach_ph += rate * inv; mach_hit += inv;
                    if (mach_ph >= 1.f) {
                        mach_ph -= 1.f; mach_hit = 0.f;
                        for (int k = 0; k < 10; k++) mach[k].re += (0.055f - 0.004f * k) * (k < 4 ? 1.f : 0.25f + 0.75f * wake) * rng.range(0.6f, 1.f);
                    }
                    adv(ph[11], 55.f * (1.f + 0.003f * u), inv);
                    float stroke = std::exp(-mach_hit / 0.28f) * smooth01(mach_hit / 0.025f);
                    float deep = sinc1(ph[11]) + 0.5f * sinc1(2 * ph[11]);
                    // saturation gives the harmonics a small speaker can reproduce
                    float x = deep * (0.35f + 1.3f * stroke) * 4.5f;
                    float sat = x / std::sqrt(1.f + x * x);
                    // mostly the upper harmonics: the true low end only muddies and eats headroom
                    float grind = mach_bp.bp(sat) + 0.6f * mach_bp2.bp(sat);
                    float ring = 0.f;
                    for (int k = 0; k < 10; k++) ring += mach[k].tick();
                    adv(ph[12], 6.f * 55.f, inv); adv(ph[13], 9.f * 55.f * 1.002f, inv); adv(ph[14], 16.f * 55.f * 0.998f, inv);
                    float choir = (sinc1(ph[12]) + 0.7f * sinc1(ph[13]) + 0.35f * sinc1(ph[14])) * wake * wake * (0.55f + 0.45f * (1.f - stroke));
                    float breathe = 0.5f + 0.5f * sinc1(mach_ph + 0.75f);
                    outl[i] = mach_hp.hp(sat * 0.035f + grind * 0.19f) + ring * (0.9f + 0.6f * wake) + choir * 0.040f * breathe;
                }
            } break;
            case LOOP_SEEKER: {
                float ag = clampf(p, 0.f, 1.f), u = w[15].tick(rng, dt);
                seek_t += dt;
                if (seek_t > seek_dur + seek_gap) {
                    seek_t = 0.f;
                    seek_dur = rng.range(0.5f, 1.8f) * (1.3f - 0.6f * ag);
                    seek_gap = rng.range(0.5f, 2.6f) * (1.25f - ag);
                    seek_p0 = rng.range(.12f, .4f) + .25f * ag; seek_p1 = seek_p0 + rng.range(-.22f, .25f);
                }
                bool on = seek_t < seek_dur;
                float q = smooth01(seek_t / std::max(seek_dur, 0.1f));
                CreatureVoice::Params vp{on, lerpf(seek_p0, seek_p1, q), 0.45f + 0.5f * ag, 0.25f + 0.7f * ag, 0.45f, 0.25f + 0.4f * ag};
                throat.process(vp, outl, n);
                float crate = 4.f + 22.f * ag * ag + 2.f * u;
                f[15].set(1750.f + 500.f * u, 7.f, fs); f[16].set(640.f + 150.f * u, 3.f, fs);
                for (int i = 0; i < n; i++) {
                    click_next -= inv;
                    if (click_next <= 0.f) { click_next = rng.range(0.7f, 1.3f) / crate; click_imp = rng.range(0.5f, 1.f); }
                    float imp = click_imp; click_imp = 0.f;
                    float clicks = f[15].bp(imp * 6.f);
                    float swish = f[16].bp(rng.bi()) * (0.5f + 0.5f * sinc1(ph[15]));
                    adv(ph[15], 0.6f + 1.8f * ag, inv);
                    outl[i] = outl[i] * 0.85f + clicks * 0.22f + swish * 0.05f;
                }
            } break;
            case LOOP_KELP: {
                float u = w[16].tick(rng, dt), v = w[17].tick(rng, dt);
                kelp_next -= dt;
                if (kelp_next <= 0.f) {
                    kelp_next = rng.range(0.12f, 0.8f);
                    kelp_tgt = rng.uni() < 0.3f ? 0.05f : rng.range(0.35f, 1.f);
                    if (rng.uni() < 0.18f) { sq_t = 0.f; sq_f = rng.range(420.f, 1100.f); }
                }
                f[17].set(750.f + 450.f * u, 1.3f, fs); f[18].set(2300.f + 900.f * v, 1.8f, fs);
                for (int i = 0; i < n; i++) {
                    kelp_env += (kelp_tgt - kelp_env) * (9.f * inv);
                    float x = rng.bi();
                    float flutter = 0.6f + 0.4f * sinc1(ph[16]); adv(ph[16], 9.f + 5.f * u, inv);
                    float y = (f[17].bp(x) * 0.16f + f[18].bp(x) * 0.08f * flutter) * kelp_env;
                    if (sq_t < 0.25f) {
                        sq_t += inv;
                        float e = std::sin(PI * clampf(sq_t / 0.25f, 0.f, 1.f));
                        adv(sq_ph, sq_f * (1.f + 1.4f * sq_t + 0.03f * sinc1(sq_t * 43.f)), inv);
                        y += (sinc1(sq_ph) + 0.4f * sinc1(3.f * sq_ph)) * e * e * 0.030f;
                    }
                    outl[i] = y;
                }
            } break;
            default:
                for (int i = 0; i < n; i++) outl[i] = 0.f;
                break;
        }
        float gr = g;
        for (int i = 0; i < n; i++) {
            g += (tgt - g) * 0.0015f;
            outl[i] = guard(outl[i]) * g;
        }
        for (int i = 0; i < n; i++) { gr += (tgt - gr) * 0.0015f; outr[i] = guard(outr[i]) * gr; }
        return true;
    }
    float env_air = 0.f, env_out = 0.f;
};

} // namespace abyss
