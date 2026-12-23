// Additive voices: slow pads and single notes for the music layer, and the
// enormous tonal call. Plus the slots that drive the animal throats.
#pragma once
#include "control.h"
#include "spatial.h"
#include "voice.h"

namespace abyss {

struct PadVoice {
    static constexpr int NP = 24;
    bool used = false, sea = false;
    float t = 0, att = 1, hold = 1, rel = 1, gain = 1, send = 0.8f, pan = 0.f;
    float bend = 0.f, bend_at = 0.f, bend_len = 1.f;   // a slow move to a second chord
    float amrate = 0.f, am = 0.f, amph = 0.f;
    int n = 0;
    float hz[NP], hz2[NP], amp[NP], ph[NP], wob[NP], wph[NP];
    float env_z = 0.f;
    V3 pos;
    Spatializer sp;
    float air_z = 0.f;

    void begin() {
        used = true; sea = false; t = 0; n = 0; bend = 0; am = 0; amph = 0; env_z = 0; air_z = 0; pan = 0; sp.reset();
    }
    void part(float f, float a, float f2, Rng &r) {
        if (n >= NP) return;
        hz[n] = f; hz2[n] = f2 > 0 ? f2 : f; amp[n] = a; ph[n] = r.uni(); wph[n] = r.uni(); wob[n] = r.range(0.07f, 0.45f); n++;
    }
    float length_s() const { return att + hold + rel; }

    // mono, adds nothing; returns false once finished
    bool render(float *out, int cnt, float fs) {
        float inv = 1.f / fs, dt = cnt * inv;
        auto env_at = [&](float a) {
            if (a < att) return smooth01(a / att);
            if (a < att + hold) return 1.f;
            return smooth01(1.f - (a - att - hold) / rel);
        };
        float e1 = env_at(t + dt), e0 = env_z;
        float k = bend_len > 0.f ? smooth01((t - bend_at) / bend_len) : 0.f;
        for (int i = 0; i < cnt; i++) out[i] = 0.f;
        for (int p = 0; p < n; p++) {
            wph[p] += wob[p] * dt; if (wph[p] >= 1.f) wph[p] -= 1.f;
            float f = lerpf(hz[p], hz2[p], k);
            float a = amp[p] * (0.75f + 0.25f * sinc1(wph[p]));
            float inc = f * (1.f + 0.0016f * sinc1(wph[p] * 2.f + 0.3f)) * inv;
            if (f > fs * 0.45f) continue;
            float q = ph[p];
            for (int i = 0; i < cnt; i++) { out[i] += sinc1(q) * a; q += inc; q -= (int)q; }
            ph[p] = q;
        }
        float ed = (e1 - e0) / cnt;
        for (int i = 0; i < cnt; i++) {
            float m = 1.f;
            if (am > 0.f) { amph += amrate * inv; amph -= (int)amph; m = 1.f - am * (0.5f + 0.5f * sinc1(amph)); }
            out[i] *= e0 * m * gain;
            e0 += ed;
        }
        env_z = e1;
        t += dt;
        if (!finitef(out[cnt - 1])) { used = false; for (int i = 0; i < cnt; i++) out[i] = 0.f; }
        if (t >= length_s() && env_z <= 0.f) used = false;
        return used;
    }
};

// ---------------------------------------------------------------------------
struct Note { float t0, dur, p0, p1, loud, growl, tone; };

struct Song { const Note *notes; int count; float breath; };

inline const Song &whale_song(int i) {
    static const Note a[] = {{0.0f, 2.6f, .46f, .68f, .80f, .05f, .30f}, {3.4f, 1.1f, .72f, .60f, .60f, .0f, .55f},
                             {5.2f, 3.8f, .55f, .30f, .85f, .08f, .22f}, {10.0f, 3.0f, .34f, .62f, .60f, .0f, .40f}};
    static const Note b[] = {{0.0f, 1.0f, .80f, .92f, .65f, .0f, .70f}, {1.5f, 0.9f, .78f, .94f, .55f, .0f, .70f},
                             {3.0f, 4.6f, .90f, .52f, .80f, .05f, .45f}, {8.6f, 1.0f, .62f, .76f, .55f, .0f, .60f},
                             {10.0f, 4.2f, .74f, .42f, .70f, .0f, .30f}};
    static const Note c[] = {{0.0f, 5.0f, .20f, .30f, .85f, .22f, .12f}, {6.0f, 5.5f, .34f, .16f, .90f, .25f, .10f},
                             {13.0f, 4.0f, .18f, .44f, .70f, .10f, .25f}};
    static const Note d[] = {{0.0f, 3.4f, .55f, .55f, .60f, .0f, .35f}, {3.9f, 3.4f, .66f, .66f, .70f, .0f, .45f},
                             {7.8f, 5.0f, .62f, .48f, .80f, .0f, .30f}, {13.6f, 1.4f, .50f, .80f, .45f, .0f, .60f}};
    static const Song s[4] = {{a, 4, .15f}, {b, 5, .12f}, {c, 3, .28f}, {d, 4, .10f}};
    return s[((i % 4) + 4) % 4];
}
inline const Song &seeker_call_song() {
    static const Note a[] = {{0.0f, 0.55f, .12f, .46f, .80f, .65f, .5f}, {0.7f, 0.5f, .20f, .52f, .80f, .7f, .55f},
                             {1.45f, 2.3f, .60f, .14f, .95f, .55f, .35f}};
    static const Song s = {a, 3, .35f};
    return s;
}

struct CreatureSlot {
    CreatureVoice voice;
    const Song *song = nullptr;
    float t = 0.f, gain = 1.f, air_z = 0.f, p_off = 0.f;
    V3 pos;
    Spatializer sp;
    bool used = false;

    void start(const Song &s, V3 p, float g, float off) {
        song = &s; t = 0.f; pos = p; gain = g; p_off = off; used = true; air_z = 0.f; sp.reset();
    }

    bool render(float *out, int n, float fs) {
        CreatureVoice::Params vp{false, 0.4f, 0.f, 0.f, song->breath, 0.3f};
        float end = 0.f;
        for (int i = 0; i < song->count; i++) {
            const Note &q = song->notes[i];
            end = std::max(end, q.t0 + q.dur);
            if (t >= q.t0 && t < q.t0 + q.dur) {
                float u = (t - q.t0) / q.dur;
                vp.on = true; vp.p = q.p0 + (q.p1 - q.p0) * smooth01(u) + p_off;
                vp.loud = q.loud; vp.growl = q.growl; vp.tone = q.tone;
            } else if (t >= q.t0 + q.dur && t < q.t0 + q.dur + 0.5f) {
                // hold the colour of the note while it dies away
                vp.p = q.p1 + p_off; vp.loud = q.loud; vp.growl = q.growl; vp.tone = q.tone;
            }
        }
        voice.process(vp, out, n);
        for (int i = 0; i < n; i++) out[i] *= gain;
        t += n / fs;
        if (t > end + 0.8f && !voice.active()) used = false;
        return used;
    }
};

} // namespace abyss
