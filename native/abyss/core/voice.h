// The two voices: the thing outside (a physically-modelled throat) and the
// player's valve oscillator.
#pragma once
#include "dsp.h"

namespace abyss {

// Band-limited glottal flow derivative, several open quotients x several
// harmonic limits. Built once on the main thread.
struct GlottalTables {
    static constexpr int N = 2048, NOQ = 4, NMIP = 5;
    static constexpr int HARM[NMIP] = {160, 80, 40, 20, 10};
    float t[NOQ][NMIP][N + 1];
    GlottalTables() {
        const float oq[NOQ] = {0.34f, 0.48f, 0.64f, 0.82f};
        double raw[N];
        double cs[N], sn[N];
        for (int i = 0; i < N; i++) {
            cs[i] = std::cos(2.0 * 3.141592653589793 * i / N);
            sn[i] = std::sin(2.0 * 3.141592653589793 * i / N);
        }
        for (int q = 0; q < NOQ; q++) {
            double tp = oq[q] * 0.64, tn = oq[q] * 0.36;
            for (int i = 0; i < N; i++) {
                double x = (double)i / N, d = 0.0;
                if (x < tp) d = 0.5 * 3.141592653589793 / tp * std::sin(3.141592653589793 * x / tp);
                else if (x < tp + tn) d = -0.5 * 3.141592653589793 / tn * std::sin(0.5 * 3.141592653589793 * (x - tp) / tn);
                raw[i] = d;
            }
            double a[HARM[0] + 1], b[HARM[0] + 1];
            for (int h = 1; h <= HARM[0]; h++) {
                double sa = 0, sb = 0;
                for (int i = 0; i < N; i++) { int j = (int)(((long)h * i) % N); sa += raw[i] * cs[j]; sb += raw[i] * sn[j]; }
                a[h] = 2.0 * sa / N; b[h] = 2.0 * sb / N;
            }
            double norm = 1.0;
            for (int m = 0; m < NMIP; m++) {
                int K = HARM[m];
                double e = 0;
                for (int i = 0; i < N; i++) {
                    double v = 0;
                    for (int h = 1; h <= K; h++) {
                        double taper = 0.5 + 0.5 * std::cos(3.141592653589793 * h / (K + 1.0));
                        taper = std::sqrt(taper);
                        int j = (int)(((long)h * i) % N);
                        v += taper * (a[h] * cs[j] + b[h] * sn[j]);
                    }
                    t[q][m][i] = (float)v;
                    e += v * v;
                }
                if (m == 0) norm = 1.0 / std::sqrt(e / N + 1e-12);
                for (int i = 0; i < N; i++) t[q][m][i] *= (float)norm;
                t[q][m][N] = t[q][m][0];
            }
        }
    }
    static const GlottalTables &get() { static const GlottalTables g; return g; }
    // ph in [0,1); oqf 0..NOQ-1; mipf 0..NMIP-1 (higher = fewer harmonics)
    inline float read(float ph, float oqf, float mipf) const {
        int q = (int)oqf; if (q > NOQ - 2) q = NOQ - 2;
        float fq = oqf - q;
        int m = (int)mipf; if (m > NMIP - 2) m = NMIP - 2;
        float fm = mipf - m;
        float x = ph * N; int i = (int)x; if (i >= N) i = N - 1; float fx = x - i;
        auto r = [&](int qq, int mm) { return t[qq][mm][i] + (t[qq][mm][i + 1] - t[qq][mm][i]) * fx; };
        float lo = lerpf(r(q, m), r(q, m + 1), fm);
        float hi = lerpf(r(q + 1, m), r(q + 1, m + 1), fm);
        return lerpf(lo, hi, fq);
    }
};
constexpr int GlottalTables::HARM[GlottalTables::NMIP];

inline float polyblep(float t, float dt) {
    if (t < dt) { t /= dt; return t + t - t * t - 1.f; }
    if (t > 1.f - dt) { t = (t - 1.f) / dt; return t * t + t + t + 1.f; }
    return 0.f;
}

// The console's waveform, a function of phase so the creature can steal it.
// tone 0: warm sine with a little 2nd/3rd. tone 1: ring-modulated reed.
inline float console_wave(float ph, float dt, float tone, float drift_ph) {
    float s = sinc1(ph);
    float clean = s + 0.075f * sinc1(2.f * ph + 0.12f) + 0.035f * sinc1(3.f * ph + 0.31f);
    if (tone <= 0.001f) return clean;
    float p2 = ph + 0.5f; if (p2 >= 1.f) p2 -= 1.f;
    float saw = 2.f * p2 - 1.f - polyblep(p2, dt);
    float reed = saw * (0.62f + 0.55f * sinc1(3.f * ph + drift_ph)) +
                 0.42f * s * sinc1(7.f * ph + drift_ph * 1.7f) + 0.55f * s;
    reed = reed * 1.5f / (1.f + std::fabs(reed) * 0.8f);
    float t = tone * tone * 0.4f + tone * 0.6f;
    return lerpf(clean, reed * 0.95f, t);
}

// ---------------------------------------------------------------------------
struct CreatureVoice {
    struct Params { bool on; float p, loud, growl, breath, tone, borrow, player_tone; };

    float fs = 48000.f;
    Rng rng;
    // pitch & gesture
    Smooth sp, sloud, sgrowl, sbreath, stone, sborrow, sptone;
    float env = 0.f;                // amplitude envelope
    bool gate = false;
    float note_t = 0.f, rel_t = 0.f;
    Wander drift, beat_w, vow_w, vow_w2, vib_w, whistle_w, oq_w;
    float vib_ph = 0.f, vib_rate = 4.6f;
    // oscillators
    float ph1 = 0.f, ph2 = 0.37f, f_cur = 130.f, f_inc = 0.f;
    float jit = 0.f, shim = 1.f;
    int cyc = 0;
    // noise
    OnePole br_hp, br_lp, rough_lp;
    // tract
    static constexpr int NF = 5;
    Svf form[NF];
    Svf whistle, body1, body2;
    float fz[NF] = {300, 700, 2000, 2800, 3600};
    float fg[NF] = {1, .5f, .2f, .1f, .05f};
    float fg_t[NF] = {1, .5f, .2f, .1f, .05f};
    OnePole low;
    DcBlock dc1, dc2;
    Svf hp_out;
    float rms_env = 0.04f, norm = 1.f, norm_cur = 1.f;
    float oqf = 2.f, mipf = 0.f;
    int ctl = 0;
    float out_gain = 0.f;

    void init(float sr, uint32_t seed) {
        fs = sr; rng.seed(seed);
        GlottalTables::get();
        sp.snap(0.5f); sloud.snap(0.f); sgrowl.snap(0.f); sbreath.snap(0.f); stone.snap(0.3f); sborrow.snap(0.f); sptone.snap(0.f);
        drift.init(rng, 1.3f); beat_w.init(rng, 0.23f); vow_w.init(rng, 0.8f); vow_w2.init(rng, 1.7f);
        vib_w.init(rng, 0.7f); whistle_w.init(rng, 0.45f); oq_w.init(rng, 0.8f);
        br_hp.set(600.f, fs); br_lp.set(2900.f, fs); rough_lp.set(85.f, fs);
        dc1.set(30.f, fs); dc2.set(30.f, fs); hp_out.set(72.f, 0.7f, fs);
    }

    bool active() const { return gate || env > 1e-4f; }

    static float base_hz(float p) { return 65.4f * std::pow(2.f, 2.5f * clampf(p, 0.f, 1.f)); }

    void note_on() {
        note_t = 0.f; rel_t = 0.f;
        vib_rate = rng.range(4.1f, 5.3f);
        if (env < 0.02f) {
            sp.snap(sp.t);
            vow_w.init(rng, rng.range(0.6f, 1.1f));
            whistle_w.init(rng, rng.range(0.3f, 0.7f));
            sloud.snap(sloud.t); stone.snap(stone.t); sgrowl.snap(sgrowl.t); sbreath.snap(sbreath.t); sborrow.snap(sborrow.t);
        }
    }

    // vowel table: dark-to-bright. Formant Hz and linear gains.
    static void vowel(float v, float *f, float *g) {
        static const float F[5][NF] = {
            {270, 610, 2100, 2750, 3500},   // oo
            {400, 750, 2300, 2900, 3650},   // oh
            {660, 1040, 2350, 3050, 3900},  // ah
            {480, 1580, 2400, 3150, 4000},  // eh
            {290, 1950, 2650, 3300, 4200},  // ee
        };
        static const float G[5][NF] = {
            {1.00f, 0.34f, 0.07f, 0.045f, 0.02f},
            {1.00f, 0.55f, 0.10f, 0.07f, 0.03f},
            {1.00f, 0.74f, 0.23f, 0.15f, 0.07f},
            {0.95f, 0.52f, 0.33f, 0.18f, 0.08f},
            {0.90f, 0.32f, 0.36f, 0.20f, 0.09f},
        };
        v = clampf(v, 0.f, 3.999f);
        int i = (int)v; float t = v - i;
        for (int k = 0; k < NF; k++) { f[k] = lerpf(F[i][k], F[i + 1][k], t); g[k] = lerpf(G[i][k], G[i + 1][k], t); }
    }

    void control(const Params &p, float dt) {
        sp.t = clampf(p.p, 0.f, 1.f); sloud.t = clampf(p.loud, 0.f, 1.f);
        sgrowl.t = clampf(p.growl, 0.f, 1.f); sbreath.t = clampf(p.breath, 0.f, 1.f);
        stone.t = clampf(p.tone, 0.f, 1.f); sborrow.t = clampf(p.borrow, 0.f, 1.f);
        sptone.t = clampf(p.player_tone, 0.f, 1.f);
        if (p.on && !gate) { note_on(); }
        gate = p.on;
        sp.step(dt, 0.028f); sloud.step(dt, 0.04f); sgrowl.step(dt, 0.06f);
        sbreath.step(dt, 0.06f); stone.step(dt, 0.08f); sborrow.step(dt, 0.1f); sptone.step(dt, 0.05f);
        if (gate) note_t += dt; else rel_t += dt;

        // pitch gesture, in cents
        float cents = 0.f;
        // scoop from below, overshoot, settle
        float a = note_t;
        cents += -130.f * std::exp(-a / 0.045f) + 55.f * std::exp(-((a - 0.14f) * (a - 0.14f)) / (0.055f * 0.055f));
        if (!gate) cents -= 170.f * smooth01(rel_t / 0.22f);
        float vib_depth = smooth01((note_t - 0.55f) / 1.2f) * (20.f + 9.f * vib_w.tick(rng, dt));
        vib_ph += dt * (vib_rate + 0.35f * vib_w.p1);
        if (vib_ph > 1.f) vib_ph -= 1.f;
        cents += vib_depth * sinc1(vib_ph);
        cents += 7.f * drift.tick(rng, dt);
        float f0 = base_hz(sp.v) * std::pow(2.f, cents / 1200.f);
        f_inc = (f0 - f_cur) / 32.f;

        // glottis: louder = more pressed (brighter), breathy = longer open
        float o = 2.05f - 1.5f * sloud.v + 1.4f * sbreath.v - 0.55f * stone.v + 0.5f * oq_w.tick(rng, dt);
        if (!gate) o += rel_t * 5.f;
        oqf += (clampf(o, 0.f, 3.f) - oqf) * 0.12f;
        float lim = 0.42f * fs / (f0 * 1.05f);
        mipf = clampf(std::log2(160.f / lim) + 1.f, 0.f, 4.f);

        // mouth: opens at onset, closes at release
        float open = smooth01(0.25f + note_t / 0.23f);
        if (!gate) open *= 1.f - 0.6f * smooth01(rel_t / 0.2f);
        float w1 = vow_w.tick(rng, dt), w2 = vow_w2.tick(rng, dt);
        float v = 4.f * clampf(0.06f + 0.46f * stone.v + 0.14f * sp.v + 0.30f * w1 + 0.09f * w2 + 0.22f * (open - 1.f) + 0.08f, 0.f, 1.f);
        float tf[NF], tg[NF];
        vowel(v, tf, tg);
        // a big animal: long tract, shifted down; F1 never sits below the note
        const float scale = 0.90f;
        for (int k = 0; k < NF; k++) {
            float hz = tf[k] * scale * (1.f + 0.07f * w2 * (k & 1 ? -1.f : 1.f) + 0.06f * w1);
            if (k == 0) { hz *= 0.62f + 0.38f * open; if (hz < f0 * 1.08f) hz = f0 * 1.08f; }
            if (k == 1 && hz < f0 * 2.05f) hz = f0 * 2.05f;
            fz[k] += (hz - fz[k]) * 0.07f;
            float gg = tg[k] * (k >= 2 ? (0.35f + 0.65f * open) * (0.8f + 1.4f * sloud.v) : 1.f);
            fg_t[k] = gg;
            const float bw[NF] = {55.f, 65.f, 95.f, 140.f, 200.f};
            float q = fz[k] / (bw[k] * (1.f + 1.1f * sbreath.v));
            form[k].set(fz[k], q, fs);
        }
        // wandering narrow "whistle" resonance: the whale in it
        float wh = 1250.f * std::pow(2.f, 0.95f * whistle_w.tick(rng, dt)) * (0.85f + 0.4f * sp.v);
        whistle.set(wh, 24.f, fs);
        // fixed wooden body resonances: the cello in it
        body1.set(232.f, 7.f, fs); body2.set(455.f, 9.f, fs);
        low.set(clampf(f0 * 2.2f, 170.f, 700.f), fs);

        // loudness levelling so formant/harmonic coincidences don't jump out
        if (gate && note_t > 0.05f) {
            float want = std::pow(0.2f / (std::sqrt(rms_env) + 1e-5f), 0.75f);
            norm += (clampf(want, 0.2f, 5.f) - norm) * (1.f - std::exp(-dt / 0.12f));
        }
    }

    // writes mono; nominal RMS ~0.2 at loud = 1
    void process(const Params &p, float *out, int n) {
        const GlottalTables &gt = GlottalTables::get();
        const float inv = 1.f / fs;
        for (int i = 0; i < n; i++) {
            if (ctl == 0) {
                control(p, 32.f * inv);
                ctl = 32;
            }
            ctl--;
            // envelope: ~75 ms attack, ~110 ms release
            float target = gate ? 1.f : 0.f;
            env += (target - env) * (gate ? 34.f : 24.f) * inv;
            if (!gate && env < 1e-4f) env = 0.f;
            if (env <= 0.f && !gate) { out[i] = 0.f; continue; }

            f_cur += f_inc;
            float growl = sgrowl.v;
            // period doubling: alternate cycles long/short and strong/weak
            float alt = (cyc & 1) ? 1.f : -1.f;
            float dph = f_cur * inv * (1.f + jit + alt * 0.045f * growl);
            ph1 += dph;
            if (ph1 >= 1.f) {
                ph1 -= 1.f; cyc++;
                jit = jit * 0.4f + rng.bi() * (0.0042f + 0.010f * growl * growl);
                shim = 1.f + rng.bi() * (0.05f + 0.09f * growl);
            }
            float beat = 0.9f + 0.7f * beat_w.p1 + 0.6f * beat_w.p2 * beat_w.ph + f_cur * 0.0028f;
            ph2 += (f_cur + beat) * inv;
            if (ph2 >= 1.f) ph2 -= 1.f;

            float g1 = gt.read(ph1, oqf, mipf) * shim * (1.f - alt * 0.5f * growl);
            float g2 = gt.read(ph2, clampf(oqf + 0.6f, 0.f, 3.f), mipf);
            float src = g1 + 0.42f * g2;

            float borrow = sborrow.v;
            float cw = 0.f;
            if (borrow > 0.001f) {
                float ptone = sptone.v;
                cw = console_wave(ph1, dph, ptone, 0.1f) + 0.35f * console_wave(ph2 * 2.f - std::floor(ph2 * 2.f), dph * 2.f, ptone, 0.3f);
                src = src * (1.f - 0.65f * borrow) + cw * borrow * 1.1f;
            }
            // breath: turbulence gated by the glottal opening
            float nz = br_lp.lp(br_hp.hp(rng.bi()));
            float open_gate = 0.4f + 0.6f * std::max(0.f, sinc1(ph1 * 0.75f));
            float br = nz * open_gate * (0.08f + 1.05f * sbreath.v * sbreath.v + 0.10f * growl);
            src += br;
            // growl: subharmonic AM and slow flapping of loose tissue
            if (growl > 0.001f) {
                float sub3 = ((cyc % 3) + ph1) / 3.f;
                float rough = rough_lp.lp(rng.bi()) * 9.f;
                float am = 1.f + growl * (0.55f * sinc1(sub3) + 0.18f * clampf(rough, -1.f, 1.f));
                src *= am;
            }

            // vocal tract
            float y = 0.f;
            for (int k = 0; k < NF; k++) {
                fg[k] += (fg_t[k] - fg[k]) * 0.002f;
                y += form[k].bp(src) * fg[k] * (k == 0 ? 1.9f : (k == 1 ? 2.2f : 2.6f));
            }
            y += whistle.bp(src) * 1.5f * (0.45f + 0.55f * stone.v);
            y += body1.bp(src) * 0.35f + body2.bp(src) * 0.3f;
            y += low.lp(src) * 0.22f;
            y += br * 0.04f;
            if (borrow > 0.001f) y += cw * borrow * 0.45f;

            // throat saturation: asymmetric, gives even harmonics that carry on small speakers
            y = dc1.tick(y * 0.85f);
            float drive = 1.1f + 1.6f * sloud.v + 1.4f * growl;
            float x = y * drive + 0.22f;
            float sat = x / std::sqrt(1.f + x * x) - 0.22f / std::sqrt(1.f + 0.0484f);
            sat = hp_out.hp(dc2.tick(sat / std::sqrt(drive)));

            rms_env += (sat * sat - rms_env) * (25.f * inv);
            norm_cur += (norm - norm_cur) * 0.002f;
            float loud = sloud.v;
            float lg = loud * std::sqrt(loud + 0.0001f) * 0.65f + loud * 0.35f;
            float e = env * env * (3.f - 2.f * env);
            float o = sat * norm_cur * e * lg;
            if (!finitef(o)) { reset_filters(); o = 0.f; }
            out[i] = o;
        }
    }

    void reset_filters() {
        for (int k = 0; k < NF; k++) form[k].reset();
        whistle.reset(); body1.reset(); body2.reset(); low.reset(); dc1.reset(); dc2.reset(); hp_out.reset();
        br_hp.reset(); br_lp.reset(); rough_lp.reset();
        rms_env = 0.04f; norm = norm_cur = 1.f; f_cur = base_hz(sp.v); f_inc = 0.f;
    }
};

// ---------------------------------------------------------------------------
struct ConsoleVoice {
    float fs = 48000.f;
    Rng rng;
    float p = 0.5f, tone = 0.f, env = 0.f, power = 1.f;
    float ph = 0.f, ring_ph = 0.f;
    Wander drift, flutter;
    bool was_on = false;
    float thump_t = 10.f, thump_amp = 0.f;
    Svf box_hp, res1, res2, box_lp;
    float f_cur = 200.f;
    int ctl = 0;
    float f_t = 200.f, gain_t = 1.f, gain = 1.f, drift_v = 0.f;

    void init(float sr, uint32_t seed) {
        fs = sr; rng.seed(seed);
        drift.init(rng, 2.1f); flutter.init(rng, 7.f);
        box_hp.set(105.f, 0.9f, fs);
        res1.set(430.f, 2.2f, fs);
        res2.set(1750.f, 3.0f, fs);
        box_lp.set(5200.f, 0.7f, fs);
    }
    static float base_hz(float p) { return 130.8f * std::pow(2.f, 2.5f * clampf(p, 0.f, 1.f)); }

    // nominal RMS ~0.3
    void process(bool on, float p_t, float tone_t, float power_t, float *out, int n) {
        const float inv = 1.f / fs;
        if (on && !was_on) {
            if (env < 0.05f) { p = p_t; f_cur = base_hz(p); }
            thump_t = 0.f; thump_amp = rng.range(0.8f, 1.1f);
        }
        was_on = on;
        if (!on && env < 1e-5f && thump_t > 0.3f) { env = 0.f; for (int i = 0; i < n; i++) out[i] = 0.f; p = p_t; tone = tone_t; return; }
        for (int i = 0; i < n; i++) {
            if (ctl == 0) {
                ctl = 16;
                float dt = 16.f * inv;
                p += (clampf(p_t, 0.f, 1.f) - p) * (1.f - std::exp(-dt / 0.015f));
                tone += (clampf(tone_t, 0.f, 1.f) - tone) * (1.f - std::exp(-dt / 0.03f));
                power += (clampf(power_t, 0.f, 1.f) - power) * (1.f - std::exp(-dt / 0.08f));
                float sag = power < 0.25f ? (0.25f - power) * 4.f : 0.f;   // 0..1
                float dv = drift.tick(rng, dt), fl = flutter.tick(rng, dt);
                f_t = base_hz(p) * std::pow(2.f, (4.f * dv + 1.5f * fl + sag * (-180.f + 45.f * fl)) / 1200.f);
                gain_t = (1.f - 0.7f * sag) * (1.f + 0.035f * fl + sag * 0.25f * fl);
                drift_v = dv;
            }
            ctl--;
            f_cur += (f_t - f_cur) * 0.02f;
            gain += (gain_t - gain) * 0.01f;
            float dph = f_cur * inv;
            ph += dph; if (ph >= 1.f) ph -= 1.f;
            ring_ph += 0.37f * inv; if (ring_ph >= 1.f) ring_ph -= 1.f;
            env += ((on ? 1.f : 0.f) - env) * (on ? 110.f : 45.f) * inv;
            float w = console_wave(ph, dph, tone, ring_ph + 0.05f * drift_v);
            w += rng.bi() * (0.006f + 0.02f * tone);
            w *= env * gain;
            // valve stage
            float x = w * 0.9f + 0.12f;
            w = (x / std::sqrt(1.f + 0.6f * x * x) - 0.12f / std::sqrt(1.f + 0.6f * 0.0144f));
            if (thump_t < 0.3f) {
                float e = std::exp(-thump_t / 0.022f) * (1.f - std::exp(-thump_t / 0.0015f));
                w += thump_amp * 0.35f * e * (sinc1(thump_t * 118.f) + 0.25f * rng.bi() * std::exp(-thump_t / 0.004f));
                thump_t += inv;
            }
            // small wooden speaker box
            float y = box_hp.hp(w);
            y = y * 0.82f + res1.bp(y) * 0.35f + res2.bp(y) * (0.16f + 0.2f * tone);
            y = box_lp.lp(y);
            if (!finitef(y)) { box_hp.reset(); res1.reset(); res2.reset(); box_lp.reset(); y = 0.f; }
            out[i] = y * 0.42f;
        }
    }
};

} // namespace abyss
