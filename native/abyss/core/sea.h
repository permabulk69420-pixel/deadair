// The hydrophone path: what the sea does to a voice between there and here,
// plus the noise bed and the things far away that nobody can name.
#pragma once
#include "spatial.h"

namespace abyss {

struct Sea {
    float fs = 48000.f;
    Rng rng;
    // creature
    Svf lp1, lp2, hp;
    float apz[24] = {0};
    Allpass diff[4];
    float diffbuf[4][8192] = {{0}};
    Delay<(1 << 17)> path;
    float tapg[3] = {0};
    Wander tapw[3];
    OnePole taplp[3];
    Spatializer pan;
    float dir_g = 0, send_g = 0, diff_mix = 0, cut = 4000.f;
    float dir_cur = 0, send_cur = 0, mix_cur = 0;
    // noise bed
    OnePole n1[2], n2[2], n3[2], nh[2];
    Wander swell[2], swell2[2];
    float noise_cur = 0.f;
    float swv[2] = {1, 1}, sw2v[2] = {0, 0};
    // distant events
    struct Far {
        int type = -1;
        float t = 0, dur = 1, f0 = 100, f1 = 100, ph = 0, ph2 = 0, amp = 0, pan = 0, next = 0;
        Svf res, res2;
    } far_[3];
    float far_wait = 4.f;
    // player echo
    Delay<(1 << 17)> echo;
    OnePole echo_lp;
    Svf echo_hp;
    // reverb
    Fdn<(1 << 16)> verb;
    float sendbl[BLOCK] = {0}, sendbr[BLOCK] = {0};

    void init(float sr, uint32_t seed) {
        fs = sr; rng.seed(seed);
        const float dms[4] = {7.7f, 13.1f, 21.3f, 31.9f};
        for (int i = 0; i < 4; i++) {
            diff[i].buf = diffbuf[i];
            int l = (int)(dms[i] * 0.001f * fs); diff[i].len = l > 8191 ? 8191 : l;
            diff[i].g = 0.58f;
        }
        for (int i = 0; i < 3; i++) { tapw[i].init(rng, 0.09f + 0.05f * i); taplp[i].set(2600.f - 600.f * i, fs); }
        for (int c = 0; c < 2; c++) {
            n1[c].set(130.f, fs); n2[c].set(900.f, fs); n3[c].set(3500.f, fs); nh[c].set(60.f, fs);
            swell[c].init(rng, 0.11f); swell2[c].init(rng, 0.31f);
        }
        hp.set(70.f, 0.7f, fs);
        lp1.set(cut, 0.6f, fs); lp2.set(cut, 0.6f, fs);
        echo_lp.set(1100.f, fs); echo_hp.set(180.f, 0.7f, fs);
        const float vms[8] = {59.f, 71.f, 83.f, 97.f, 113.f, 131.f, 151.f, 173.f};
        verb.init(fs, vms, 7.0f, 2300.f, 75.f, 1.6f);
    }

    void spawn_far(Far &e) {
        e.type = (int)(rng.uni() * 5.f); if (e.type > 4) e.type = 4;
        e.t = 0; e.ph = e.ph2 = 0; e.pan = rng.bi() * 0.9f; e.next = 0;
        e.amp = rng.range(0.4f, 1.f);
        e.res.reset(); e.res2.reset();
        switch (e.type) {
            case 0: e.dur = rng.range(3.f, 7.f); e.f0 = rng.range(110.f, 260.f); e.f1 = e.f0 * rng.range(0.6f, 1.5f); break; // far moan
            case 1: e.dur = rng.range(1.5f, 4.f); e.f0 = rng.range(900.f, 2200.f); e.f1 = rng.range(4.f, 13.f); e.res.set(e.f0, 14.f, fs); break; // click train
            case 2: e.dur = 4.f; e.f0 = rng.range(52.f, 90.f); e.res.set(e.f0 * 2.7f, 5.f, fs); break; // boom
            case 3: e.dur = rng.range(2.f, 4.f); e.f0 = rng.range(240.f, 700.f); e.f1 = rng.range(14.f, 34.f); e.res.set(e.f0, 40.f, fs); e.res2.set(e.f0 * 1.59f, 50.f, fs); break; // metal groan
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
                y = (sinc1(e.ph) + 0.45f * sinc1(2 * e.ph) + 0.3f * sinc1(e.ph2)) * win * 0.6f;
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
                float en = (1.f - std::exp(-t / 0.02f)) * std::exp(-t / 0.7f) * (1.f - u);
                y = (sinc1(e.ph) + 0.6f * sinc1(2 * e.ph) + 2.f * e.res.bp(rng.bi())) * en * 1.3f;
            } break;
            case 3: {
                float imp = 0;
                e.next -= inv;
                if (e.next <= 0) { imp = 9.f * rng.range(0.4f, 1.f); e.next = rng.range(0.7f, 1.4f) / e.f1; e.f1 *= rng.range(0.96f, 1.05f); }
                y = (e.res.bp(imp) + 0.6f * e.res2.bp(imp)) * win;
            } break;
            default: {
                e.next -= inv;
                if (e.next <= 0) { e.next = rng.range(0.03f, 0.2f); e.ph2 = 0; e.f0 = rng.range(250.f, 800.f); }
                e.ph2 += inv;
                float f = e.f0 * (1.f + e.ph2 * 9.f);
                e.ph += f * inv; e.ph -= std::floor(e.ph);
                y = sinc1(e.ph) * std::exp(-e.ph2 / 0.02f) * (1.f - std::exp(-e.ph2 / 0.002f)) * win;
            } break;
        }
        return guard(y * e.amp);
    }

    // cre: creature mono (nullptr if silent). player: console mono. Adds into l/r.
    void process(const float *cre, const float *player, V3 cpos, float beam, float noise, const Listener &L, float *l, float *r, int n) {
        float dt = n / fs;
        V3 rel = cpos - L.pos;
        float dist = clampf(length(rel), 1.f, 2000.f);
        float d10 = std::max(dist, 5.f) / 10.f;
        cut = clampf(8500.f * std::pow(d10, -0.5f), 800.f, 10000.f);
        lp1.set(cut, 0.62f, fs); lp2.set(cut * 1.3f, 0.55f, fs);
        float lg = std::log10(d10);
        float cg = db(mix::CREATURE_HYDRO_DB) * beam;
        // gentler than the real sea: it has to be followed at 300 m and bearable at 5
        dir_g = cg * db(-8.f * std::max(lg, 0.f));
        send_g = cg * db(-5.f * lg - 10.f) * db(mix::SEA_REVERB_DB + 6.f);
        diff_mix = clampf(0.18f + 0.55f * lg / 1.5f, 0.15f, 0.8f);
        // bearing relative to the head, pushed to a far-field point for wide stereo
        V3 h{rel.x, 0.f, rel.z};
        float hl = length(h);
        V3 dir = hl > 0.01f ? h * (1.f / hl) : L.fwd;
        pan.update(L.pos + dir * 3.f, L, fs, false, 1.f);
        float x = clampf(dot(dir, L.right), -1.f, 1.f);

        // ramps
        float k = 1.f / n;
        float ddir = (dir_g - dir_cur) * k, dsend = (send_g - send_cur) * k, dmix = (diff_mix - mix_cur) * k;
        float mono[BLOCK], wet[BLOCK];
        for (int i = 0; i < n; i++) {
            float in = cre ? cre[i] : 0.f;
            float y = hp.hp(in + 1e-18f);
            y = lp2.lp(lp1.lp(y));
            // dispersion: low partials arrive a hair behind the high ones
            for (int a = 0; a < 24; a++) {
                const float c = -0.62f;
                float o = c * y + apz[a];
                apz[a] = y - c * o;
                y = o;
            }
            float d = y;
            for (int a = 0; a < 4; a++) d = diff[a].tick(d);
            y = lerpf(y, d, mix_cur);
            path.write(y);
            mono[i] = y * dir_cur;
            wet[i] = y * send_cur;
            dir_cur += ddir; send_cur += dsend; mix_cur += dmix;
        }
        // direct arrival, binaural
        float dl[BLOCK] = {0}, dr[BLOCK] = {0};
        pan.process(mono, dl, dr, n, false);
        float pl = std::sqrt(0.5f * (1.f - 0.82f * x)), pr = std::sqrt(0.5f * (1.f + 0.82f * x));
        // multipath: surface and bottom bounces fading in and out
        const float tms[3] = {0.093f, 0.277f, 0.611f};
        const float tpan[3] = {-0.75f, 0.8f, -0.25f};
        float tg[3], tgl[3], tgr[3];
        for (int t = 0; t < 3; t++) {
            float w = tapw[t].tick(rng, dt);
            tg[t] = dir_g * std::max(0.f, 0.22f + 0.45f * w) * (0.7f - 0.12f * t) * (0.6f + 0.8f * diff_mix);
            float p = clampf(tpan[t] - 0.3f * x, -1.f, 1.f);
            tgl[t] = std::sqrt(0.5f * (1.f - p)); tgr[t] = std::sqrt(0.5f * (1.f + p));
        }
        for (int i = 0; i < n; i++) {
            float ol = dl[i] * pl * 1.35f, orr = dr[i] * pr * 1.35f;
            for (int t = 0; t < 3; t++) {
                tapg[t] += (tg[t] - tapg[t]) * 0.001f;
                float s = taplp[t].lp(path.tap(std::min((int)(tms[t] * fs), (1 << 17) - 70) + (n - 1 - i)));
                s *= tapg[t];
                ol += s * tgl[t]; orr += s * tgr[t];
            }
            l[i] += ol; r[i] += orr;
            sendbl[i] = wet[i]; sendbr[i] = wet[i];
        }

        // noise bed
        float ng = db(mix::SEA_NOISE_DB) * noise;
        float ngd = (ng - noise_cur) * k;
        for (int c = 0; c < 2; c++) {
            swv[c] = 1.f + 0.45f * swell[c].tick(rng, dt);
            sw2v[c] = swell2[c].tick(rng, dt);
        }
        float g = noise_cur;
        if (noise > 1e-4f || noise_cur > 1e-5f) {
            for (int i = 0; i < n; i++) {
                for (int c = 0; c < 2; c++) {
                    float w = rng.bi();
                    float deep = n1[c].lp(w); deep = n1[c].z;
                    float mid = n2[c].lp(w);
                    float hi = n3[c].lp(w) - mid;
                    float y = deep * 5.5f * swv[c] + (mid - deep) * 0.9f * (1.f + 0.6f * sw2v[c]) + hi * 0.14f * (1.f - 0.5f * sw2v[c]);
                    y = nh[c].hp(y) * g;
                    if (c == 0) l[i] += y; else r[i] += y;
                }
                g += ngd;
            }
        }
        noise_cur = ng;

        // things far away
        float amt = clampf(noise * 3.f, 0.f, 1.f);
        if (amt > 0.f) {
            far_wait -= dt;
            if (far_wait <= 0.f) {
                for (auto &e : far_)
                    if (e.type < 0) { spawn_far(e); break; }
                far_wait = rng.range(7.f, 22.f);
            }
        }
        float eg = db(mix::SEA_EVENTS_DB) * amt;
        for (auto &e : far_) {
            if (e.type < 0) continue;
            float a = std::sqrt(0.5f * (1.f - e.pan)), b = std::sqrt(0.5f * (1.f + e.pan));
            for (int i = 0; i < n && e.type >= 0; i++) {
                float s = far_sample(e) * eg;
                l[i] += s * a * 0.25f; r[i] += s * b * 0.25f;
                sendbl[i] += s * a * 0.7f; sendbr[i] += s * b * 0.7f;
            }
        }

        // your own voice, coming back off the sea floor
        float egain = db(mix::CONSOLE_ECHO_DB);
        for (int i = 0; i < n; i++) {
            echo.write(player ? player[i] : 0.f);
            float s = echo.tap(std::min((int)(1.35f * fs), (1 << 17) - 70));
            s = echo_hp.hp(echo_lp.lp(s + 1e-18f)) * egain;
            sendbl[i] += s; sendbr[i] += s * 0.8f;
            l[i] += s * 0.25f; r[i] += s * 0.4f;
        }

        for (int i = 0; i < n; i++) {
            float ol, orr;
            verb.tick(sendbl[i] + 1e-18f, sendbr[i] - 1e-18f, ol, orr);
            l[i] += ol * 0.9f; r[i] += orr * 0.9f;
        }
        if (!verb.healthy() || !finitef(lp1.ic2) || !finitef(lp2.ic2) || !finitef(apz[23])) reset();
    }

    void reset() {
        verb.reset(); lp1.reset(); lp2.reset(); hp.reset(); path.reset(); echo.reset();
        std::memset(apz, 0, sizeof(apz)); std::memset(diffbuf, 0, sizeof(diffbuf));
        pan.reset(); echo_lp.reset(); echo_hp.reset();
    }
};

} // namespace abyss
