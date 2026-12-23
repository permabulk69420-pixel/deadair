// One-shot physical sounds: modal resonators, shaped noise, gliding thumps and
// stick-slip exciters. Every trigger is randomised.
#pragma once
#include "control.h"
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
    static constexpr int NM = 14, NN = 3, NT = 6;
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
    bool sea = false;      // outside the hull: pos is world space
    float air_a = 1.f, air_z = 0.f, air_z2 = 0.f, dgain = 0.f;   // water between there and here
    bool placed = false;

    void begin(float sr, uint32_t seed) {
        fs = sr; rng.seed(seed); used = true; structure = false; room = true;
        delay = 0; t = 0; dur = 1; gain = 1; send = 0.3f; level = 0; nm = nn = nt = 0;
        ex_dur = 0; ex_next = 0; ex_kind = 0; pulse = 0; drive = 0; sea = false; air_z = air_z2 = 0; placed = false;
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
        // decays run as recursions, re-seeded each block, rather than exp() per sample
        float nd[NN], nk[NN], td[NT], tk[NT], gd[NT], gk[NT];
        for (int k = 0; k < nn; k++) {
            float a = std::max(t - nz[k].start, 0.f);
            nd[k] = std::exp(-a / nz[k].dec); nk[k] = std::exp(-inv / nz[k].dec);
        }
        for (int k = 0; k < nt; k++) {
            float a = std::max(t - tn[k].start, 0.f);
            td[k] = std::exp(-a / tn[k].dec); tk[k] = std::exp(-inv / tn[k].dec);
            gd[k] = std::exp(-a / tn[k].glide); gk[k] = std::exp(-inv / tn[k].glide);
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
                float env = smooth01(a / z.att) * nd[k];
                nd[k] *= nk[k];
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
                float env = smooth01(a / o.att) * td[k];
                float f = o.f1 + (o.f0 - o.f1) * gd[k];
                td[k] *= tk[k]; gd[k] *= gk[k];
                o.ph += f * inv; o.ph -= (int)o.ph;
                float sm = sinc1(o.ph);
                if (o.harm > 0.f) sm += o.harm * (sinc1(2.f * o.ph) * 0.6f + sinc1(3.f * o.ph) * 0.35f);
                y += sm * env * o.amp;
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

} // namespace abyss
