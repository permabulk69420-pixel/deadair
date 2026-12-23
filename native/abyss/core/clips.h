// Recorded clips: immutable buffers built on the main thread, played by the
// audio thread. A clip is freed only by the main thread, and only once nothing
// on the audio side holds a reference to it.
#pragma once
#include <atomic>
#include <vector>
#include <algorithm>
#include "spatial.h"

namespace abyss {

enum Route { ROUTE_RADIO = 0, ROUTE_SEA, ROUTE_COUNT };

struct Clip {
    static constexpr int PAD = 4;
    std::vector<float> d;            // PAD zeros either side
    int n = 0;
    float rate = 24000.f;
    std::atomic<int> refs{0};        // audio-side holders: queued commands + voices

    // Main thread only. Levels the clip to -20 dBFS RMS over its spoken parts
    // and holds its peaks under -8 dBFS with a look-ahead gain curve.
    static Clip *make(const int16_t *pcm, int count, int rate_hz) {
        if (!pcm || count <= 0 || rate_hz < 4000 || rate_hz > 192000) return nullptr;
        Clip *c = new Clip;
        c->n = count;
        c->rate = (float)rate_hz;
        c->d.assign(count + 2 * PAD, 0.f);
        float *x = c->d.data() + PAD;
        for (int i = 0; i < count; i++) x[i] = pcm[i] / 32768.f;

        const int w = std::max(1, rate_hz / 20);
        std::vector<double> e;
        double top = 0.0;
        for (int s = 0; s < count; s += w) {
            int m = std::min(w, count - s);
            double q = 0.0;
            for (int i = 0; i < m; i++) q += (double)x[s + i] * x[s + i];
            e.push_back(q / m);
            top = std::max(top, q / m);
        }
        double sum = 0.0;
        int used = 0;
        for (double q : e)
            if (q > top * 0.01) { sum += q; used++; }   // pauses do not count
        if (used == 0 || sum / used < 1e-9) return c;
        const float g = clampf((float)(0.1 / std::sqrt(sum / used)), 0.05f, 30.f);
        for (int i = 0; i < count; i++) x[i] *= g;

        const float ceil_ = 0.40f;
        std::vector<float> gr(count, 1.f);
        for (int i = 0; i < count; i++) {
            float a = std::fabs(x[i]);
            if (a > ceil_) gr[i] = ceil_ / a;
        }
        const float back = std::exp(-1.f / (0.004f * rate_hz));    // look-ahead
        const float fwd = std::exp(-1.f / (0.060f * rate_hz));     // recovery
        for (int i = count - 2; i >= 0; i--) gr[i] = std::min(gr[i], 1.f - (1.f - gr[i + 1]) * back);
        for (int i = 1; i < count; i++) gr[i] = std::min(gr[i], 1.f - (1.f - gr[i - 1]) * fwd);
        for (int i = 0; i < count; i++) x[i] *= gr[i];
        return c;
    }

    // 4-point Hermite read at source position p (0 <= p <= n)
    inline float read(double p) const {
        int i = (int)p;
        float f = (float)(p - i);
        const float *q = d.data() + PAD + i;
        float a = q[-1], b = q[0], c = q[1], e = q[2];
        float c1 = 0.5f * (c - a), c2 = a - 2.5f * b + 2.f * c - 0.5f * e, c3 = 0.5f * (e - a) + 1.5f * (b - c);
        return ((c3 * f + c2) * f + c1) * f + b;
    }
};

struct ClipCmd {
    Clip *clip = nullptr;            // null = stop
    uint32_t seq = 0;
    int route = 0;
    V3 pos;
    float gain = 1.f, speed = 1.f, fade = 0.f;
};

// What the game reads back.
struct ClipStatus {
    std::atomic<uint64_t> time{0};   // seq << 32 | float bits of seconds
    std::atomic<uint32_t> done{0};   // newest seq that has finished
    void publish(uint32_t seq, float secs) {
        uint32_t b;
        std::memcpy(&b, &secs, 4);
        time.store(((uint64_t)seq << 32) | b, std::memory_order_relaxed);
    }
    void finish(uint32_t seq) {
        uint32_t cur = done.load(std::memory_order_relaxed);
        while (cur < seq && !done.compare_exchange_weak(cur, seq, std::memory_order_release, std::memory_order_relaxed)) {}
    }
};

struct ClipVoice {
    Clip *clip = nullptr;
    ClipStatus *status = nullptr;
    uint32_t seq = 0;
    int route = 0;
    V3 pos;
    double p = 0.0, step = 1.0;
    float gain = 1.f, fade = 0.f, fade_in = 0.f, fade_out = 0.f;
    bool stopping = false;
    Svf hp, lp, lp2, pres;
    Spatializer sp;

    bool used() const { return clip != nullptr; }

    void release() {
        if (!clip) return;
        if (status) status->finish(seq);
        clip->refs.fetch_sub(1, std::memory_order_release);
        clip = nullptr;
    }

    // takes over the command's reference
    void start(const ClipCmd &c, ClipStatus *st, float fs) {
        clip = c.clip; status = st; seq = c.seq; route = c.route; pos = c.pos;
        gain = c.gain; p = 0.0;
        step = (double)c.speed * clip->rate / fs;
        fade = 0.f; fade_in = 1.f / (0.003f * fs); fade_out = 0.f; stopping = false;
        hp.reset(); lp.reset(); lp2.reset(); pres.reset(); sp.reset();
        if (route == ROUTE_RADIO) {
            hp.set(300.f, 0.7f, fs); lp.set(4600.f, 0.7f, fs); lp2.set(6000.f, 0.6f, fs); pres.set(2100.f, 1.0f, fs);
        } else {
            hp.set(220.f, 0.7f, fs); lp.set(3300.f, 0.6f, fs); lp2.set(4400.f, 0.6f, fs); pres.set(1600.f, 0.8f, fs);
        }
    }

    void stop(float seconds, float fs) {
        float f = 1.f / (std::max(seconds, 0.008f) * fs);
        fade_out = std::max(fade_out, f);
        stopping = true;
    }

    // mono, level-matched; returns false once finished (the block is still valid)
    bool render(float *out, int n) {
        bool alive = true;
        for (int i = 0; i < n; i++) {
            float v = 0.f;
            if (alive) {
                if (p >= clip->n) alive = false;
                else {
                    fade = std::min(1.f, fade + fade_in);
                    if (stopping) {
                        fade_in = 0.f;
                        fade -= fade_out;
                        if (fade <= 0.f) { fade = 0.f; alive = false; }
                    }
                    double left = (clip->n - p) / step;   // output samples to go
                    float tail = clampf((float)left / 192.f, 0.f, 1.f);
                    v = clip->read(p) * gain * fade * tail;
                    p += step;
                }
            }
            out[i] = v;
        }
        return alive;
    }

    float seconds() const { return clip ? (float)(std::min(p, (double)clip->n) / clip->rate) : 0.f; }

    // the colour of the route, applied in place
    void colour(float *x, int n) {
        for (int i = 0; i < n; i++) {
            float v = x[i] + 1e-18f;
            float y = lp2.lp(lp.lp(hp.hp(v)));
            x[i] = y + (route == ROUTE_RADIO ? 0.3f : 0.55f) * pres.bp(y);
        }
        if (!finitef(x[n - 1])) {
            hp.reset(); lp.reset(); lp2.reset(); pres.reset();
            std::memset(x, 0, sizeof(float) * n);
        }
    }
};

} // namespace abyss
