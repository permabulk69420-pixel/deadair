// Control data: what the game tells the engine. Lock-free hand-off from the
// game (single producer) thread to the audio (single consumer) thread.
#pragma once
#include <atomic>
#include "dsp.h"

namespace abyss {

enum LoopKind {
    LOOP_ROOM_TONE = 0, LOOP_LAMP_BUZZ, LOOP_RECORDER, LOOP_DYNAMO, LOOP_LEAK_A,
    LOOP_LEAK_B, LOOP_WATER, LOOP_PUMP_SUCK, LOOP_DISH_MOTOR, LOOP_SCRAPE, LOOP_COUNT
};
enum EventKind {
    EVENT_KNOCK = 0, EVENT_GROAN, EVENT_CREAK, EVENT_BURST, EVENT_DRIP, EVENT_RATCHET,
    EVENT_CLUNK, EVENT_RELAY, EVENT_CLOTH, EVENT_BELL, EVENT_GRAB, EVENT_TICK, EVENT_COUNT
};

struct V3 {
    float x = 0, y = 0, z = 0;
};
inline V3 operator+(V3 a, V3 b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
inline V3 operator-(V3 a, V3 b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
inline V3 operator*(V3 a, float s) { return {a.x * s, a.y * s, a.z * s}; }
inline float dot(V3 a, V3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
inline float length(V3 a) { return std::sqrt(dot(a, a)); }

// spec convention: yaw 0 = -Z, positive clockwise seen from above
inline V3 cyl(float yaw_deg, float r, float y) {
    float a = yaw_deg * PI / 180.f;
    return {r * std::sin(a), y, -r * std::cos(a)};
}

struct LoopCtl { V3 pos; float level = 0.f, param = 0.f; };
struct Event { int kind = 0; V3 pos; float strength = 0.f, param = 0.f; };

struct Controls {
    V3 head_pos{0.f, 1.6f, 0.f};
    V3 head_right{1.f, 0.f, 0.f}, head_up{0.f, 1.f, 0.f}, head_fwd{0.f, 0.f, -1.f};
    float headphones = 0.f;
    float hydro_gain = 0.f, hydro_noise = 0.f;
    bool player_on = false;
    float player_p = 0.5f, player_tone = 0.f, player_power = 1.f;
    V3 creature_pos{0.f, 0.f, -100.f};
    bool voice_on = false;
    float c_p = 0.5f, c_loud = 0.f, c_growl = 0.f, c_breath = 0.f, c_tone = 0.3f, c_borrow = 0.f;
    LoopCtl loop[LOOP_COUNT];
    float flood = 0.f;
    float power = 1.f;
};

// Every field is its own atomic: a set_* call can never be lost, and tearing
// between fields is harmless because everything is smoothed downstream.
struct SharedControls {
    static constexpr int NF = 12 + 1 + 2 + 4 + 11 + LOOP_COUNT * 5 + 2;
    std::atomic<float> f[NF];

    static constexpr unsigned QN = 512;   // one-shot queue
    Event q[QN];
    std::atomic<unsigned> qw{0}, qr{0};
    std::atomic<bool> consuming{false};   // one consumer at a time (never blocks)

    SharedControls() {
        Controls d;
        write_all(d);
    }
    static constexpr int I_LISTEN = 0, I_PHONES = 12, I_HYDRO = 13, I_PLAYER = 15, I_CREATURE = 19,
                         I_LOOP = 30, I_FLOOD = 30 + LOOP_COUNT * 5, I_POWER = I_FLOOD + 1;

    void put(int i, float v) { if (finitef(v)) f[i].store(v, std::memory_order_relaxed); }
    float get(int i) const { return f[i].load(std::memory_order_relaxed); }
    void put3(int i, V3 v) { put(i, v.x); put(i + 1, v.y); put(i + 2, v.z); }
    V3 get3(int i) const { return {get(i), get(i + 1), get(i + 2)}; }

    void write_all(const Controls &c) {
        put3(I_LISTEN, c.head_pos); put3(I_LISTEN + 3, c.head_right);
        put3(I_LISTEN + 6, c.head_up); put3(I_LISTEN + 9, c.head_fwd);
        put(I_PHONES, c.headphones);
        put(I_HYDRO, c.hydro_gain); put(I_HYDRO + 1, c.hydro_noise);
        put(I_PLAYER, c.player_on ? 1.f : 0.f); put(I_PLAYER + 1, c.player_p);
        put(I_PLAYER + 2, c.player_tone); put(I_PLAYER + 3, c.player_power);
        put3(I_CREATURE, c.creature_pos);
        put(I_CREATURE + 3, c.voice_on ? 1.f : 0.f); put(I_CREATURE + 4, c.c_p);
        put(I_CREATURE + 5, c.c_loud); put(I_CREATURE + 6, c.c_growl);
        put(I_CREATURE + 7, c.c_breath); put(I_CREATURE + 8, c.c_tone);
        put(I_CREATURE + 9, c.c_borrow); put(I_CREATURE + 10, 0.f);
        for (int k = 0; k < LOOP_COUNT; k++) {
            put3(I_LOOP + k * 5, c.loop[k].pos);
            put(I_LOOP + k * 5 + 3, c.loop[k].level);
            put(I_LOOP + k * 5 + 4, c.loop[k].param);
        }
        put(I_FLOOD, c.flood); put(I_POWER, c.power);
    }
    void read_all(Controls &c) const {
        c.head_pos = get3(I_LISTEN); c.head_right = get3(I_LISTEN + 3);
        c.head_up = get3(I_LISTEN + 6); c.head_fwd = get3(I_LISTEN + 9);
        c.headphones = get(I_PHONES);
        c.hydro_gain = get(I_HYDRO); c.hydro_noise = get(I_HYDRO + 1);
        c.player_on = get(I_PLAYER) > 0.5f; c.player_p = get(I_PLAYER + 1);
        c.player_tone = get(I_PLAYER + 2); c.player_power = get(I_PLAYER + 3);
        c.creature_pos = get3(I_CREATURE);
        c.voice_on = get(I_CREATURE + 3) > 0.5f; c.c_p = get(I_CREATURE + 4);
        c.c_loud = get(I_CREATURE + 5); c.c_growl = get(I_CREATURE + 6);
        c.c_breath = get(I_CREATURE + 7); c.c_tone = get(I_CREATURE + 8);
        c.c_borrow = get(I_CREATURE + 9);
        for (int k = 0; k < LOOP_COUNT; k++) {
            c.loop[k].pos = get3(I_LOOP + k * 5);
            c.loop[k].level = get(I_LOOP + k * 5 + 3);
            c.loop[k].param = get(I_LOOP + k * 5 + 4);
        }
        c.flood = get(I_FLOOD); c.power = get(I_POWER);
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
