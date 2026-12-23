// The whole soundscape in one stereo stream. Pure C++, no allocation after
// construction. Construct on a non-audio thread (it builds tables).
#pragma once
#include "control.h"
#include "events.h"
#include "loops.h"
#include "mix.h"
#include "sea.h"
#include "spatial.h"
#include "voice.h"

namespace abyss {

// What the steel does to the voice on its way through: it keeps the low end,
// rings at a handful of plate modes, and rattles whatever is not bolted down.
struct HullPath {
    static constexpr int NM = 6;
    float fs = 48000.f;
    Svf lp1, lp2, hp, m[NM], rat, rat2;
    Spatializer sp;
    Rng rng;
    float gain = 0.f, cut = 500.f, follow = 0.f, rz = 0.f, prev = 0.f, rattle = 0.f;
    void init(float sr, uint32_t seed) {
        fs = sr; rng.seed(seed);
        const float hz[NM] = {112.f, 163.f, 231.f, 322.f, 468.f, 694.f};
        const float q[NM] = {13.f, 18.f, 22.f, 25.f, 28.f, 32.f};
        for (int i = 0; i < NM; i++) m[i].set(hz[i], q[i], fs);
        hp.set(68.f, 0.7f, fs); rat.set(1870.f, 9.f, fs); rat2.set(3150.f, 12.f, fs);
    }
    // returns false when nothing is coming through the wall
    bool process(const float *in, float dist, float *out, int n) {
        float tg = smooth01((62.f - dist) / 40.f) * std::pow(10.f / clampf(dist, 3.f, 100.f), 0.6f);
        cut = clampf(950.f * std::pow(3.f / std::max(dist, 3.f), 0.42f), 220.f, 950.f);
        lp1.set(cut, 0.8f, fs); lp2.set(cut * 1.6f, 0.6f, fs);
        if (tg <= 0.f && gain < 1e-5f) { gain = 0.f; return false; }
        const float mg[NM] = {0.75f, 0.8f, 0.7f, 0.65f, 0.55f, 0.4f};
        float close = smooth01((14.f - dist) / 11.f);
        float dg = (tg - gain) / n;
        float cg = db(mix::CREATURE_HULL_DB);
        for (int i = 0; i < n; i++) {
            float x = (in ? in[i] : 0.f) + 1e-18f;
            float low = lp2.lp(lp1.lp(x));
            float y = low * 0.9f;
            for (int k = 0; k < NM; k++) y += m[k].bp(low + x * 0.12f) * mg[k];
            // second-harmonic bloom so deep notes survive small speakers
            float a = low * 3.f;
            y += (a * a / (1.f + a * a)) * 0.16f;
            y = hp.hp(y);
            float ay = std::fabs(y);
            follow += (ay - follow) * (ay > follow ? 0.01f : 0.0008f);
            // loose panel: chatters on zero crossings when the wall is shaking hard
            float imp = 0.f;
            if ((y > 0.f) != (prev > 0.f) && rng.uni() < 0.5f) imp = std::max(0.f, follow - 0.09f) * close * 9.f;
            prev = y;
            rattle += (imp - rattle) * 0.35f;
            y += (rat.bp(rattle) + 0.6f * rat2.bp(rattle)) * 0.5f;
            out[i] = y * gain * cg;
            gain += dg;
        }
        if (!finitef(lp2.ic2) || !finitef(out[n - 1])) {
            lp1.reset(); lp2.reset(); hp.reset(); rat.reset(); rat2.reset();
            for (auto &s : m) s.reset();
            follow = rattle = 0.f;
            for (int i = 0; i < n; i++) out[i] = 0.f;
        }
        return true;
    }
};

struct Engine {
    float fs;
    Listener L;
    bool first = true;
    CreatureVoice creature;
    ConsoleVoice console;
    Sea sea;
    Events events;
    Loops loops;
    HullPath hull;
    RoomVerb verb;
    Spatializer speaker_console, speaker_hydro;
    Svf tin_hp, tin_lp, tin_res;
    Smooth phones, hgain, hnoise, flood, power;
    V3 cpos{0.f, 0.f, -100.f};
    float cdist_s = 100.f;
    float duck_lp[4] = {0};
    float air_g = 1.f, str_g = 1.f, ph_g = 0.f;
    DcBlock dcl, dcr;
    float lim_env = 1.f;
    float meter_sq = 0.f, meter_pk = 0.f;
    std::atomic<float> out_rms{0.f}, out_peak{0.f};
    Controls ctl;
    // fixed-size block buffering so any callback size works
    float fifo_l[BLOCK] = {0}, fifo_r[BLOCK] = {0};
    int fifo_pos = BLOCK;

    explicit Engine(float sample_rate, uint32_t seed = 0x1234567u) : fs(clampf(guard(sample_rate, 48000.f), 8000.f, 192000.f)) {
        SineTable::get();
        GlottalTables::get();
        creature.init(fs, seed * 3u + 1u);
        console.init(fs, seed * 5u + 2u);
        sea.init(fs, seed * 7u + 3u);
        events.init(fs, seed * 11u + 4u);
        loops.init(fs, seed * 13u + 5u);
        hull.init(fs, seed * 17u + 6u);
        verb.init(fs);
        tin_hp.set(330.f, 0.8f, fs); tin_lp.set(3300.f, 0.8f, fs); tin_res.set(1400.f, 2.5f, fs);
        dcl.set(16.f, fs); dcr.set(16.f, fs);
        power.snap(1.f);
    }

    void event(const Event &e) {
        V3 p{guard(e.pos.x), guard(e.pos.y), guard(e.pos.z)};
        events.trigger(e.kind, p, e.strength, e.param);
    }

    // drain the lock-free hand-off (audio thread)
    void pull(SharedControls &s) {
        s.read_all(ctl);
        Event e;
        while (s.pop(e)) event(e);
    }

    static V3 norm3(V3 v, V3 fb) {
        float l = length(v);
        return (finitef(l) && l > 1e-5f) ? v * (1.f / l) : fb;
    }
    static V3 sane(V3 v) { return {clampf(guard(v.x), -5000.f, 5000.f), clampf(guard(v.y), -5000.f, 5000.f), clampf(guard(v.z), -5000.f, 5000.f)}; }

    // interleaved stereo
    void process(float *out, int frames) {
        DenormalGuard dg;
        for (int i = 0; i < frames; i++) {
            if (fifo_pos >= BLOCK) { block(fifo_l, fifo_r); fifo_pos = 0; }
            out[2 * i] = fifo_l[fifo_pos];
            out[2 * i + 1] = fifo_r[fifo_pos];
            fifo_pos++;
        }
    }

    void block(float *ol, float *orr) {
        constexpr int n = BLOCK;
        const Controls &c = ctl;
        float dt = n / fs;
        // head pose
        float k = first ? 1.f : 1.f - std::exp(-dt / 0.012f);
        L.pos = L.pos + (sane(c.head_pos) - L.pos) * k;
        L.right = norm3(L.right + (sane(c.head_right) - L.right) * k, L.right);
        L.up = norm3(L.up + (sane(c.head_up) - L.up) * k, L.up);
        L.fwd = norm3(L.fwd + (sane(c.head_fwd) - L.fwd) * k, L.fwd);
        phones.t = clampf(guard(c.headphones), 0.f, 1.f); hgain.t = clampf(guard(c.hydro_gain), 0.f, 1.f);
        hnoise.t = clampf(guard(c.hydro_noise), 0.f, 1.f); flood.t = clampf(guard(c.flood), 0.f, 1.f);
        power.t = clampf(guard(c.power), 0.f, 1.f);
        phones.step(dt, 0.07f); hgain.step(dt, 0.05f); hnoise.step(dt, 0.1f); flood.step(dt, 0.3f); power.step(dt, 0.08f);
        V3 tp = sane(c.creature_pos);
        float kc = first ? 1.f : 1.f - std::exp(-dt / 0.09f);
        cpos = cpos + (tp - cpos) * kc;
        first = false;

        float air_l[n] = {0}, air_r[n] = {0}, str_l[n] = {0}, str_r[n] = {0}, send[n] = {0};
        float hy_l[n] = {0}, hy_r[n] = {0};
        float mono[n], cre[n], con[n];

        // --- creature ---
        CreatureVoice::Params vp{c.voice_on, guard(c.c_p, 0.5f), guard(c.c_loud), guard(c.c_growl), guard(c.c_breath),
                                 guard(c.c_tone), guard(c.c_borrow), guard(c.player_tone)};
        creature.process(vp, cre, n);
        float cdist = length(cpos - V3{0.f, 1.2f, 0.f});
        if (hull.process(cre, cdist, mono, n)) {
            V3 h{cpos.x, 0.f, cpos.z};
            V3 wall = norm3(h, V3{0.f, 0.f, -1.f}) * HULL_R;
            wall.y = 1.2f;
            hull.sp.update(wall, L, fs, true, 1.f);
            hull.sp.process(mono, str_l, str_r, n, true);
            for (int i = 0; i < n; i++) send[i] += mono[i] * 0.55f;
        }

        // --- console oscillator ---
        console.process(c.player_on, guard(c.player_p, 0.5f), guard(c.player_tone), guard(c.player_power, 1.f) * smooth01(power.v * 20.f), con, n);
        {
            float g = db(mix::CONSOLE_DB);
            for (int i = 0; i < n; i++) mono[i] = con[i] * g;
            speaker_console.update(cyl(12.f, 0.98f, 1.68f), L, fs, true, 1.f);
            speaker_console.process(mono, air_l, air_r, n, true);
            for (int i = 0; i < n; i++) send[i] += mono[i] * 0.5f;
        }

        // --- the sea ---
        sea.process(cre, con, cpos, hgain.v, hnoise.v, L, hy_l, hy_r, n);
        {
            // headphones off: the same feed, tinny, out of the grille
            float g = db(mix::SPEAKER_HYDRO_DB);
            for (int i = 0; i < n; i++) {
                float x = (hy_l[i] + hy_r[i]) * 0.7f + 1e-18f;
                float y = tin_lp.lp(tin_hp.hp(x));
                y += 0.5f * tin_res.bp(y);
                y = y / std::sqrt(1.f + 3.f * y * y);
                mono[i] = y * g;
            }
            float off = 1.f - phones.v;
            speaker_hydro.update(cyl(12.f, 0.98f, 1.68f), L, fs, true, off);
            speaker_hydro.process(mono, air_l, air_r, n, true);
            for (int i = 0; i < n; i++) send[i] += mono[i] * 0.4f * off;
        }

        // --- loops ---
        loops.room_tone(c.loop[LOOP_ROOM_TONE], power.v, air_l, air_r, n);
        for (int kind = 1; kind < LOOP_COUNT; kind++) {
            if (kind == LOOP_WATER) continue;
            LoopCtl lc = c.loop[kind];
            lc.level = clampf(guard(lc.level), 0.f, 2.f); lc.param = guard(lc.param); lc.pos = sane(lc.pos);
            if (!loops.gen(kind, lc, power.v, flood.v, mono, n)) { loops.sp[kind].fresh = true; continue; }
            bool st = kind == LOOP_SCRAPE;
            V3 pos = lc.pos;
            if (st) {
                // it drags along the outside: heard at the wall in that direction
                V3 h{pos.x, 0.f, pos.z};
                float hl = length(h);
                if (hl > HULL_R) { pos.x *= HULL_R / hl; pos.z *= HULL_R / hl; pos.y = clampf(pos.y, 0.2f, 2.2f); }
            }
            loops.sp[kind].update(pos, L, fs, true, 1.f);
            loops.sp[kind].process(mono, st ? str_l : air_l, st ? str_r : air_r, n, true);
            float sg = kind == LOOP_SCRAPE ? 0.6f : 0.25f;
            for (int i = 0; i < n; i++) send[i] += mono[i] * sg;
        }
        {
            LoopCtl lc = c.loop[LOOP_WATER];
            lc.level = clampf(guard(lc.level), 0.f, 2.f); lc.param = guard(lc.param);
            float wat[3][BLOCK];
            if (loops.water(lc, flood.v, wat, n)) {
                const float yaws[3] = {25.f, 145.f, -95.f};
                for (int z = 0; z < 3; z++) {
                    loops.wsp[z].update(cyl(yaws[z], 0.95f, 0.04f + 0.3f * flood.v), L, fs, true, 1.f);
                    loops.wsp[z].process(wat[z], air_l, air_r, n, true);
                    for (int i = 0; i < n; i++) send[i] += wat[z][i] * 0.3f;
                }
            }
        }

        // --- one-shots ---
        for (auto &e : events.v) {
            if (!e.used) continue;
            e.render(mono, n);
            e.sp.update(sane(e.pos), L, fs, e.room, 1.f);
            e.sp.process(mono, e.structure ? str_l : air_l, e.structure ? str_r : air_r, n, e.room);
            for (int i = 0; i < n; i++) send[i] += mono[i] * e.send;
        }

        verb.process(send, air_l, air_r, n);

        // --- headphones: seal the room off, open the sea up ---
        float a = phones.v;
        float ag = lerpf(1.f, db(mix::DUCK_AIR_DB), a), sg = lerpf(1.f, db(mix::DUCK_STRUCT_DB), a);
        float pg = a * db(mix::PHONES_DB);
        float side = a * db(mix::SIDETONE_DB);
        float lpk = 1.f - std::exp(-TAU * 1100.f / fs);
        float dag = (ag - air_g) / n, dsg = (sg - str_g) / n, dpg = (pg - ph_g) / n;
        float peak = 0.f, sq = 0.f;
        float att = 1.f - std::exp(-1.f / (0.0015f * fs)), rel = 1.f - std::exp(-1.f / (0.18f * fs));
        for (int i = 0; i < n; i++) {
            float al = air_l[i], ar = air_r[i];
            duck_lp[0] += lpk * (al - duck_lp[0]); duck_lp[1] += lpk * (duck_lp[0] - duck_lp[1]);
            duck_lp[2] += lpk * (ar - duck_lp[2]); duck_lp[3] += lpk * (duck_lp[2] - duck_lp[3]);
            al = lerpf(al, duck_lp[1], a); ar = lerpf(ar, duck_lp[3], a);
            float l = al * air_g + str_l[i] * str_g + hy_l[i] * ph_g + con[i] * side;
            float r = ar * air_g + str_r[i] * str_g + hy_r[i] * ph_g + con[i] * side;
            air_g += dag; str_g += dsg; ph_g += dpg;
            l = guard(dcl.tick(guard(l))); r = guard(dcr.tick(guard(r)));
            // limiter: untouched below -6 dBFS, never reaches full scale
            float m = std::max(std::fabs(l), std::fabs(r));
            float want = m > 0.63f ? 0.63f / m : 1.f;
            lim_env += (want - lim_env) * (want < lim_env ? att : rel);
            l = soft(l * lim_env); r = soft(r * lim_env);
            ol[i] = l; orr[i] = r;
            peak = std::max(peak, std::max(std::fabs(l), std::fabs(r)));
            sq += 0.5f * (l * l + r * r);
        }
        if (!finitef(dcl.y1) || !finitef(dcr.y1)) { dcl.reset(); dcr.reset(); }
        for (float &z : duck_lp) if (!finitef(z)) z = 0.f;
        meter_sq += (sq / n - meter_sq) * (1.f - std::exp(-dt / 0.15f));
        meter_pk = std::max(peak, meter_pk * std::exp(-dt / 0.4f));
        out_rms.store(std::sqrt(std::max(meter_sq, 0.f)), std::memory_order_relaxed);
        out_peak.store(meter_pk, std::memory_order_relaxed);
    }

    static inline float soft(float x) {
        const float T = 0.501f, C = 0.97f;
        float a = std::fabs(x);
        if (a <= T) return x;
        float y = T + (C - T) * std::tanh((a - T) / (C - T));
        return x < 0 ? -y : y;
    }
};

} // namespace abyss
