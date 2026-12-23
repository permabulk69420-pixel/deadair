// The whole soundscape in one stereo stream. Pure C++, no allocation after
// construction. Construct on a non-audio thread (it builds tables).
#pragma once
#include "clips.h"
#include "control.h"
#include "loops.h"
#include "mix.h"
#include "sea.h"
#include "shots.h"
#include "spatial.h"
#include "tones.h"

namespace abyss {

struct Engine {
    float fs;
    Listener W, C;           // the head in world space and in sub space
    Frame cab;
    bool first = true;
    Sea sea;
    Events events;
    Loops loops;
    RoomVerb room;
    Spatializer lsp[LOOP_COUNT][2];
    float lair[LOOP_COUNT] = {0};
    static constexpr int NC = 4;
    CreatureSlot beast[NC];          // 0,1 long songs; 2,3 short calls
    static constexpr int NPAD = 8, NBIG = 2;
    PadVoice pad[NPAD], big[NBIG];
    float music_wait = 1.5f;
    int music_count = 0;
    Rng rng;
    Controls ctl;
    float speed_s = 0.f;
    float ambience_gain = 1.f;   // the harness mutes the sea to measure things alone
    // master
    DcBlock dcl, dcr;
    float lim_env = 1.f, lim_held = 1.f;
    int lim_hold = 0, lim_w = 0;
    static constexpr int LOOK = 96;
    float look_l[LOOK] = {0}, look_r[LOOK] = {0};
    float meter_sq = 0.f, meter_pk = 0.f;
    std::atomic<float> out_rms{0.f}, out_peak{0.f};
    // recorded clips
    static constexpr int NCV = 3;
    ClipVoice clipv[NCV];
    ClipStatus own_status;
    ClipStatus *status = &own_status;
    float talk = 0.f, cap_env = 0.f, cap_g = 1.f, talk_gain = 1.f;
    Svf band_hp, band_lp;

    ~Engine() { for (auto &v : clipv) v.release(); }

    // fixed-size block buffering so any callback size works
    float fifo_l[BLOCK] = {0}, fifo_r[BLOCK] = {0};
    int fifo_pos = BLOCK;

    explicit Engine(float sample_rate, uint32_t seed = 0x1234567u) : fs(clampf(guard(sample_rate, 48000.f), 8000.f, 192000.f)) {
        SineTable::get();
        GlottalTables::get();
        rng.seed(seed * 19u + 7u);
        sea.init(fs, seed * 7u + 3u);
        events.init(fs, seed * 11u + 4u);
        loops.init(fs, seed * 13u + 5u);
        room.init(fs);
        for (int i = 0; i < NC; i++) beast[i].voice.init(fs, seed * 3u + 11u * i + 1u);
        dcl.set(18.f, fs); dcr.set(18.f, fs);
        band_hp.set(450.f, 0.6f, fs); band_lp.set(4500.f, 0.6f, fs);
    }

    // takes over the command's reference to its clip
    void clip_command(ClipCmd c) {
        c.fade = clampf(guard(c.fade, 0.1f), 0.f, 10.f);
        if (c.clip == nullptr) {
            for (auto &v : clipv)
                if (v.used()) v.stop(c.fade, fs);
            return;
        }
        c.route = c.route < 0 || c.route >= ROUTE_COUNT ? 0 : c.route;
        c.pos = sane(c.pos);
        c.gain = clampf(guard(c.gain, 1.f), 0.f, 4.f);
        c.speed = clampf(guard(c.speed, 1.f), 0.25f, 4.f);
        ClipVoice *slot = nullptr;
        for (auto &v : clipv) {
            if (v.used() && v.p <= 0.0) v.release();          // never sounded
            if (v.used()) v.stop(0.015f, fs);
            else if (!slot) slot = &v;
        }
        if (!slot) {                                          // all still fading
            slot = &clipv[0];
            for (auto &v : clipv)
                if (v.fade < slot->fade) slot = &v;
            slot->release();
        }
        slot->start(c, status, fs);
    }

    static V3 sane(V3 v) { return {clampf(guard(v.x), -5000.f, 5000.f), clampf(guard(v.y), -5000.f, 5000.f), clampf(guard(v.z), -5000.f, 5000.f)}; }
    static V3 norm3(V3 v, V3 fb) {
        float l = length(v);
        return (finitef(l) && l > 1e-5f) ? v * (1.f / l) : fb;
    }
    V3 to_world(V3 s) const { return cab.o + cab.x * s.x + cab.y * s.y + cab.z * s.z; }
    V3 to_sub(V3 w) const { V3 d = w - cab.o; return {dot(d, cab.x), dot(d, cab.y), dot(d, cab.z)}; }
    V3 dir_to_sub(V3 d) const { return {dot(d, cab.x), dot(d, cab.y), dot(d, cab.z)}; }

    void event(const Event &e) {
        if (e.kind < 0 || e.kind >= EVENT_COUNT) return;
        V3 p = sane(e.pos);
        float st = clampf(guard(e.strength), 0.f, 1.5f), par = guard(e.param);
        if (st <= 0.f) return;
        if (cabin_kind(e.kind)) {
            if (length(p) < 1e-4f) p = cabin_default(e.kind);
            events.trigger(e.kind, p, st, par);
            return;
        }
        switch (e.kind) {
            case EVENT_WHALE: {
                CreatureSlot &s = !beast[0].used ? beast[0] : (!beast[1].used ? beast[1] : (beast[0].t > beast[1].t ? beast[0] : beast[1]));
                if (s.used && s.voice.env > 0.02f) return;   // never cut a song off mid-note
                s.start(whale_song((int)clampf(par, 0.f, 1000.f)), p, st * db(mix::EVENT_DB[e.kind]), rng.bi() * 0.02f);
            } break;
            case EVENT_SEEKER_CALL: {
                CreatureSlot &s = !beast[2].used ? beast[2] : beast[3];
                if (s.used && s.voice.env > 0.02f) return;
                s.start(seeker_call_song(), p, st * db(mix::EVENT_DB[e.kind]), rng.bi() * 0.05f);
            } break;
            case EVENT_MACHINE_CALL: machine_call(p, st, par); break;
            default: events.trigger(e.kind, p, st, par); break;
        }
    }

    // a chord the size of a building: 6 to 9 seconds, moving once
    void machine_call(V3 pos, float st, float par) {
        PadVoice *v = !big[0].used ? &big[0] : (!big[1].used ? &big[1] : nullptr);
        if (!v) return;
        v->begin(); v->sea = true; v->pos = pos; v->gain = st * db(mix::EVENT_DB[EVENT_MACHINE_CALL]); v->send = 0.7f;
        float len = par > 1.f ? clampf(par, 6.f, 9.f) : rng.range(7.f, 8.5f);
        v->att = len * 0.22f; v->rel = len * 0.34f; v->hold = len - v->att - v->rel;
        v->bend_at = len * 0.38f; v->bend_len = len * 0.22f;
        const float r0 = 110.f;
        // harmonic numbers: a bare fifth that opens into something brighter
        const float h0[11] = {1.f, 2.f, 3.f, 4.f, 6.f, 8.f, 9.f, 12.f, 16.f, 18.f, 24.f};
        const float h1[11] = {1.f, 2.f, 3.f, 5.f, 7.f, 8.f, 10.f, 15.f, 17.f, 20.f, 25.f};
        const float am[11] = {.10f, .11f, .17f, .16f, .15f, .11f, .08f, .06f, .045f, .03f, .02f};
        for (int i = 0; i < 11; i++) {
            v->part(r0 * h0[i], am[i], r0 * h1[i], rng);
            v->part(r0 * h0[i] * 1.0045f, am[i] * 0.7f, r0 * h1[i] * 1.0038f, rng);
        }
        v->amrate = 5.2f; v->am = 0.18f;
    }

    void music_note(float mood, float level) {
        PadVoice *v = nullptr;
        for (auto &p : pad)
            if (!p.used) { v = &p; break; }
        if (!v) return;
        v->begin();
        v->pan = rng.bi() * 0.8f; v->send = 1.0f;
        v->gain = db(mix::MUSIC_DB) * level * 0.10f;
        // bright: D major pentatonic. dark: semitones and a tritone over low D
        static const float bright[8] = {293.66f, 329.63f, 369.99f, 440.f, 493.88f, 587.33f, 739.99f, 880.f};
        static const float dark[8] = {146.83f, 155.56f, 207.65f, 220.f, 233.08f, 293.66f, 311.13f, 415.3f};
        bool is_dark = rng.uni() < mood;
        const float *sc = is_dark ? dark : bright;
        int i = (int)(rng.uni() * 7.999f);
        float f = sc[i];
        bool single = (music_count++ % 3) != 0;
        if (single) {
            // one distant tone, like a struck glass a long way off
            if (!is_dark) f *= rng.uni() < 0.5f ? 2.f : 1.f;
            else f *= 2.f;
            v->att = 0.05f; v->hold = 0.05f; v->rel = rng.range(3.5f, 6.f);
            v->part(f, 0.55f, 0, rng); v->part(f * 1.003f, 0.3f, 0, rng);
            v->part(f * 2.0f, 0.10f, 0, rng); v->part(f * (is_dark ? 2.76f : 3.0f), 0.06f, 0, rng);
        } else {
            v->att = rng.range(3.f, 5.f); v->hold = rng.range(1.f, 4.f); v->rel = rng.range(4.f, 7.f);
            float second = sc[(i + 2 + (int)(rng.uni() * 3.f)) % 8];
            const float notes[2] = {f, second};
            for (float nf : notes) {
                v->part(nf, 0.22f, 0, rng); v->part(nf * 1.0042f, 0.16f, 0, rng);
                v->part(nf * 2.0f, 0.085f, 0, rng); v->part(nf * 3.0f, 0.04f, 0, rng);
                v->part(nf * (is_dark ? 2.12f : 0.5f), 0.08f, 0, rng);
            }
        }
    }

    // drain the lock-free hand-off (audio thread)
    void pull(SharedControls &s) {
        s.read_all(ctl);
        Event e;
        while (s.pop(e)) event(e);
        ClipCmd c;
        while (s.pop_clip(c)) clip_command(c);
    }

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

    // how much water is in the way: quieter and duller with distance
    void water(V3 wpos, float ref, float floor_g, float &gain, float &a) const {
        float d = std::max(length(wpos - W.pos), ref);
        gain = std::max(std::pow(ref / d, 0.62f), floor_g);
        float cut = clampf(9500.f * std::pow(ref / d, 0.36f), 1500.f, 9500.f);
        a = 1.f - std::exp(-TAU * cut / fs);
    }

    // place one outside source: binaural direct plus the sea's tail
    void outside(float *mono, V3 wpos, Spatializer &sp, float &z, float ref, float floor_g, float send,
                 float *l, float *r, float *sl, float *sr, int n) {
        float g, a;
        water(wpos, ref, floor_g, g, a);
        float send_g = send * std::sqrt(g);
        for (int i = 0; i < n; i++) {
            z += a * (mono[i] + 1e-18f - z);
            mono[i] = z;
            sl[i] += z * send_g * 0.5f; sr[i] += z * send_g * 0.5f;
        }
        if (!finitef(z)) z = 0.f;
        sp.update(wpos, W, fs, false, g * 0.9f);
        float tl[BLOCK] = {0}, tr[BLOCK] = {0};
        sp.process(mono, tl, tr, n, false);
        // small open speakers next to the ears need a firmer left and right
        V3 d = norm3(wpos - W.pos, W.fwd);
        float x = clampf(dot(d, W.right), -1.f, 1.f);
        float gl = std::sqrt(1.f - 0.55f * x), gr = std::sqrt(1.f + 0.55f * x);
        for (int i = 0; i < n; i++) { l[i] += tl[i] * gl; r[i] += tr[i] * gr; }
    }

    void block(float *ol, float *orr) {
        constexpr int n = BLOCK;
        Controls &c = ctl;
        float dt = n / fs;
        // sub and head poses
        float k = first ? 1.f : 1.f - std::exp(-dt / 0.015f);
        auto ease = [&](V3 &a, V3 b) { a = a + (sane(b) - a) * k; };
        ease(cab.o, c.cabin.o); ease(cab.x, c.cabin.x); ease(cab.y, c.cabin.y); ease(cab.z, c.cabin.z);
        cab.x = norm3(cab.x, {1, 0, 0}); cab.y = norm3(cab.y, {0, 1, 0}); cab.z = norm3(cab.z, {0, 0, 1});
        ease(W.pos, c.head.o);
        W.right = norm3(W.right + (sane(c.head.x) - W.right) * k, W.right);
        W.up = norm3(W.up + (sane(c.head.y) - W.up) * k, W.up);
        W.fwd = norm3(W.fwd + (sane(c.head.z) * -1.f - W.fwd) * k, W.fwd);
        C.pos = to_sub(W.pos);
        // a head that has not been told about the sub yet is put in the seat
        if (!finitef(C.pos.x) || length(C.pos - V3{0.f, 1.6f, 0.f}) > 3.f) C.pos = {0.f, 1.6f, 0.f};
        C.right = norm3(dir_to_sub(W.right), {1, 0, 0}); C.up = norm3(dir_to_sub(W.up), {0, 1, 0}); C.fwd = norm3(dir_to_sub(W.fwd), {0, 0, -1});
        first = false;

        float al[n] = {0}, ar[n] = {0};          // cabin, dry and close
        float rsend[n] = {0};                    // cabin room send
        float l[n] = {0}, r[n] = {0};            // outside, direct
        float sl[n] = {0}, sr[n] = {0};          // outside, reverb send
        float spl[n] = {0}, spr[n] = {0};        // speech: nothing ducks this
        float mono[n], other[n];

        sea.ambience(guard(c.depth, 10.f), ambience_gain, l, r, sl, sr, n);

        // --- loops ---
        speed_s = clampf(std::fabs(guard(c.speed)), 0.f, 40.f);
        for (int kind = 0; kind < LOOP_COUNT; kind++) {
            LoopCtl lc = c.loop[kind];
            if (kind == LOOP_WATER_RUSH) lc.param = std::max(speed_s, guard(lc.param));
            if (!loops.gen(kind, lc, mono, other, n)) { lsp[kind][0].fresh = lsp[kind][1].fresh = true; continue; }
            V3 pos = sane(lc.pos);
            bool placed = length(pos) > 1e-4f;
            auto cabin = [&](float *m, Spatializer &sp, V3 p, float send) {
                // steady sources go without early reflections: the room send carries them
                sp.update(p, C, fs, false, 1.4f / (0.4f + length(p - C.pos)));
                sp.process(m, al, ar, n, false);
                for (int i = 0; i < n; i++) rsend[i] += m[i] * send;
            };
            switch (kind) {
                case LOOP_THRUSTER:
                    cabin(mono, lsp[kind][0], {-0.95f, 0.6f, 0.45f}, 0.3f);
                    cabin(other, lsp[kind][1], {0.95f, 0.6f, 0.45f}, 0.3f);
                    for (int i = 0; i < n; i++) { sl[i] += mono[i] * 0.10f; sr[i] += other[i] * 0.10f; }
                    break;
                case LOOP_WATER_RUSH:
                    // streaming past both sides of the glass
                    for (int i = 0; i < n; i++) { l[i] += mono[i]; r[i] += other[i]; sl[i] += mono[i] * 0.05f; sr[i] += other[i] * 0.05f; }
                    break;
                case LOOP_CABIN_HUM: cabin(mono, lsp[kind][0], placed ? pos : V3{0.f, 0.7f, 0.5f}, 0.4f); break;
                case LOOP_AIR: cabin(mono, lsp[kind][0], placed ? pos : V3{0.22f, 1.35f, 0.35f}, 0.3f); break;
                case LOOP_SONAR_IDLE: cabin(mono, lsp[kind][0], placed ? pos : V3{0.f, 0.98f, -0.60f}, 0.35f); break;
                case LOOP_ARM_SERVO: cabin(mono, lsp[kind][0], placed ? pos : V3{0.62f, 0.55f, -1.15f}, 0.35f); break;
                case LOOP_RADIO_LINE: cabin(mono, lsp[kind][0], placed ? pos : V3{0.42f, 1.25f, -0.45f}, 0.15f); break;
                case LOOP_KELP: cabin(mono, lsp[kind][0], placed ? pos : V3{-0.9f, 1.0f, -0.55f}, 0.4f); break;
                case LOOP_MACHINE: {
                    V3 p = placed ? pos : V3{-35.f, -320.f, -450.f};
                    outside(mono, p, lsp[kind][0], lair[kind], 70.f, 0.18f, 0.55f, l, r, sl, sr, n);
                } break;
                case LOOP_SEEKER:
                    outside(mono, placed ? pos : to_world({0.f, 0.f, -30.f}), lsp[kind][0], lair[kind], 6.f, 0.08f, 0.45f, l, r, sl, sr, n);
                    break;
                default: break;
            }
        }

        // --- animals ---
        for (int i = 0; i < NC; i++) {
            CreatureSlot &s = beast[i];
            if (!s.used) continue;
            s.render(mono, n, fs);
            outside(mono, sane(s.pos), s.sp, s.air_z, i < 2 ? 25.f : 8.f, i < 2 ? 0.2f : 0.1f, i < 2 ? 0.8f : 0.55f, l, r, sl, sr, n);
        }

        // --- the huge calls ---
        for (auto &v : big) {
            if (!v.used) continue;
            v.render(mono, n, fs);
            outside(mono, sane(v.pos), v.sp, v.air_z, 60.f, 0.35f, v.send, l, r, sl, sr, n);
        }

        // --- one-shots ---
        for (auto &e : events.v) {
            if (!e.used) continue;
            if (e.delay >= n) { e.delay -= n; continue; }
            e.render(mono, n);
            if (e.sea) {
                outside(mono, sane(e.pos), e.sp, e.air_z, 5.f, 0.07f, e.send, l, r, sl, sr, n);
            } else if (!e.room) {
                // the ping: it leaves the sub in every direction at once
                for (int i = 0; i < n; i++) { al[i] += mono[i] * 0.62f; ar[i] += mono[i] * 0.62f; sl[i] += mono[i] * e.send * 0.5f; sr[i] += mono[i] * e.send * 0.5f; }
            } else {
                e.sp.update(sane(e.pos), C, fs, true, 1.f);
                e.sp.process(mono, al, ar, n, true);
                for (int i = 0; i < n; i++) rsend[i] += mono[i] * e.send;
            }
        }

        // --- music: now and then a pad or a single tone, out in the water ---
        float mlev = clampf(guard(c.music), 0.f, 1.5f), mood = clampf(guard(c.mood), 0.f, 1.f);
        if (mlev > 0.001f) {
            music_wait -= dt;
            if (music_wait <= 0.f) {
                music_note(mood, mlev);
                music_wait = rng.range(3.5f, 11.f);
            }
        } else {
            music_wait = std::min(music_wait, 1.5f);
        }
        music_g += (mlev - music_g) * (1.f - std::exp(-dt / 0.4f));
        {
            float level_now = mlev > 0.001f ? 1.f : clampf(music_g * 4.f, 0.f, 1.f);
            float step = (level_now - music_fade) / n;
            for (auto &v : pad) {
                if (!v.used) continue;
                v.render(mono, n, fs);
                float a = std::sqrt(0.5f * (1.f - v.pan)), b = std::sqrt(0.5f * (1.f + v.pan));
                float f = music_fade;
                for (int i = 0; i < n; i++) {
                    float y = mono[i] * f; f += step;
                    l[i] += y * a * 0.45f; r[i] += y * b * 0.45f;
                    sl[i] += y * a * v.send * 0.6f; sr[i] += y * b * v.send * 0.6f;
                }
            }
            music_fade = level_now;
        }

        sea.tail(sl, sr, l, r, n);
        room.process(rsend, al, ar, n);

        // --- recorded clips ---
        bool talking = false;
        float tg = 1.f;
        for (auto &v : clipv) {
            if (!v.used()) continue;
            bool alive = v.render(mono, n);
            v.colour(mono, n);
            if (!v.stopping && alive) { talking = true; tg = clampf(v.gain, 0.35f, 2.f); }
            if (v.route == ROUTE_RADIO) {
                float g = db(mix::SPEECH_RADIO_DB);
                for (int i = 0; i < n; i++) mono[i] *= g;
                V3 p = length(v.pos) > 0.01f ? v.pos : V3{0.42f, 1.25f, -0.45f};
                v.sp.update(p, C, fs, true, 1.f);
                v.sp.process(mono, spl, spr, n, true);
            } else {
                V3 p = length(v.pos) > 0.01f ? v.pos : to_world({0.f, 1.5f, -12.f});
                // clear enough to follow at any range, with its direction kept
                float d = std::max(length(p - W.pos), 8.f);
                float g = db(mix::SPEECH_SEA_DB) * std::max(std::pow(8.f / d, 0.25f), 0.6f);
                for (int i = 0; i < n; i++) mono[i] *= g;
                v.sp.update(p, W, fs, false, 1.f);
                float tl[BLOCK] = {0}, tr[BLOCK] = {0};
                v.sp.process(mono, tl, tr, n, false);
                V3 dir = norm3(p - W.pos, W.fwd);
                float x = clampf(dot(dir, W.right), -1.f, 1.f);
                float gl = std::sqrt(1.f - 0.6f * x), gr = std::sqrt(1.f + 0.6f * x);
                for (int i = 0; i < n; i++) { spl[i] += tl[i] * gl; spr[i] += tr[i] * gr; }
                // a short wet halo from the water
                for (int i = 0; i < n; i++) {
                    float a = halo_a.tap((int)(0.047f * fs)), b = halo_b.tap((int)(0.083f * fs));
                    halo_a.write(mono[i] + 0.25f * b); halo_b.write(mono[i] + 0.25f * a);
                    spl[i] += a * 0.10f; spr[i] += b * 0.10f;
                }
            }
            if (!alive) v.release();
            else if (!v.stopping) status->publish(v.seq, v.seconds());
        }

        // --- master ---
        float peak = 0.f, sq = 0.f;
        float att = 1.f - std::exp(-5.f / LOOK), rel = 1.f - std::exp(-1.f / (0.18f * fs));
        // everything else makes way for speech: a fixed step down, then a
        // ceiling on whatever still crowds the speech band
        if (talking) talk_gain = tg;
        float talk_t = talking ? 1.f : 0.f;
        float talk0 = talk;
        talk += (talk_t - talk) * (1.f - std::exp(-dt / (talking ? 0.05f : 0.35f)));
        if (talk < 1e-4f) talk = 0.f;
        float duck0 = lerpf(1.f, db(mix::SPEECH_DUCK_DB), talk0), dduck = (lerpf(1.f, db(mix::SPEECH_DUCK_DB), talk) - duck0) / n;
        float ceil_sq = db(mix::SPEECH_CEIL_DB) * talk_gain; ceil_sq *= ceil_sq;
        float cap_att = 1.f - std::exp(-1.f / (0.004f * fs)), cap_rel = 1.f - std::exp(-1.f / (0.3f * fs));
        for (int i = 0; i < n; i++) {
            float bl = (al[i] + l[i]) * duck0, br = (ar[i] + r[i]) * duck0;
            duck0 += dduck;
            float mid = band_lp.lp(band_hp.hp((bl + br) * 0.5f + 1e-18f));
            float q = mid * mid;
            cap_env += (q - cap_env) * (q > cap_env ? cap_att : cap_rel);
            float cg = 1.f;
            if (talk > 0.f && cap_env > ceil_sq) cg = lerpf(1.f, std::sqrt(ceil_sq / cap_env), talk);
            cap_g += (cg - cap_g) * (cg < cap_g ? cap_att : cap_rel);
            float x = guard(dcl.tick(guard(bl * cap_g + spl[i]))), y = guard(dcr.tick(guard(br * cap_g + spr[i])));
            // look-ahead limiter: untouched below -2 dBFS, never reaches full scale
            float m = std::max(std::fabs(x), std::fabs(y));
            float want = m > 0.8f ? 0.8f / m : 1.f;
            if (want <= lim_held) { lim_held = want; lim_hold = LOOK; }
            else if (--lim_hold <= 0) lim_held = want;
            lim_env += (lim_held - lim_env) * (lim_held < lim_env ? att : rel);
            float dx = look_l[lim_w], dy = look_r[lim_w];
            look_l[lim_w] = x; look_r[lim_w] = y;
            if (++lim_w >= LOOK) lim_w = 0;
            x = soft(dx * lim_env); y = soft(dy * lim_env);
            ol[i] = x; orr[i] = y;
            peak = std::max(peak, std::max(std::fabs(x), std::fabs(y)));
            sq += 0.5f * (x * x + y * y);
        }
        if (!finitef(dcl.y1) || !finitef(dcr.y1)) { dcl.reset(); dcr.reset(); }
        if (!finitef(cap_env) || !finitef(cap_g)) { cap_env = 0.f; cap_g = 1.f; band_hp.reset(); band_lp.reset(); }
        meter_sq += (sq / n - meter_sq) * (1.f - std::exp(-dt / 0.15f));
        meter_pk = std::max(peak, meter_pk * std::exp(-dt / 0.4f));
        out_rms.store(std::sqrt(std::max(meter_sq, 0.f)), std::memory_order_relaxed);
        out_peak.store(meter_pk, std::memory_order_relaxed);
    }

    float music_g = 0.f, music_fade = 0.f;
    Delay<(1 << 15)> halo_a, halo_b;

    static inline float soft(float x) {
        const float T = 0.8f, C_ = 0.97f;
        float a = std::fabs(x);
        if (a <= T) return x;
        float y = T + (C_ - T) * std::tanh((a - T) / (C_ - T));
        return x < 0 ? -y : y;
    }
};

} // namespace abyss
