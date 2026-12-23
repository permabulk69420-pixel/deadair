// Binaural rendering in a small glass-and-steel cabin: spherical-head ITD (Woodworth),
// Brown-Duda head shadow, pinna echo for elevation/rear, six early reflections.
// Also the feedback delay network used for the cabin and for the open sea.
#pragma once
#include "vec.h"
#include "mix.h"

namespace abyss {

constexpr float HULL_R = 1.05f, HULL_H = 2.4f, HEAD_A = 0.0875f;

struct Listener {
    V3 pos{0.f, 1.6f, 0.f}, right{1.f, 0.f, 0.f}, up{0.f, 1.f, 0.f}, fwd{0.f, 0.f, -1.f};
};

struct Spatializer {
    static constexpr int NR = 4;
    struct Set {
        float dl = 1, dr = 1, b0l = 1, b1l = 0, a1l = 0, b0r = 1, b1r = 0, a1r = 0;
        float g = 0, rear = 1, pd = 4, pg = 0;
        float rd[NR] = {1, 1, 1, 1}, rl[NR] = {0}, rr[NR] = {0};
    };
    Delay<4096> d;
    Set cur, tgt;
    float zl = 0, zr = 0, xl = 0, xr = 0, lpl = 0, lpr = 0, rlp = 0, rrp = 0;
    Delay<64> pl, pr;
    bool fresh = true;
    int quiet = 0;

    void reset() { d.reset(); pl.reset(); pr.reset(); zl = zr = xl = xr = lpl = lpr = rlp = rrp = 0; fresh = true; quiet = 0; }

    // room = false: a far source with no reflections and no distance law
    void update(V3 src, const Listener &L, float fs, bool room, float gain_mul) {
        V3 rel = src - L.pos;
        float dist = length(rel);
        V3 dir = dist > 1e-4f ? rel * (1.f / dist) : L.fwd;
        float x = clampf(dot(dir, L.right), -1.f, 1.f);
        float fwd = clampf(dot(dir, L.fwd), -1.f, 1.f);
        float el = clampf(dot(dir, L.up), -1.f, 1.f);
        float lat = std::asin(x);
        float itd = HEAD_A / SOUND_C * (std::fabs(lat) + std::fabs(x)) * fs;
        tgt.dl = 1.f + (x > 0 ? itd : 0.f);
        tgt.dr = 1.f + (x < 0 ? itd : 0.f);
        const float w0 = SOUND_C / HEAD_A;
        float norm = 1.f / (w0 + fs);
        for (int e = 0; e < 2; e++) {
            float c = e == 0 ? -x : x;
            float th = std::acos(clampf(c, -1.f, 1.f)) * 180.f / PI;
            float alpha = 1.05f + 0.95f * std::cos(th / 150.f * PI);
            float b0 = (w0 + alpha * fs) * norm, b1 = (w0 - alpha * fs) * norm, a1 = (w0 - fs) * norm;
            if (e == 0) { tgt.b0l = b0; tgt.b1l = b1; tgt.a1l = a1; }
            else { tgt.b0r = b0; tgt.b1r = b1; tgt.a1r = a1; }
        }
        float back = smooth01(-fwd * 0.9f + 0.15f);
        float fc = lerpf(19000.f, 3000.f, back);
        tgt.rear = 1.f - std::exp(-TAU * clampf(fc, 100.f, fs * 0.45f) / fs);
        tgt.pd = (70e-6f + 60e-6f * (1.f - el) + 130e-6f * back) * fs;
        tgt.pg = -(0.20f + 0.24f * back + 0.08f * clampf(-el, 0.f, 1.f));
        float dg = room ? 1.4f / (0.4f + dist) : 1.f;
        tgt.g = dg * gain_mul * (1.f - 0.06f * back);

        if (room) {
            V3 h{src.x, 0.f, src.z};
            float rs = length(h);
            V3 u = rs > 0.02f ? h * (1.f / rs) : V3{0.f, 0.f, -1.f};
            if (rs > HULL_R) { rs = HULL_R; }
            V3 base = u * rs; base.y = src.y;
            V3 img[NR];
            img[0] = {src.x, -src.y, src.z};
            img[1] = {src.x, 2.f * HULL_H - src.y, src.z};
            img[2] = base + u * (2.f * (HULL_R - rs) + 0.02f);
            img[3] = base - u * (2.f * (HULL_R + rs));
            const float coef[NR] = {0.6f, 0.65f, 0.85f, 1.0f};
            float direct = dist / SOUND_C * fs;
            float rg = db(mix::ROOM_REFLECT_DB) * gain_mul;
            for (int i = 0; i < NR; i++) {
                V3 r = img[i] - L.pos;
                float di = length(r);
                V3 rdir = di > 1e-4f ? r * (1.f / di) : L.fwd;
                float lr = clampf(dot(rdir, L.right), -1.f, 1.f) * 0.85f;
                float g = coef[i] * rg * 1.4f / (0.4f + di);
                if (dot(rdir, L.fwd) < 0) g *= 0.85f;
                tgt.rl[i] = g * std::sqrt(0.5f * (1.f - lr));
                tgt.rr[i] = g * std::sqrt(0.5f * (1.f + lr));
                tgt.rd[i] = clampf(di / SOUND_C * fs - direct + 1.f + (i + 1) * 3.f, 1.f, 4000.f);
            }
        }
        if (fresh) { cur = tgt; fresh = false; }
    }

    // the per-sample work; without a room only the first block of settings moves
    template <bool ROOM>
    void run(const float *in, float *outl, float *outr, int n, Set &s, float *cp, const float *dp) {
        constexpr int M = ROOM ? sizeof(Set) / sizeof(float) : 12;
        float XL = xl, XR = xr, ZL = zl, ZR = zr, LL = lpl, LR = lpr, RL = rlp, RR = rrp;
        for (int i = 0; i < n; i++) {
            d.write(in[i]);
            float a = d.read(s.dl), b = d.read(s.dr);
            float yl = s.b0l * a + s.b1l * XL - s.a1l * ZL; XL = a; ZL = yl;
            float yr = s.b0r * b + s.b1r * XR - s.a1r * ZR; XR = b; ZR = yr;
            pl.write(yl); pr.write(yr);
            yl += s.pg * pl.read(s.pd); yr += s.pg * pr.read(s.pd);
            LL += s.rear * (yl - LL); LR += s.rear * (yr - LR);
            float ol = LL * s.g * 1.15f, orr = LR * s.g * 1.15f;
            if (ROOM) {
                float sl = 0, sr = 0;
                for (int r = 0; r < NR; r++) {
                    float t = d.read(s.rd[r]);
                    sl += t * s.rl[r]; sr += t * s.rr[r];
                }
                RL += 0.55f * (sl - RL); RR += 0.55f * (sr - RR);
                ol += RL; orr += RR;
            }
            outl[i] += ol; outr[i] += orr;
            for (int j = 0; j < M; j++) cp[j] += dp[j];
        }
        xl = XL; xr = XR; zl = ZL; zr = ZR; lpl = LL; lpr = LR; rlp = RL; rrp = RR;
    }

    // in: mono block; adds to outl/outr
    void process(const float *in, float *outl, float *outr, int n, bool room) {
        float peak = 0.f;
        for (int i = 0; i < n; i++) peak = std::max(peak, std::fabs(in[i]));
        if (peak < 1e-6f) {
            if (quiet >= 4800 * 4) { cur = tgt; return; }   // ring-out done
            quiet += n;
        } else {
            quiet = 0;
        }
        float k = 1.f / n;
        Set s = cur, ds;
        float *cp = reinterpret_cast<float *>(&s), *dp = reinterpret_cast<float *>(&ds);
        const float *tp = reinterpret_cast<const float *>(&tgt);
        constexpr int M = sizeof(Set) / sizeof(float);
        for (int j = 0; j < M; j++) dp[j] = (tp[j] - cp[j]) * k;
        if (room) run<true>(in, outl, outr, n, s, cp, dp);
        else run<false>(in, outl, outr, n, s, cp, dp);
        cur = tgt;
        if (!finitef(zl) || !finitef(zr) || !finitef(lpl) || !finitef(lpr) || !finitef(rlp) || !finitef(rrp)) reset();
    }
};

struct Allpass {
    float *buf = nullptr;
    int len = 1, i = 0;
    float g = 0.6f;
    inline float tick(float x) {
        float z = buf[i];
        float v = x + g * z;
        buf[i] = v;
        if (++i >= len) i = 0;
        return z - g * v;
    }
};

// 8-line Hadamard FDN.
template <int N>
struct Fdn {
    static constexpr int L = 8;
    float buf[L][N] = {{0}};
    int len[L] = {1}, w = 0;
    float gain[L] = {0}, lp[L] = {0}, hpz[L] = {0};
    float damp = 0.5f, lowcut = 0.01f;
    float mod[L] = {0}, modph[L] = {0}, modinc[L] = {0};
    float moddepth = 0.f;

    void init(float fs, const float *ms, float rt60, float damp_hz, float lowcut_hz, float mod_ms) {
        for (int k = 0; k < L; k++) {
            len[k] = (int)(ms[k] * 0.001f * fs) | 1;
            if (len[k] > N - 1024) len[k] = N - 1024;
            gain[k] = std::pow(10.f, -3.f * len[k] / (rt60 * fs));
            modinc[k] = (0.07f + 0.043f * k) / fs;
            modph[k] = k * 0.137f;
        }
        damp = 1.f - std::exp(-TAU * damp_hz / fs);
        lowcut = 1.f - std::exp(-TAU * lowcut_hz / fs);
        moddepth = mod_ms * 0.001f * fs;
    }
    inline void tick(float inl, float inr, float &outl, float &outr) {
        float v[L];
        w = (w + 1) & (N - 1);
        for (int k = 0; k < L; k++) {
            float t;
            if (moddepth > 0.f && k < 4) {
                float d = len[k] + moddepth * (1.f + sinc1(modph[k]));
                modph[k] += modinc[k]; if (modph[k] >= 1.f) modph[k] -= 1.f;
                int i = (int)d; float f = d - i;
                float a = buf[k][(w - i) & (N - 1)], b = buf[k][(w - i - 1) & (N - 1)];
                t = a + (b - a) * f;
            } else {
                t = buf[k][(w - len[k]) & (N - 1)];
            }
            lp[k] += damp * (t - lp[k]);
            hpz[k] += lowcut * (lp[k] - hpz[k]);
            v[k] = (lp[k] - hpz[k]) * gain[k];
        }
        outl = v[0] - v[2] + v[4] - v[6] + 0.5f * (v[1] - v[7]);
        outr = v[1] - v[3] + v[5] - v[7] + 0.5f * (v[2] - v[4]);
        outl *= 0.5f; outr *= 0.5f;
        for (int s = 1; s < L; s <<= 1)
            for (int i = 0; i < L; i += s << 1)
                for (int j = i; j < i + s; j++) {
                    float a = v[j], b = v[j + s];
                    v[j] = a + b; v[j + s] = a - b;
                }
        const float h = 0.35355339f;
        for (int k = 0; k < L; k++) buf[k][w] = v[k] * h + ((k & 1) ? inr : inl) * 0.5f;
    }
    void reset() { std::memset(buf, 0, sizeof(buf)); for (int k = 0; k < L; k++) lp[k] = hpz[k] = 0.f; }
    bool healthy() const { for (int k = 0; k < L; k++) if (!finitef(lp[k]) || !finitef(hpz[k])) return false; return true; }
};

// The inside of the bubble: very short, close and dry.
struct RoomVerb {
    Fdn<8192> f;
    Svf ring[3];
    void init(float fs) {
        const float ms[8] = {2.9f, 3.7f, 4.6f, 5.9f, 7.3f, 8.9f, 10.9f, 13.1f};
        f.init(fs, ms, 0.28f, 6200.f, 140.f, 0.f);
        ring[0].set(318.f, 18.f, fs); ring[1].set(742.f, 24.f, fs); ring[2].set(1630.f, 30.f, fs);
    }
    void process(const float *in, float *outl, float *outr, int n) {
        float g = db(mix::ROOM_REVERB_DB);
        for (int i = 0; i < n; i++) {
            float x = in[i] + 1e-18f;
            float r = ring[0].bp(x) + 0.8f * ring[1].bp(x) + 0.6f * ring[2].bp(x);
            float l, rr;
            f.tick(x + 0.6f * r, x * 0.9f - 0.5f * r, l, rr);
            outl[i] += l * g; outr[i] += rr * g;
        }
        if (!f.healthy()) { f.reset(); for (auto &s : ring) s.reset(); }
    }
};

} // namespace abyss
