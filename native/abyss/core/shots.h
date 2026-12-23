// The catalogue of one-shots. Each is rendered by an EventVoice (modal
// resonators, shaped noise, gliding tones, stick-slip) and randomised.
#pragma once
#include "events.h"
#include "mix.h"

namespace abyss {

// sounds that happen inside the bubble; their positions are in sub space
inline bool cabin_kind(int k) {
    switch (k) {
        case EVENT_HULL_GROAN: case EVENT_GLASS_TICK: case EVENT_LIGHT_SWITCH: case EVENT_POWER_DOWN:
        case EVENT_POWER_UP: case EVENT_CHIME: case EVENT_RADIO_CLICK: case EVENT_KNOB:
        case EVENT_GRAB: case EVENT_CLOTH: return true;
        default: return false;
    }
}
inline V3 cabin_default(int k) {
    switch (k) {
        case EVENT_LIGHT_SWITCH: return {0.16f, 1.98f, -0.30f};
        case EVENT_POWER_DOWN: case EVENT_POWER_UP: return {0.0f, 0.7f, 0.45f};
        case EVENT_CHIME: return {0.0f, 0.98f, -0.60f};
        case EVENT_RADIO_CLICK: return {0.42f, 1.25f, -0.45f};
        case EVENT_KNOB: return {0.0f, 0.90f, -0.46f};
        case EVENT_GRAB: return {-0.27f, 1.10f, -0.42f};
        case EVENT_CLOTH: return {0.0f, 1.2f, 0.1f};
        case EVENT_HULL_GROAN: return {-0.8f, 1.6f, 0.4f};
        case EVENT_GLASS_TICK: return {0.55f, 1.8f, -0.85f};
        default: return {0.f, 1.2f, -0.6f};
    }
}

struct Events {
    static constexpr int NV = 48;
    EventVoice v[NV];
    Rng rng;
    float fs = 48000.f;

    void init(float sr, uint32_t seed) { fs = sr; rng.seed(seed); }

    EventVoice *alloc(V3 pos, bool sea, float delay_s = 0.f) {
        EventVoice *best = nullptr;
        for (auto &e : v)
            if (!e.used) { best = &e; break; }
        if (!best) {
            float lv = 1e9f;
            for (auto &e : v)
                if (e.delay <= 0 && e.level < lv) { lv = e.level; best = &e; }
            if (!best || lv > 0.01f) return nullptr;   // never cut something audible
        }
        best->begin(fs, rng.next());
        best->pos = pos;
        best->sea = sea;
        best->delay = (int)(delay_s * fs);
        return best;
    }

    float jit(float x, float amt) { return x * (1.f + amt * rng.bi()); }

    // kind must be valid; pos already in the right space
    void trigger(int kind, V3 pos, float st, float param) {
        st = clampf(guard(st), 0.f, 1.5f);
        param = guard(param);
        if (st <= 0.f) return;
        const bool sea = !cabin_kind(kind);
        EventVoice *e = alloc(pos, sea);
        if (!e) return;
        const float g = db(mix::EVENT_DB[kind]) * st;
        e->gain = g;
        switch (kind) {
            case EVENT_PING: {
                e->sea = false; e->room = false; e->dur = 5.0f; e->send = 1.0f;
                float f = jit(1174.7f, 0.002f);
                e->tone(0.f, 0.007f, 0.62f, 0.55f, f * 1.035f, f, 0.07f);
                e->tone(0.f, 0.02f, 1.05f, 0.24f, f * 1.0035f, f * 1.0035f, 1.f);
                e->tone(0.f, 0.03f, 0.80f, 0.13f, f * 1.498f, f * 1.498f, 1.f);
                e->tone(0.f, 0.004f, 0.30f, 0.09f, f * 2.003f, f * 2.003f, 1.f);
                e->tone(0.01f, 0.05f, 0.9f, 0.10f, f * 0.4995f, f * 0.4995f, 1.f);
                e->noise(0.f, 0.001f, 0.02f, 0.20f, 1, 2400.f, 0, 0, 1.2f);
            } break;
            case EVENT_PING_ECHO: {
                e->send = 0.75f;
                if (param < 0.33f) {            // rock: a dull, grainy slap
                    e->dur = 1.2f;
                    e->noise(0.f, 0.008f, 0.09f, 1.1f, 1, jit(820.f, 0.15f), 520.f, 0.2f, 2.2f, 90.f);
                    e->noise(0.07f, 0.02f, 0.16f, 0.5f, 1, jit(620.f, 0.2f), 430.f, 0.3f, 2.f, 60.f);
                    e->tone(0.f, 0.006f, 0.10f, 0.30f, 1060.f, 940.f, 0.08f);
                } else if (param < 0.66f) {     // hollow steel: it rings
                    e->dur = 3.2f;
                    const float ratio[7] = {1.f, 1.34f, 1.83f, 2.31f, 2.92f, 3.71f, 4.6f};
                    float f = jit(470.f, 0.04f);
                    for (int k = 0; k < 7; k++) e->mode(f * jit(ratio[k], 0.01f), 2.0f / (1.f + 0.3f * k), 0.30f - 0.025f * k);
                    e->tone(0.f, 0.006f, 0.5f, 0.22f, 1176.f, 1168.f, 0.1f);
                    e->noise(0.f, 0.001f, 0.012f, 0.5f, 1, 1900.f, 0, 0, 1.f);
                } else {                        // anything else: two answering tones
                    e->dur = 4.5f;
                    e->tone(0.f, 0.05f, 0.7f, 0.30f, 784.f, 587.f, 0.35f, 0.25f);
                    e->tone(0.f, 0.08f, 0.9f, 0.24f, 790.f, 591.f, 0.35f);
                    e->tone(0.62f, 0.35f, 1.1f, 0.34f, 440.f, 698.f, 0.9f, 0.3f);
                    e->tone(0.64f, 0.4f, 1.2f, 0.22f, 446.f, 705.f, 0.9f);
                    e->noise(0.f, 0.1f, 0.6f, 0.10f, 1, 1500.f, 2600.f, 0.8f, 6.f);
                }
            } break;
            case EVENT_CLAW_GRAB: {
                e->dur = 0.9f; e->send = 0.2f; e->drive = 4.0f;
                e->tone(0.f, 0.012f, 0.05f, 0.14f, 520.f, 880.f, 0.06f, 0.5f);      // motor taking up
                e->noise(0.085f, 0.0005f, 0.012f, 1.0f, 0, jit(2800.f, 0.2f), 0, 0, 0.8f);
                EventVoice *c = alloc(pos, true, 0.085f);                              // the fingers close
                if (c) {
                    c->dur = 0.8f; c->send = 0.25f; c->gain = g; c->drive = 4.0f;
                    c->mode(jit(370.f, 0.08f), 0.18f, 0.40f); c->mode(jit(910.f, 0.08f), 0.14f, 0.34f);
                    c->mode(jit(1780.f, 0.08f), 0.09f, 0.24f); c->mode(jit(3100.f, 0.08f), 0.05f, 0.12f);
                    c->noise(0.f, 0.0004f, 0.006f, 0.7f, 1, 2300.f, 0, 0, 0.8f);
                }
            } break;
            case EVENT_CLAW_DROP: {
                e->dur = 1.4f; e->send = 0.3f; e->drive = 6.0f;
                e->tone(0.f, 0.002f, 0.07f, 0.45f, 240.f, 120.f, 0.03f, 0.7f);
                e->noise(0.f, 0.001f, 0.035f, 0.9f, 0, jit(1900.f, 0.2f), 500.f, 0.05f, 0.8f);
                e->mode(jit(430.f, 0.1f), 0.35f, 0.34f); e->mode(jit(1040.f, 0.1f), 0.26f, 0.26f);
                e->mode(jit(1690.f, 0.1f), 0.18f, 0.18f); e->mode(jit(2710.f, 0.1f), 0.1f, 0.1f);
                for (int k = 0; k < 3; k++) {                                          // it settles
                    EventVoice *r = alloc(pos, true, 0.11f + 0.09f * k + 0.04f * rng.uni());
                    if (!r) break;
                    r->dur = 0.5f; r->send = 0.25f; r->gain = g * (0.45f - 0.11f * k);
                    r->mode(jit(980.f, 0.3f), 0.1f, 0.4f); r->mode(jit(2150.f, 0.3f), 0.06f, 0.25f);
                    r->noise(0.f, 0.0004f, 0.004f, 0.6f, 1, 1800.f, 0, 0, 0.8f);
                }
            } break;
            case EVENT_BUMP: {
                e->send = 0.3f; e->drive = 6.0f;
                if (param < 0.5f) {             // rock: crunch and thud
                    e->dur = 1.3f;
                    e->tone(0.f, 0.003f, 0.13f, 0.60f, jit(170.f, 0.1f), 58.f, 0.05f, 0.8f);
                    e->noise(0.f, 0.001f, 0.06f, 1.0f, 0, jit(1500.f, 0.2f), 350.f, 0.07f, 0.8f);
                    e->noise(0.01f, 0.01f, 0.22f, 0.8f, 1, jit(1100.f, 0.3f), 700.f, 0.2f, 1.3f, 70.f);
                    e->mode(jit(330.f, 0.1f), 0.2f, 0.22f); e->mode(jit(610.f, 0.1f), 0.12f, 0.16f);
                } else if (param < 1.5f) {      // steel: a clang
                    e->dur = 2.6f;
                    const float ratio[8] = {1.f, 1.59f, 2.14f, 2.92f, 3.6f, 4.7f, 6.1f, 8.3f};
                    float f = jit(214.f, 0.08f);
                    for (int k = 0; k < 8; k++) e->mode(f * jit(ratio[k], 0.02f), 1.5f / (1.f + 0.25f * k), 0.30f - 0.022f * k);
                    e->tone(0.f, 0.002f, 0.09f, 0.45f, 160.f, 70.f, 0.04f, 0.6f);
                    e->noise(0.f, 0.0005f, 0.015f, 0.8f, 0, 3200.f, 0, 0, 0.8f);
                } else {                        // glass: a bright, frightening knock
                    e->dur = 1.6f;
                    float f = jit(1240.f, 0.05f);
                    e->mode(f, 0.55f, 0.38f); e->mode(f * 1.006f, 0.5f, 0.2f); e->mode(f * 2.32f, 0.3f, 0.2f); e->mode(f * 3.9f, 0.14f, 0.1f);
                    e->tone(0.f, 0.002f, 0.06f, 0.55f, 330.f, 150.f, 0.02f, 0.6f);
                    e->noise(0.f, 0.0004f, 0.008f, 0.6f, 1, 2600.f, 0, 0, 0.8f);
                }
            } break;
            case EVENT_SCRAPE: {
                float d = param > 0.2f ? clampf(param, 0.3f, 5.f) : rng.range(0.7f, 1.8f);
                e->dur = d + 0.6f; e->send = 0.3f; e->gain = g;
                float f = jit(360.f, 0.15f);
                const float ratio[8] = {1.f, 1.57f, 2.23f, 3.01f, 3.9f, 5.2f, 6.8f, 8.1f};
                for (int k = 0; k < 8; k++) e->mode(f * jit(ratio[k], 0.04f), rng.range(0.05f, 0.18f), 0.34f - 0.028f * k, false);
                e->ex_dur = d; e->ex_r0 = rng.range(60.f, 120.f); e->ex_r1 = e->ex_r0 * rng.range(0.5f, 1.6f);
                e->ex_amp = 0.5f; e->ex_jit = 0.3f; e->ex_att = d * 0.15f; e->ex_rel = d * 0.3f;
                e->noise(0.f, d * 0.2f, d * 0.8f, 0.35f, 1, jit(1400.f, 0.2f), 900.f, d * 0.5f, 1.5f, 55.f);
                e->drive = 0.6f;
            } break;
            case EVENT_HULL_GROAN: {
                float d = param > 0.5f ? clampf(param, 1.f, 8.f) : rng.range(1.6f, 3.8f);
                e->structure = true; e->dur = d + 1.2f; e->send = 0.5f; e->gain = g;
                float f = rng.range(190.f, 300.f);
                const float ratio[8] = {1.f, 1.47f, 2.09f, 2.56f, 3.39f, 4.18f, 5.43f, 6.8f};
                for (int k = 0; k < 8; k++) e->mode(f * jit(ratio[k], 0.04f), rng.range(0.15f, 0.55f), (0.24f - 0.018f * k) * jit(1.f, 0.4f), false);
                e->ex_dur = d; e->ex_r0 = rng.range(14.f, 32.f); e->ex_r1 = e->ex_r0 * rng.range(0.55f, 2.4f);
                e->ex_amp = 0.5f; e->ex_jit = 0.16f; e->ex_att = d * 0.35f; e->ex_rel = d * 0.4f;
                e->noise(0.f, d * 0.4f, d * 0.6f, 0.10f, 1, f * 2.f, f * 3.f, d, 6.f, 14.f);
                e->drive = 0.5f;
            } break;
            case EVENT_GLASS_TICK: {
                e->dur = 0.7f; e->send = 0.45f;
                float f = rng.range(2100.f, 3400.f);
                e->mode(f, 0.16f, 0.5f); e->mode(f * 1.53f, 0.08f, 0.22f); e->mode(f * 0.47f, 0.09f, 0.18f);
                e->noise(0.f, 0.0002f, 0.001f, 0.6f, 2, 3000.f, 0, 0, 0.7f);
            } break;
            case EVENT_LIGHT_SWITCH: {
                e->dur = 0.7f; e->send = 0.35f; e->drive = 3.0f;
                e->mode(jit(1150.f, 0.06f), 0.035f, 0.4f); e->mode(jit(2900.f, 0.06f), 0.02f, 0.25f); e->mode(jit(420.f, 0.1f), 0.07f, 0.4f);
                e->noise(0.f, 0.0006f, 0.003f, 0.7f, 1, 2100.f, 0, 0, 0.8f);
                e->noise(0.045f, 0.0006f, 0.004f, 0.6f, 1, 1600.f, 0, 0, 0.8f);
                e->tone(0.05f, 0.03f, 0.14f, 0.06f, 600.f, 800.f, 0.05f, 0.6f);      // lamps striking
            } break;
            case EVENT_POWER_DOWN: {
                e->dur = 3.2f; e->send = 0.3f;
                e->tone(0.f, 0.02f, 0.9f, 0.30f, 880.f, 70.f, 0.8f, 0.6f);
                e->tone(0.f, 0.02f, 0.7f, 0.18f, 1320.f, 130.f, 0.7f);
                e->noise(0.f, 0.01f, 0.6f, 0.30f, 1, 1600.f, 250.f, 0.7f, 1.2f);
                e->mode(jit(610.f, 0.05f), 0.09f, 0.4f); e->mode(jit(1730.f, 0.05f), 0.05f, 0.2f);
                e->noise(0.f, 0.0003f, 0.004f, 0.8f, 2, 1500.f, 0, 0, 0.7f);
            } break;
            case EVENT_POWER_UP: {
                e->dur = 3.0f; e->send = 0.3f;
                e->tone(0.05f, 0.7f, 0.8f, 0.24f, 110.f, 760.f, 0.55f, 0.6f);
                e->tone(0.2f, 0.8f, 0.7f, 0.12f, 300.f, 1520.f, 0.55f);
                e->noise(0.05f, 0.6f, 0.6f, 0.22f, 1, 300.f, 1800.f, 0.6f, 1.2f);
                e->mode(jit(610.f, 0.05f), 0.09f, 0.4f); e->mode(jit(1730.f, 0.05f), 0.05f, 0.2f);
                e->noise(0.f, 0.0003f, 0.004f, 0.8f, 2, 1500.f, 0, 0, 0.7f);
            } break;
            case EVENT_DOLPHIN_CLICKS: {
                e->dur = 2.6f; e->send = 0.45f;
                float f = rng.range(2400.f, 3600.f);
                e->mode(f, 0.006f, 0.40f, false); e->mode(f * 1.71f, 0.004f, 0.3f, false); e->mode(f * 0.63f, 0.008f, 0.25f, false);
                e->ex_dur = rng.range(0.7f, 1.3f); e->ex_r0 = rng.range(14.f, 26.f); e->ex_r1 = rng.range(60.f, 130.f);
                e->ex_amp = 1.2f; e->ex_jit = 0.08f; e->ex_att = 0.02f; e->ex_rel = 0.05f; e->ex_kind = 1;
                for (int k = 0; k < 4; k++) {   // whistles
                    float a = 0.25f + 0.42f * k + 0.15f * rng.uni(), lo = rng.range(1500.f, 2400.f), hi = lo * rng.range(1.4f, 2.0f);
                    bool up = rng.uni() < 0.6f;
                    e->tone(a, 0.05f, rng.range(0.08f, 0.18f), 0.16f, up ? lo : hi, up ? hi : lo, 0.12f, 0.15f);
                }
            } break;
            case EVENT_FISH_BURST: {
                e->dur = 1.1f; e->send = 0.25f;
                e->noise(0.f, 0.03f, 0.13f, 0.8f, 1, jit(700.f, 0.3f), 1900.f, 0.15f, 1.1f, 55.f);
                e->noise(0.04f, 0.05f, 0.18f, 0.55f, 1, jit(1600.f, 0.3f), 800.f, 0.2f, 1.4f, 40.f);
                e->noise(0.f, 0.02f, 0.10f, 0.7f, 0, 420.f, 0, 0, 0.8f, 24.f);
                for (int k = 0; k < 4; k++)
                    e->tone(rng.range(0.02f, 0.3f), 0.003f, 0.018f, 0.16f, rng.range(600.f, 1400.f), rng.range(1500.f, 2800.f), 0.05f);
            } break;
            case EVENT_BUBBLES: {
                int n = 10 + (int)(clampf(param, 0.f, 1.f) * 20.f);
                EventVoice *c = e;
                float at = 0.f;
                c->dur = 0.5f;
                for (int k = 0; k < n; k++) {
                    int slot = k % 6;
                    if (k && slot == 0) { c = alloc(pos, true, at); if (!c) break; }
                    float t0 = slot * rng.range(0.03f, 0.09f);
                    float f = rng.range(320.f, 1500.f);
                    c->tone(t0, 0.003f, rng.range(0.012f, 0.05f), rng.range(0.12f, 0.34f), f, f * rng.range(1.5f, 2.1f), 0.06f);   // bubbles chirp upwards
                    c->dur = std::max(c->dur, t0 + 0.4f); c->send = 0.3f; c->gain = g;
                    at += rng.range(0.02f, 0.06f);
                }
            } break;
            case EVENT_STEEL_GROAN: {
                float d = param > 0.5f ? clampf(param, 1.f, 9.f) : rng.range(3.f, 6.f);
                e->dur = d + 2.5f; e->send = 0.7f; e->gain = g;
                float f = rng.range(150.f, 260.f);
                const float ratio[10] = {1.f, 1.41f, 2.08f, 2.77f, 3.4f, 4.3f, 5.5f, 7.1f, 9.3f, 11.7f};
                for (int k = 0; k < 10; k++) e->mode(f * jit(ratio[k], 0.04f), rng.range(0.5f, 1.5f), (0.20f - 0.012f * k) * jit(1.f, 0.4f), false);
                e->ex_dur = d; e->ex_r0 = rng.range(9.f, 24.f); e->ex_r1 = e->ex_r0 * rng.range(1.5f, 4.f);
                e->ex_amp = 0.45f; e->ex_jit = 0.08f; e->ex_att = d * 0.3f; e->ex_rel = d * 0.3f;
                e->noise(0.f, d * 0.4f, d * 0.6f, 0.09f, 1, f * 3.f, f * 4.5f, d, 9.f, 11.f);
                e->drive = 0.6f;
            } break;
            case EVENT_CHIME: {
                e->dur = 0.01f;
                for (int note = 0; note < 3; note++) {
                    EventVoice *c = alloc(pos, false, note * 0.13f);
                    if (!c) break;
                    c->dur = 2.2f; c->send = 0.4f; c->gain = g;
                    const float hz[3] = {587.33f, 880.f, 1174.66f};
                    float f = hz[note];
                    c->mode(f, 1.2f, 0.36f); c->mode(f * 1.002f, 1.0f, 0.14f); c->mode(f * 2.0f, 0.45f, 0.11f); c->mode(f * 3.01f, 0.2f, 0.05f);
                    c->noise(0.f, 0.0003f, 0.002f, 0.14f, 1, 2600.f, 0, 0, 1.f);
                }
            } break;
            case EVENT_RADIO_CLICK: {
                bool closing = param >= 0.5f;
                e->dur = 0.35f; e->send = 0.15f; e->drive = 3.0f;
                e->noise(0.f, 0.0002f, 0.003f, 1.1f, 1, jit(1900.f, 0.08f), 0, 0, 0.8f);
                e->mode(jit(closing ? 640.f : 980.f, 0.04f), 0.035f, 0.5f);
                e->noise(0.012f, 0.008f, closing ? 0.035f : 0.08f, 0.30f, 1, 2000.f, 0, 0, 0.8f);
            } break;
            case EVENT_KNOB: {
                e->dur = 0.3f; e->send = 0.3f; e->drive = 3.0f;
                float f = jit(1900.f, 0.07f);
                e->mode(f, 0.03f, 0.4f); e->mode(f * 1.81f, 0.02f, 0.25f); e->mode(jit(520.f, 0.1f), 0.07f, 0.4f);
                e->noise(0.f, 0.0003f, 0.0025f, 0.7f, 2, 2500.f, 0, 0, 0.7f);
            } break;
            case EVENT_GRAB: {
                e->dur = 0.45f; e->send = 0.2f;
                e->noise(0.f, 0.002f, 0.018f, 0.9f, 0, jit(1400.f, 0.3f), 0, 0, 0.7f);
                e->noise(0.01f, 0.02f, 0.05f, 0.25f, 1, jit(2200.f, 0.3f), 0, 0, 0.8f, 70.f);
                e->mode(jit(590.f, 0.2f), 0.12f, 0.2f); e->mode(jit(1370.f, 0.2f), 0.08f, 0.12f); e->mode(jit(2900.f, 0.2f), 0.04f, 0.05f);
                e->tone(0.f, 0.003f, 0.025f, 0.35f, 290.f, 160.f, 0.02f, 0.5f);
            } break;
            case EVENT_CLOTH: {
                e->dur = 0.8f; e->send = 0.1f;
                e->noise(0.f, 0.09f, 0.16f, 0.8f, 1, jit(1400.f, 0.3f), jit(2600.f, 0.3f), 0.25f, 0.6f, 45.f);
                e->noise(0.02f, 0.05f, 0.2f, 0.6f, 0, 600.f, 0, 0, 0.7f, 18.f);
            } break;
            default: e->used = false; break;
        }
    }
};

} // namespace abyss
