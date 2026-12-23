// One-shot physical sounds: modal resonators, shaped noise, gliding thumps and
// stick-slip exciters. Every trigger is randomised.
#pragma once
#include "spatial.h"

namespace abyss {

struct Mode {
    float re, im, c, s;
    void set(float hz, float t60, float fs) {
        float r = std::pow(10.f, -3.f / (std::max(t60, 0.002f) * fs));
        float w = TAU * std::min(hz, fs * 0.45f) / fs;
        c = r * std::cos(w); s = r * std::sin(w);
    }
    inline float tick() {
        float a = re * c - im * s, b = re * s + im * c;
        re = a; im = b;
        return b;
    }
};

struct NoiseLayer {
    float start, att, dec, amp;
    int type;   // 0 lp, 1 bp, 2 hp
    float hz, hz_end, glide, q;
    float grain;  // >0: random amplitude grains at this rate
    Svf f;
    float gv, gt, gnext;
};

struct Tone {
    float start, att, dec, amp, f0, f1, glide, ph, harm;
};

struct EventVoice {
    static constexpr int NM = 14, NN = 3, NT = 3;
    bool used = false;
    bool structure = false, room = true;
    float fs = 48000.f;
    V3 pos;
    Spatializer sp;
    Rng rng;
    int delay = 0;
    float t = 0, dur = 1, gain = 1, send = 0.3f, level = 0.f;
    int nm = 0, nn = 0, nt = 0;
    Mode m[NM];
    float mamp[NM];
    NoiseLayer nz[NN];
    Tone tn[NT];
    // stick-slip / hammer exciter
    float ex_dur = 0, ex_r0 = 0, ex_r1 = 0, ex_amp = 0, ex_jit = 0, ex_next = 0, ex_att = 0.05f, ex_rel = 0.2f;
    int ex_kind = 0;  // 0 stick-slip, 1 bell hammer
    float pulse = 0, pulse_k = 0.f;
    float drive = 0.f;

    void begin(float sr, uint32_t seed) {
        fs = sr; rng.seed(seed); used = true; structure = false; room = true;
        delay = 0; t = 0; dur = 1; gain = 1; send = 0.3f; level = 0; nm = nn = nt = 0;
        ex_dur = 0; ex_next = 0; ex_kind = 0; pulse = 0; drive = 0;
        pulse_k = 1.f - std::exp(-1.f / (0.00035f * fs));
        sp.reset();
    }
    // amp = peak of the ringing mode
    void mode(float hz, float t60, float amp, bool excite = true) {
        if (nm >= NM) return;
        m[nm].set(hz, t60, fs);
        m[nm].re = excite ? amp : 0.f; m[nm].im = 0.f;
        mamp[nm] = amp;
        nm++;
    }
    void noise(float start, float att, float dec, float amp, int type, float hz, float hz_end, float glide, float q, float grain = 0.f) {
        if (nn >= NN) return;
        NoiseLayer &n = nz[nn++];
        n.start = start; n.att = att; n.dec = dec; n.amp = amp; n.type = type;
        n.hz = hz; n.hz_end = hz_end; n.glide = glide; n.q = q; n.grain = grain;
        n.f.reset(); n.f.set(hz, q, fs); n.gv = 0; n.gt = 1; n.gnext = 0;
    }
    void tone(float start, float att, float dec, float amp, float f0, float f1, float glide, float harm = 0.f) {
        if (nt >= NT) return;
        tn[nt++] = {start, att, dec, amp, f0, f1, glide, 0.f, harm};
    }

    // returns false once finished
    bool render(float *out, int n) {
        float inv = 1.f / fs;
        for (int k = 0; k < nn; k++) {
            NoiseLayer &z = nz[k];
            if (z.glide > 0.f && t > z.start) z.f.set(z.hz_end + (z.hz - z.hz_end) * std::exp(-(t - z.start) / z.glide), z.q, fs);
        }
        float e = 0;
        for (int i = 0; i < n; i++) {
            if (delay > 0) { delay--; out[i] = 0.f; continue; }
            float y = 0;
            // exciter
            if (t < ex_dur) {
                ex_next -= inv;
                float u = t / ex_dur;
                if (ex_next <= 0.f) {
                    float rate = lerpf(ex_r0, ex_r1, u);
                    ex_next = (1.f + ex_jit * rng.bi()) / std::max(rate, 1.f);
                    float env = smooth01(t / ex_att) * smooth01((ex_dur - t) / ex_rel);
                    pulse += ex_amp * env * (ex_kind == 1 ? rng.range(0.85f, 1.f) : rng.range(0.25f, 1.f));
                }
            }
            if (pulse > 1e-7f) {
                float p = pulse * pulse_k; pulse -= p;
                for (int k = 0; k < nm; k++) m[k].re += p * mamp[k];
                if (ex_kind == 0) y += p * 2.f * rng.bi();
            }
            float att = smooth01(t / 0.0012f);
            float mm = 0;
            for (int k = 0; k < nm; k++) mm += m[k].tick();
            y += mm * att;
            for (int k = 0; k < nn; k++) {
                NoiseLayer &z = nz[k];
                float a = t - z.start;
                if (a < 0.f) continue;
                float env = smooth01(a / z.att) * std::exp(-a / z.dec);
                if (env < 1e-5f && a > z.att) continue;
                float g = 1.f;
                if (z.grain > 0.f) {
                    z.gnext -= inv;
                    if (z.gnext <= 0.f) { z.gnext = rng.range(0.4f, 1.6f) / z.grain; z.gt = rng.uni() * rng.uni() * 2.f; }
                    z.gv += (z.gt - z.gv) * 0.01f;
                    g = z.gv;
                }
                float w = rng.bi(), v;
                if (z.type == 0) v = z.f.lp(w);
                else if (z.type == 1) v = z.f.bp(w) * 2.f;
                else v = z.f.hp(w);
                y += v * env * z.amp * g;
            }
            for (int k = 0; k < nt; k++) {
                Tone &o = tn[k];
                float a = t - o.start;
                if (a < 0.f) continue;
                float env = smooth01(a / o.att) * std::exp(-a / o.dec);
                float f = o.f1 + (o.f0 - o.f1) * std::exp(-a / o.glide);
                o.ph += f * inv; o.ph -= std::floor(o.ph);
                y += (sinc1(o.ph) + o.harm * (sinc1(2.f * o.ph) * 0.6f + sinc1(3.f * o.ph) * 0.35f)) * env * o.amp;
            }
            if (drive > 0.f) y = y / std::sqrt(1.f + drive * y * y);
            y *= gain * smooth01((dur - t) / 0.06f);
            t += inv;
            out[i] = y;
            e = std::max(e, std::fabs(y));
        }
        level = e;
        if (!finitef(e)) { used = false; for (int i = 0; i < n; i++) out[i] = 0.f; }
        if (t >= dur) used = false;
        return used;
    }
};

struct Events {
    static constexpr int NV = 40;
    EventVoice v[NV];
    Rng rng;
    float fs = 48000.f;
    int tick_count = 0;

    void init(float sr, uint32_t seed) { fs = sr; rng.seed(seed); }

    EventVoice *alloc(V3 pos) {
        EventVoice *best = nullptr;
        for (auto &e : v)
            if (!e.used) { best = &e; break; }
        if (!best) {
            float lv = 1e9f;
            for (auto &e : v)
                if (e.delay <= 0 && e.level < lv) { lv = e.level; best = &e; }
            if (!best || lv > 0.02f) return nullptr;   // never cut something audible
        }
        best->begin(fs, rng.next());
        best->pos = pos;
        return best;
    }

    float jit(float x, float amt) { return x * (1.f + amt * rng.bi()); }

    // a loose fitting somewhere in the room
    void rattle(float delay_s, float amp) {
        V3 p = cyl(rng.range(-180.f, 180.f), rng.range(0.8f, 1.25f), rng.range(0.4f, 2.0f));
        EventVoice *e = alloc(p);
        if (!e) return;
        e->room = false; e->structure = false;
        e->delay = (int)(delay_s * fs);
        e->dur = 0.8f; e->send = 0.5f;
        float base = rng.range(380.f, 1500.f);
        e->mode(base, rng.range(0.06f, 0.25f), 0.25f * amp, false);
        e->mode(base * jit(2.32f, 0.1f), rng.range(0.05f, 0.18f), 0.2f * amp, false);
        e->mode(base * jit(3.87f, 0.1f), rng.range(0.03f, 0.1f), 0.12f * amp, false);
        e->ex_dur = rng.range(0.12f, 0.45f); e->ex_r0 = rng.range(18.f, 45.f); e->ex_r1 = rng.range(8.f, 20.f);
        e->ex_amp = 1.f; e->ex_jit = 0.5f; e->ex_att = 0.004f; e->ex_rel = e->ex_dur * 0.8f;
    }

    void trigger(int kind, V3 pos, float st, float param) {
        st = clampf(guard(st), 0.f, 1.5f);
        param = guard(param);
        if (st <= 0.f || kind < 0 || kind >= EVENT_COUNT) return;
        EventVoice *e = alloc(pos);
        if (!e) return;
        float gmix = db(mix::EVENT_DB[kind]);
        switch (kind) {
            case EVENT_KNOCK: {
                float s = clampf(st, 0.f, 1.2f);
                float heavy = smooth01((s - 0.15f) / 0.75f);
                e->structure = true; e->dur = 1.0f + 4.5f * heavy; e->send = 0.6f;
                e->gain = gmix * (0.11f + 0.89f * std::pow(s, 1.6f));
                // 1: impact thud
                e->tone(0.f, 0.003f, 0.05f + 0.22f * heavy, 0.55f * heavy + 0.12f, jit(150.f, 0.1f), jit(52.f, 0.1f), 0.05f, 0.7f);
                e->noise(0.f, 0.001f, 0.012f + 0.03f * heavy, 0.7f + 0.35f * heavy, 0, jit(1800.f, 0.2f), 220.f, 0.02f, 0.8f);
                // 2: low modal ring of the steel
                float base = jit(128.f, 0.09f);
                const float ratio[11] = {1.f, 1.013f, 1.58f, 2.14f, 2.17f, 2.93f, 3.62f, 4.71f, 6.13f, 8.35f, 11.2f};
                const float amp[11] = {.34f, .26f, .32f, .27f, .19f, .23f, .20f, .15f, .11f, .08f, .05f};
                for (int k = 0; k < 11; k++) {
                    float light = k < 2 ? 0.35f + 0.65f * heavy : 1.f;
                    e->mode(base * jit(ratio[k], 0.025f), (0.12f + 4.6f * heavy) * jit(1.f, 0.3f) / (1.f + 0.2f * k), amp[k] * light * jit(1.f, 0.35f));
                }
                e->drive = 1.6f;
                // 3: loose things
                int n = (int)(heavy * 7.5f);
                for (int k = 0; k < n; k++) rattle(rng.range(0.02f, 0.1f + 0.14f * k), 0.85f * heavy * s * gmix * rng.range(0.4f, 1.f));
                // sub: felt more than heard
                if (heavy > 0.25f) {
                    EventVoice *b = alloc({0.f, 0.05f, 0.f});
                    if (b) {
                        b->structure = true; b->room = false; b->dur = 1.4f; b->send = 0.15f;
                        b->gain = gmix * 0.3f * heavy * s;
                        b->tone(0.005f, 0.012f, 0.35f, 1.f, jit(72.f, 0.08f), 38.f, 0.18f, 0.45f);
                    }
                }
            } break;
            case EVENT_GROAN: {
                float d = param > 0.5f ? clampf(param, 1.f, 8.f) : rng.range(2.f, 5.f);
                e->structure = true; e->dur = d + 1.5f; e->send = 0.6f; e->gain = gmix * st * 0.3f;
                float base = rng.range(120.f, 230.f);
                const float ratio[8] = {1.f, 1.47f, 2.09f, 2.56f, 3.39f, 4.18f, 5.43f, 6.8f};
                for (int k = 0; k < 8; k++) e->mode(base * jit(ratio[k], 0.04f), rng.range(0.25f, 0.8f), (0.5f - 0.045f * k) * jit(1.f, 0.4f), false);
                e->ex_dur = d; e->ex_r0 = rng.range(14.f, 32.f); e->ex_r1 = e->ex_r0 * rng.range(0.55f, 2.4f);
                e->ex_amp = 0.55f; e->ex_jit = 0.16f; e->ex_att = d * 0.35f; e->ex_rel = d * 0.4f;
                e->noise(0.f, d * 0.4f, d * 0.6f, 0.12f, 1, base * 2.f, base * 3.f, d, 6.f, 14.f);
                e->drive = 0.5f;
            } break;
            case EVENT_CREAK: {
                float d = rng.range(0.18f, 0.75f);
                e->structure = true; e->dur = d + 0.4f; e->send = 0.45f; e->gain = gmix * st * 0.2f;
                float base = rng.range(310.f, 820.f);
                for (int k = 0; k < 5; k++) e->mode(base * jit(1.f + 0.73f * k, 0.08f), rng.range(0.04f, 0.16f), (0.5f - 0.07f * k), false);
                e->ex_dur = d; e->ex_r0 = rng.range(25.f, 90.f); e->ex_r1 = e->ex_r0 * rng.range(0.4f, 2.f);
                e->ex_amp = 0.8f; e->ex_jit = 0.25f; e->ex_att = d * 0.2f; e->ex_rel = d * 0.3f;
            } break;
            case EVENT_BURST: {
                e->dur = 3.2f; e->send = 0.5f; e->gain = gmix * st * 0.55f;
                e->noise(0.f, 0.003f, 0.16f, 1.6f, 1, jit(900.f, 0.2f), 2600.f, 0.2f, 0.7f);
                e->noise(0.02f, 0.05f, 0.8f, 0.55f, 2, jit(2500.f, 0.2f), 5200.f, 1.2f, 0.9f, 28.f);
                e->noise(0.f, 0.002f, 0.07f, 0.9f, 0, 500.f, 150.f, 0.05f, 0.9f);
                float base = rng.range(260.f, 420.f);
                e->mode(base, 0.9f, 0.3f); e->mode(base * jit(2.76f, 0.05f), 0.6f, 0.22f); e->mode(base * jit(5.4f, 0.05f), 0.35f, 0.14f);
                rattle(0.05f, 0.4f * st * gmix); rattle(0.16f, 0.25f * st * gmix);
            } break;
            case EVENT_DRIP: {
                e->dur = 0.35f; e->send = 0.8f; e->gain = gmix * st * 0.35f;
                float big = clampf(param, 0.f, 1.f);
                float f = rng.range(700.f, 1500.f) * (1.f - 0.55f * big);
                e->tone(0.004f, 0.003f, 0.018f + 0.05f * big, 0.8f, f, f * rng.range(1.7f, 2.4f), 0.06f);
                e->noise(0.f, 0.0008f, 0.004f + 0.012f * big, 0.5f, 1, rng.range(2500.f, 5000.f), 0, 0, 1.2f);
            } break;
            case EVENT_RATCHET: {
                e->dur = 0.22f; e->send = 0.35f; e->gain = gmix * st * 0.3f;
                float f = jit(2150.f, 0.07f);
                e->mode(f, 0.035f, 0.4f); e->mode(f * jit(1.81f, 0.03f), 0.022f, 0.3f); e->mode(f * jit(2.83f, 0.03f), 0.012f, 0.18f);
                e->mode(jit(430.f, 0.1f), 0.08f, 0.35f);
                e->noise(0.f, 0.0003f, 0.0025f, 0.7f, 2, 3000.f, 0, 0, 0.7f);
            } break;
            case EVENT_CLUNK: {
                e->dur = 0.6f; e->send = 0.45f; e->gain = gmix * st * 0.4f;
                e->mode(jit(178.f, 0.1f), 0.16f, 0.6f); e->mode(jit(415.f, 0.1f), 0.22f, 0.35f); e->mode(jit(1120.f, 0.1f), 0.1f, 0.18f);
                e->mode(jit(2630.f, 0.1f), 0.05f, 0.08f);
                e->noise(0.f, 0.0005f, 0.008f, 0.8f, 0, 2600.f, 0, 0, 0.8f);
            } break;
            case EVENT_RELAY: {
                e->dur = 0.2f; e->send = 0.3f; e->gain = gmix * st * 0.3f;
                e->mode(jit(1350.f, 0.08f), 0.025f, 0.3f); e->mode(jit(3900.f, 0.08f), 0.015f, 0.2f); e->mode(jit(520.f, 0.1f), 0.04f, 0.25f);
                e->noise(0.f, 0.0002f, 0.0018f, 1.0f, 2, 2000.f, 0, 0, 0.7f);
                e->noise(jit(0.013f, 0.3f), 0.0002f, 0.0022f, 0.6f, 2, 3200.f, 0, 0, 0.7f);
            } break;
            case EVENT_CLOTH: {
                e->dur = 0.8f; e->send = 0.12f; e->gain = gmix * st * 0.22f;
                e->noise(0.f, 0.09f, 0.16f, 0.8f, 1, jit(1400.f, 0.3f), jit(2600.f, 0.3f), 0.25f, 0.6f, 45.f);
                e->noise(0.02f, 0.05f, 0.2f, 0.8f, 0, 480.f, 0, 0, 0.7f, 18.f);
                e->tone(rng.range(0.08f, 0.2f), 0.004f, 0.025f, 0.25f, 160.f, 90.f, 0.02f);
            } break;
            case EVENT_BELL: {
                float d = param > 0.05f ? clampf(param, 0.1f, 6.f) : 1.5f;
                e->dur = d + 2.2f; e->send = 0.55f; e->gain = gmix * st * 0.16f;
                float f = jit(830.f, 0.02f);
                const float ratio[8] = {0.5f, 1.f, 1.19f, 1.56f, 2.0f, 2.51f, 3.01f, 4.17f};
                const float amp[8] = {.12f, .5f, .3f, .22f, .3f, .2f, .14f, .09f};
                for (int k = 0; k < 8; k++) e->mode(f * jit(ratio[k], 0.008f), 2.2f / (1.f + 0.3f * k), amp[k], false);
                e->ex_kind = 1; e->ex_dur = d; e->ex_r0 = e->ex_r1 = jit(17.f, 0.06f);
                e->ex_amp = 0.3f; e->ex_jit = 0.06f; e->ex_att = 0.001f; e->ex_rel = 0.02f;
                e->drive = 0.3f;
            } break;
            case EVENT_GRAB: {
                e->dur = 0.45f; e->send = 0.2f; e->gain = gmix * st * 0.3f;
                e->noise(0.f, 0.002f, 0.018f, 0.9f, 0, jit(900.f, 0.3f), 0, 0, 0.7f);
                e->noise(0.01f, 0.02f, 0.05f, 0.25f, 1, jit(2200.f, 0.3f), 0, 0, 0.8f, 70.f);
                e->mode(jit(590.f, 0.2f), 0.12f, 0.16f); e->mode(jit(1370.f, 0.2f), 0.08f, 0.09f); e->mode(jit(2900.f, 0.2f), 0.04f, 0.04f);
                e->tone(0.f, 0.003f, 0.025f, 0.45f, 190.f, 95.f, 0.02f, 0.3f);
            } break;
            case EVENT_TICK: {
                tick_count++;
                bool tock = tick_count & 1;
                e->dur = 0.12f; e->send = 0.35f; e->gain = gmix * st * 0.3f;
                float f = (tock ? 1750.f : 2350.f) * jit(1.f, 0.02f);
                e->mode(f, 0.022f, 0.45f); e->mode(f * 0.41f, 0.03f, 0.3f); e->mode(f * 2.3f, 0.01f, 0.15f);
                e->noise(0.f, 0.0002f, 0.0012f, 0.6f, 2, 3500.f, 0, 0, 0.7f);
            } break;
            default: break;
        }
    }
};

} // namespace abyss
