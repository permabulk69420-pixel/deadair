// Control data: what the game tells the engine. Lock-free hand-off from the
// game (single producer) thread to the audio (single consumer) thread.
#pragma once
#include <atomic>
#include "clips.h"
#include "dsp.h"
#include "vec.h"

namespace abyss {

enum LoopKind {
    LOOP_THRUSTER = 0, LOOP_WATER_RUSH, LOOP_CABIN_HUM, LOOP_AIR, LOOP_SONAR_IDLE,
    LOOP_ARM_SERVO, LOOP_RADIO_LINE, LOOP_MACHINE, LOOP_SEEKER, LOOP_KELP, LOOP_COUNT
};
enum EventKind {
    EVENT_PING = 0, EVENT_PING_ECHO, EVENT_CLAW_GRAB, EVENT_CLAW_DROP, EVENT_BUMP, EVENT_SCRAPE,
    EVENT_HULL_GROAN, EVENT_GLASS_TICK, EVENT_LIGHT_SWITCH, EVENT_POWER_DOWN, EVENT_POWER_UP,
    EVENT_WHALE, EVENT_DOLPHIN_CLICKS, EVENT_FISH_BURST, EVENT_BUBBLES, EVENT_STEEL_GROAN,
    EVENT_MACHINE_CALL, EVENT_SEEKER_CALL, EVENT_CHIME, EVENT_RADIO_CLICK, EVENT_KNOB,
    EVENT_GRAB, EVENT_CLOTH, EVENT_COUNT
};

struct LoopCtl { V3 pos; float level = 0.f, param = 0.f, param2 = 0.f; };
struct Event { int kind = 0; V3 pos; float strength = 0.f, param = 0.f; };

// a rigid frame: origin and three unit axes (-Z is forward)
struct Frame {
    V3 o{0.f, 0.f, 0.f}, x{1.f, 0.f, 0.f}, y{0.f, 1.f, 0.f}, z{0.f, 0.f, 1.f};
};

struct Controls {
    Frame head{{0.f, -8.4f, 0.f}}, cabin{{0.f, -10.f, 0.f}};
    float depth = 10.f, speed = 0.f, mood = 0.f, music = 0.f;
    LoopCtl loop[LOOP_COUNT];
    Controls() { loop[LOOP_WATER_RUSH].level = 1.f; }
};

// Every field is its own atomic: a set_* call can never be lost, and tearing
// between fields is harmless because everything is smoothed downstream.
struct SharedControls {
    static constexpr int I_HEAD = 0, I_CABIN = 12, I_DEPTH = 24, I_SPEED = 25, I_MOOD = 26, I_MUSIC = 27,
                         I_LOOP = 28, LOOP_F = 6, NF = I_LOOP + LOOP_COUNT * LOOP_F;
    std::atomic<float> f[NF];

    static constexpr unsigned QN = 512;   // one-shot queue
    Event q[QN];
    std::atomic<unsigned> qw{0}, qr{0};
    std::atomic<bool> consuming{false};   // one consumer at a time (never blocks)

    SharedControls() {
        for (auto &a : f) a.store(0.f, std::memory_order_relaxed);
        Controls d;
        put_frame(I_HEAD, d.head); put_frame(I_CABIN, d.cabin);
        put(I_DEPTH, d.depth);
        put_loop(LOOP_WATER_RUSH, d.loop[LOOP_WATER_RUSH]);
    }

    void put(int i, float v) { if (finitef(v)) f[i].store(v, std::memory_order_relaxed); }
    float get(int i) const { return f[i].load(std::memory_order_relaxed); }
    void put3(int i, V3 v) { put(i, v.x); put(i + 1, v.y); put(i + 2, v.z); }
    V3 get3(int i) const { return {get(i), get(i + 1), get(i + 2)}; }
    void put_frame(int i, const Frame &r) { put3(i, r.o); put3(i + 3, r.x); put3(i + 6, r.y); put3(i + 9, r.z); }
    Frame get_frame(int i) const { return {get3(i), get3(i + 3), get3(i + 6), get3(i + 9)}; }
    void put_loop(int k, const LoopCtl &c) {
        int i = I_LOOP + k * LOOP_F;
        put3(i, c.pos); put(i + 3, c.level); put(i + 4, c.param); put(i + 5, c.param2);
    }

    void read_all(Controls &c) const {
        c.head = get_frame(I_HEAD); c.cabin = get_frame(I_CABIN);
        c.depth = get(I_DEPTH); c.speed = get(I_SPEED); c.mood = get(I_MOOD); c.music = get(I_MUSIC);
        for (int k = 0; k < LOOP_COUNT; k++) {
            int i = I_LOOP + k * LOOP_F;
            c.loop[k].pos = get3(i);
            c.loop[k].level = get(i + 3); c.loop[k].param = get(i + 4); c.loop[k].param2 = get(i + 5);
        }
    }
    static constexpr unsigned CN = 64;    // clip command queue
    ClipCmd cq[CN];
    std::atomic<unsigned> cw{0}, cr{0};
    bool push_clip(const ClipCmd &c) {
        unsigned w = cw.load(std::memory_order_relaxed);
        if (w - cr.load(std::memory_order_acquire) >= CN) return false;
        cq[w % CN] = c;
        cw.store(w + 1, std::memory_order_release);
        return true;
    }
    bool pop_clip(ClipCmd &c) {
        unsigned r = cr.load(std::memory_order_relaxed);
        if (r == cw.load(std::memory_order_acquire)) return false;
        c = cq[r % CN];
        cr.store(r + 1, std::memory_order_release);
        return true;
    }
    bool push(const Event &e) {
        unsigned w = qw.load(std::memory_order_relaxed);
        if (w - qr.load(std::memory_order_acquire) >= QN) return false;
        q[w % QN] = e;
        qw.store(w + 1, std::memory_order_release);
        return true;
    }
    bool pop(Event &e) {
        unsigned r = qr.load(std::memory_order_relaxed);
        if (r == qw.load(std::memory_order_acquire)) return false;
        e = q[r % QN];
        qr.store(r + 1, std::memory_order_release);
        return true;
    }
};

} // namespace abyss
