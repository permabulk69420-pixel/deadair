// The water around the sub: an ambience that changes with depth (bright busy
// reef down to near silence with far events) and the long wet tail of the sea.
#pragma once
#include "mix.h"
#include "spatial.h"

namespace abyss {

struct Sea {
    float fs = 48000.f;
    Rng rng;
    // reverb shared by everything outside
    Fdn<(1 << 14)> verb;
    float depth = 10.f;
    // bed
    Svf bed[2], bed_hi[2], low[2];
    Wander swell[2], swell2[2], surf_w;
    float surf_ph = 0.f, surf_len = 7.f;
    float g_bed = 0.f, g_surf = 0.f, g_shr = 0.f, g_low = 0.f, g_air = 0.f;
    // shrimp crackle
    Svf shr[2][3];
    float shr_imp[2][3] = {{0}};
    Wander shr_w[2];
    // reef pops
    float pop_wait = 1.f, pop_t = 9.f, pop_f = 500.f, pop_pan = 0.f, pop_ph = 0.f;
    int pop_n = 0;
    // air of the deep: a very faint moving resonance
    Svf hollow[2];
    Wander hw[2];
    // distant events
    struct Far {
        int type = -1;
        float t = 0, dur = 1, f0 = 100, f1 = 100, ph = 0, ph2 = 0, amp = 0, pan = 0, next = 0;
        Svf res, res2;
    } far_[3];
    float far_wait = 6.f;

    void init(float sr, uint32_t seed) {
        fs = sr; rng.seed(seed);
        const float vms[8] = {43.f, 53.f, 61.f, 71.f, 83.f, 97.f, 109.f, 127.f};
        verb.init(fs, vms, 4.f, 3200.f, 170.f, 1.2f);
        for (int c = 0; c < 2; c++) {
            swell[c].init(rng, 0.13f); swell2[c].init(rng, 0.37f); shr_w[c].init(rng, 0.7f); hw[c].init(rng, 0.09f);
            const float hz[3] = {2300.f, 3700.f, 5600.f};
            for (int k = 0; k < 3; k++) shr[c][k].set(hz[k] * (c ? 1.07f : 0.95f), 3.5f, fs);
        }
        surf_w.init(rng, 0.2f);
    }

    static float shallowness(float d, float from, float to) { return 1.f - smooth01((d - from) / (to - from)); }

    // longer and darker the deeper we are
    void set_room(float d) {
        float k = smooth01((d - 15.f) / 140.f);
        float rt = lerpf(2.2f, 7.5f, k);
        for (int i = 0; i < 8; i++) verb.gain[i] = std::pow(10.f, -3.f * verb.len[i] / (rt * fs));
        verb.damp = 1.f - std::exp(-TAU * lerpf(4200.f, 1900.f, k) / fs);
    }

    void spawn_far(Far &e, float deep) {
        float u = rng.uni();
        // shallow water only carries moans and bubbles; the deep has everything
        if (deep < 0.3f) e.type = u < 0.5f ? 0 : 4;
        else e.type = u < 0.34f ? 0 : u < 0.46f ? 1 : u < 0.70f ? 2 : u < 0.95f ? 3 : 4;
        e.t = 0; e.ph = e.ph2 = 0; e.pan = rng.bi() * 0.9f; e.next = 0;
        e.amp = rng.range(0.45f, 1.f);
        e.res.reset(); e.res2.reset();
        switch (e.type) {
            case 0: e.dur = rng.range(3.f, 7.f); e.f0 = rng.range(150.f, 360.f); e.f1 = e.f0 * rng.range(0.6f, 1.5f); break; // far moan
            case 1: e.dur = rng.range(1.5f, 4.f); e.f0 = rng.range(900.f, 2000.f); e.f1 = rng.range(4.f, 13.f); e.res.set(e.f0, 14.f, fs); break; // click train
            case 2: e.dur = 5.f; e.f0 = rng.range(58.f, 90.f); e.res.set(e.f0 * 5.3f, 8.f, fs); break; // boom
            case 3: e.dur = rng.range(2.5f, 5.f); e.f0 = rng.range(320.f, 700.f); e.f1 = rng.range(14.f, 34.f); e.res.set(e.f0, 40.f, fs); e.res2.set(e.f0 * 1.59f, 50.f, fs); break; // metal groan
            default: e.dur = rng.range(1.f, 3.f); e.f0 = rng.range(300.f, 700.f); break; // bubbles
        }
    }

    float far_sample(Far &e) {
        float inv = 1.f / fs;
        float u = e.t / e.dur;
        e.t += inv;
        if (u >= 1.f) { e.type = -1; return 0.f; }
        float win = std::sin(PI * u); win *= win;
        float y = 0;
        switch (e.type) {
            case 0: {
                float f = lerpf(e.f0, e.f1, smooth01(u)) * (1.f + 0.012f * sinc1(e.t * 3.1f));
                e.ph += f * inv; e.ph -= std::floor(e.ph);
                e.ph2 += f * 1.507f * inv; e.ph2 -= std::floor(e.ph2);
                y = (sinc1(e.ph) + 0.6f * sinc1(2 * e.ph) + 0.4f * sinc1(3 * e.ph) + 0.3f * sinc1(e.ph2)) * win * 0.5f;
            } break;
            case 1: {
                float imp = 0;
                e.next -= inv;
                if (e.next <= 0) { imp = 14.f * rng.range(0.5f, 1.f); e.next = rng.range(0.85f, 1.2f) / e.f1; }
                y = e.res.bp(imp) * win;
            } break;
            case 2: {
                float t = e.t;
                e.ph += e.f0 * (1.f + 0.5f * std::exp(-t / 0.15f)) * inv; e.ph -= std::floor(e.ph);
                float en = (1.f - std::exp(-t / 0.02f)) * std::exp(-t / 0.9f) * (1.f - u);
                y = (sinc1(e.ph) + 0.6f * sinc1(2 * e.ph) + 0.6f * sinc1(3 * e.ph) + 0.5f * sinc1(5 * e.ph) + 3.f * e.res.bp(rng.bi())) * en * 0.9f;
            } break;
            case 3: {
                float imp = 0;
                e.next -= inv;
                if (e.next <= 0) { imp = 9.f * rng.range(0.4f, 1.f); e.next = rng.range(0.7f, 1.4f) / e.f1; e.f1 *= rng.range(0.96f, 1.05f); }
                y = (e.res.bp(imp) + 0.6f * e.res2.bp(imp)) * win;
            } break;
            default: {
                e.next -= inv;
                if (e.next <= 0) { e.next = rng.range(0.03f, 0.2f); e.ph2 = 0; e.f0 = rng.range(350.f, 900.f); }
                e.ph2 += inv;
                float f = e.f0 * (1.f + e.ph2 * 9.f);
                e.ph += f * inv; e.ph -= std::floor(e.ph);
                y = sinc1(e.ph) * std::exp(-e.ph2 / 0.02f) * (1.f - std::exp(-e.ph2 / 0.002f)) * win;
            } break;
        }
        return guard(y * e.amp);
    }

    // adds the ambience into l/r (direct) and sl/sr (reverb send)
    void ambience(float target_depth, float *l, float *r, float *sl, float *sr, int n) {
        float inv = 1.f / fs, dt = n * inv;
        depth += (clampf(target_depth, 0.f, 6000.f) - depth) * (1.f - std::exp(-dt / 1.5f));
        const float d = depth;
        set_room(d);
        const float reef = shallowness(d, 18.f, 95.f);
        const float surf = shallowness(d, 4.f, 45.f);
        const float deep = smooth01((d - 70.f) / 130.f);
        const float A = db(mix::AMBIENCE_DB);

        // targets
        float t_bed = lerpf(0.090f, 0.018f, smooth01((d - 8.f) / 150.f)) * A;
        float t_surf = 0.085f * surf * A;
        float t_shr = reef * reef * A;
        float t_low = (0.018f + 0.030f * deep) * A;
        float t_air = 0.022f * deep * A;
        float d_bed = (t_bed - g_bed) / n, d_surf = (t_surf - g_surf) / n, d_shr = (t_shr - g_shr) / n,
              d_low = (t_low - g_low) / n, d_air = (t_air - g_air) / n;

        float sw[2], sw2[2];
        float top = lerpf(1100.f, 340.f, smooth01((d - 5.f) / 150.f));
        for (int c = 0; c < 2; c++) {
            sw[c] = swell[c].tick(rng, dt); sw2[c] = swell2[c].tick(rng, dt);
            bed[c].set(top * (1.f + 0.25f * sw2[c]), 0.55f, fs);
            bed_hi[c].set(lerpf(2200.f, 900.f, deep), 0.6f, fs);
            low[c].set(78.f, 1.2f, fs);
            hollow[c].set(390.f + 130.f * hw[c].tick(rng, dt) + (c ? 37.f : 0.f), 14.f, fs);
        }
        surf_ph += dt / surf_len;
        if (surf_ph >= 1.f) { surf_ph -= 1.f; surf_len = rng.range(5.5f, 9.5f); }
        float wave = std::sin(PI * surf_ph); wave = wave * wave * wave;
        float wash = 0.18f + 0.82f * wave;

        float shr_rate[2];
        for (int c = 0; c < 2; c++) shr_rate[c] = reef * (170.f + 120.f * shr_w[c].tick(rng, dt)) * inv;

        for (int i = 0; i < n; i++) {
            float o[2];
            for (int c = 0; c < 2; c++) {
                float x = rng.bi() + 1e-18f;
                float y = bed[c].lp(x) * g_bed * (1.f + 0.4f * sw[c]);
                y += bed_hi[c].bp(x) * g_bed * 0.22f * (1.f - 0.6f * deep);
                y += bed_hi[c].bp(x) * g_surf * wash * (c ? 0.9f : 1.f);
                y += low[c].lp(rng.bi()) * g_low * (1.f + 0.5f * sw2[c]);
                y += hollow[c].bp(x) * g_air;
                if (g_shr > 1e-4f) {
                    if (rng.uni() < shr_rate[c]) {
                        int k = (int)(rng.uni() * 2.999f);
                        float u = rng.uni();
                        shr_imp[c][k] += (rng.uni() < 0.5f ? -1.f : 1.f) * (0.12f + 2.4f * u * u * u * u);
                    }
                    float s = 0.f;
                    for (int k = 0; k < 3; k++) { s += shr[c][k].bp(shr_imp[c][k]); shr_imp[c][k] *= 0.6f; }
                    y += s * g_shr * 0.11f;
                }
                o[c] = y;
            }
            l[i] += o[0]; r[i] += o[1];
            sl[i] += o[0] * 0.08f; sr[i] += o[1] * 0.08f;
            g_bed += d_bed; g_surf += d_surf; g_shr += d_shr; g_low += d_low; g_air += d_air;
        }

        // reef life: little pops and grunts
        pop_wait -= dt;
        if (reef > 0.15f && pop_wait <= 0.f) {
            pop_wait = rng.range(0.4f, 3.5f) / reef;
            pop_t = 0.f; pop_f = rng.range(320.f, 980.f); pop_pan = rng.bi() * 0.85f; pop_n = 1 + (int)(rng.uni() * 4.f);
        }
        if (pop_n > 0) {
            float gl = std::sqrt(0.5f * (1.f - pop_pan)), gr = std::sqrt(0.5f * (1.f + pop_pan));
            for (int i = 0; i < n && pop_n > 0; i++) {
                float e = std::exp(-pop_t / 0.018f) * smooth01(pop_t / 0.003f) * smooth01((0.11f - pop_t) / 0.02f);
                pop_ph += pop_f * (1.f - 1.8f * pop_t) * inv; pop_ph -= std::floor(pop_ph);
                float y = (sinc1(pop_ph) + 0.4f * sinc1(2.f * pop_ph)) * e * 0.030f * reef * A;
                l[i] += y * gl; r[i] += y * gr; sl[i] += y * gl * 0.4f; sr[i] += y * gr * 0.4f;
                pop_t += inv;
                if (pop_t >= 0.11f) { pop_t = 0.f; pop_n--; }
            }
        }

        // things far away
        far_wait -= dt;
        if (far_wait <= 0.f) {
            for (auto &e : far_)
                if (e.type < 0) { spawn_far(e, deep); break; }
            far_wait = rng.range(9.f, 24.f);
        }
        float eg = 0.10f * A * lerpf(0.35f, 1.f, deep);
        for (auto &e : far_) {
            if (e.type < 0) continue;
            float a = std::sqrt(0.5f * (1.f - e.pan)), b = std::sqrt(0.5f * (1.f + e.pan));
            for (int i = 0; i < n && e.type >= 0; i++) {
                float s = far_sample(e) * eg;
                l[i] += s * a * 0.35f; r[i] += s * b * 0.35f;
                sl[i] += s * a * 0.8f; sr[i] += s * b * 0.8f;
            }
        }
        if (!finitef(bed[0].ic2) || !finitef(bed[1].ic2) || !finitef(g_bed)) reset();
    }

    void tail(const float *sl, const float *sr, float *l, float *r, int n) {
        for (int i = 0; i < n; i++) {
            float ol, orr;
            verb.tick(sl[i] + 1e-18f, sr[i] - 1e-18f, ol, orr);
            l[i] += ol * 0.8f; r[i] += orr * 0.8f;
        }
        if (!verb.healthy()) verb.reset();
    }

    void reset() {
        verb.reset();
        for (int c = 0; c < 2; c++) {
            bed[c].reset(); bed_hi[c].reset(); low[c].reset(); hollow[c].reset();
            for (int k = 0; k < 3; k++) { shr[c][k].reset(); shr_imp[c][k] = 0.f; }
        }
        for (auto &e : far_) e.type = -1;
        g_bed = g_surf = g_shr = g_low = g_air = 0.f;
    }
};

} // namespace abyss
