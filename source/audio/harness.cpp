// Offline renderer for the core. usage: harness <group> <outdir>
#include "engine.h"
#include <cstdio>
#include <ctime>
#include <functional>
#include <memory>
#include <string>
#include <vector>
using namespace abyss;
static const int SR = 48000;
static std::string OUT;
static void wav(const std::string &name, const std::vector<float> &d) {
    FILE *f = fopen((OUT + "/" + name + ".wav").c_str(), "wb");
    uint32_t bytes = d.size() * 2, riff = 36 + bytes, sr = SR, br = SR * 4, sixteen = 16;
    uint16_t fmt = 1, c = 2, ba = 4, bits = 16;
    fwrite("RIFF", 1, 4, f); fwrite(&riff, 4, 1, f); fwrite("WAVEfmt ", 1, 8, f); fwrite(&sixteen, 4, 1, f);
    fwrite(&fmt, 2, 1, f); fwrite(&c, 2, 1, f); fwrite(&sr, 4, 1, f); fwrite(&br, 4, 1, f); fwrite(&ba, 2, 1, f); fwrite(&bits, 2, 1, f);
    fwrite("data", 1, 4, f); fwrite(&bytes, 4, 1, f);
    for (float x : d) { int16_t s = (int16_t)std::lrintf(clampf(x, -1.f, 1.f) * 32767.f); fwrite(&s, 2, 1, f); }
    fclose(f);
}
using Script = std::function<void(float t, float dt, Engine &e, Controls &c)>;
static std::vector<float> render(float secs, const Script &s, uint32_t seed = 77, int chunk = 512) {
    auto e = std::make_unique<Engine>((float)SR, seed);
    std::vector<float> out, buf(chunk * 2);
    Controls c;
    c.cabin.o = {0, 0, 0}; c.head.o = {0, 1.6f, 0};   // sub at the origin, so sub space == world
    int total = (int)(secs * SR);
    out.reserve((total + chunk) * 2);
    for (int pos = 0; pos < total; pos += chunk) {
        s(pos / (float)SR, chunk / (float)SR, *e, c);
        e->ctl = c;
        e->process(buf.data(), chunk);
        out.insert(out.end(), buf.begin(), buf.end());
    }
    out.resize(total * 2);
    return out;
}
static bool at(float t, float dt, float when) { return t <= when && when < t + dt; }
static void ev(Engine &e, int kind, V3 pos = {}, float st = 1.f, float par = 0.f) { e.event({kind, pos, st, par}); }
static V3 ahead(float d, float yaw = 0.f) { return cyl(yaw, d, 1.4f); }

static const char *EN[EVENT_COUNT] = {"PING", "PING_ECHO", "CLAW_GRAB", "CLAW_DROP", "BUMP", "SCRAPE", "HULL_GROAN", "GLASS_TICK",
    "LIGHT_SWITCH", "POWER_DOWN", "POWER_UP", "WHALE", "DOLPHIN_CLICKS", "FISH_BURST", "BUBBLES", "STEEL_GROAN", "MACHINE_CALL",
    "SEEKER_CALL", "CHIME", "RADIO_CLICK", "KNOB", "GRAB", "CLOTH"};
static const char *LN[LOOP_COUNT] = {"THRUSTER", "WATER_RUSH", "CABIN_HUM", "AIR", "SONAR_IDLE", "ARM_SERVO", "RADIO_LINE", "MACHINE", "SEEKER", "KELP"};

static V3 ref_pos(int k) {
    if (cabin_kind(k)) return {};
    switch (k) {
        case EVENT_PING_ECHO: return ahead(25, 30);
        case EVENT_CLAW_GRAB: case EVENT_CLAW_DROP: return {0.3f, 0.3f, -1.75f};
        case EVENT_BUMP: case EVENT_SCRAPE: return {0.9f, 0.8f, -0.7f};
        case EVENT_WHALE: return ahead(40, -50);
        case EVENT_MACHINE_CALL: return ahead(150, 20);
        case EVENT_SEEKER_CALL: return ahead(15, -70);
        case EVENT_STEEL_GROAN: return ahead(20, 40);
        default: return ahead(8, 30);
    }
}
static float loop_param(int k) { return k == LOOP_THRUSTER ? 1.f : k == LOOP_WATER_RUSH ? 3.f : k == LOOP_CABIN_HUM ? 1.f : k == LOOP_ARM_SERVO ? 1.f : 0.5f; }
static V3 loop_pos(int k) { return k == LOOP_MACHINE ? ahead(150, 0) : k == LOOP_SEEKER ? ahead(12, 60) : V3{}; }

// a stand-in for a spoken clip: syllables of a buzzy vowel
static Clip *fake_speech(float secs) {
    const int r = 24000;
    std::vector<int16_t> d((size_t)(secs * r));
    float ph = 0; Svf a, b, c; a.set(650, 6, r); b.set(1300, 8, r); c.set(2600, 9, r);
    Rng g; g.seed(5);
    for (size_t i = 0; i < d.size(); i++) {
        float t = i / (float)r;
        ph += (115.f + 25.f * sinc1(t * 0.7f)) / r; ph -= std::floor(ph);
        float src = 2 * ph - 1 + 0.15f * g.bi();
        float syl = std::max(0.f, sinc1(t * 3.7f) + 0.35f);
        if (std::fmod(t, 3.f) > 2.6f) syl = 0;
        float y = a.bp(src) + 0.7f * b.bp(src) + 0.4f * c.bp(src);
        d[i] = (int16_t)clampf(y * syl * 9000.f, -30000, 30000);
    }
    return Clip::make(d.data(), (int)d.size(), r);
}

static void full_scene(float t, float dt, Engine &e, Controls &c, Clip *speech, uint32_t &seq) {
    c.depth = t < 20 ? 15.f : t < 40 ? 15.f + (t - 20) * 6.f : 260.f;
    c.speed = 2.f + std::sin(t * 0.4f);
    c.loop[LOOP_THRUSTER] = {{}, 1.f, std::sin(t * 0.3f), 0.2f};
    c.loop[LOOP_CABIN_HUM] = {{}, 1.f, 1.f, 0}; c.loop[LOOP_AIR] = {{}, 1.f, 0, 0};
    c.loop[LOOP_SONAR_IDLE] = {{}, 1.f, 0, 0};
    c.music = 1.f; c.mood = clampf(t / 60.f, 0.f, 1.f);
    if (at(t, dt, 2)) ev(e, EVENT_PING);
    if (at(t, dt, 3.4f)) ev(e, EVENT_PING_ECHO, ahead(30, -40), 1, 0.f);
    if (at(t, dt, 5)) ev(e, EVENT_DOLPHIN_CLICKS, ahead(10, 60));
    if (at(t, dt, 7)) ev(e, EVENT_FISH_BURST, ahead(4, -40));
    if (at(t, dt, 9)) { ev(e, EVENT_CLAW_GRAB, {0.6f, 0.4f, -1.9f}); }
    if (at(t, dt, 11)) { ev(e, EVENT_CLAW_DROP, {0, 0.3f, -1.75f}); }
    if (at(t, dt, 11.6f)) ev(e, EVENT_CHIME);
    if (at(t, dt, 13)) ev(e, EVENT_WHALE, ahead(60, -80), 1, 1);
    if (at(t, dt, 18)) ev(e, EVENT_BUMP, {-0.9f, 0.8f, -0.5f}, 1, 0);
    c.loop[LOOP_KELP] = {{}, (t > 16 && t < 19) ? 1.f : 0.f, 0, 0};
    c.loop[LOOP_ARM_SERVO] = {{}, 1.f, (t > 8 && t < 11) ? 0.8f : 0.f, 0};
    if (speech && at(t, dt, 21)) { speech->refs++; e.clip_command({speech, ++seq, ROUTE_RADIO, {}, 1.f, 1.f, 0.f}); }
    if (at(t, dt, 31)) ev(e, EVENT_LIGHT_SWITCH);
    if (at(t, dt, 34)) ev(e, EVENT_STEEL_GROAN, ahead(25, 30));
    if (at(t, dt, 39)) ev(e, EVENT_HULL_GROAN);
    c.loop[LOOP_MACHINE] = {ahead(200, 10), t > 40 ? 1.f : 0.f, t > 48 ? 1.f : 0.2f, 0};
    if (at(t, dt, 49)) ev(e, EVENT_MACHINE_CALL, ahead(180, 10));
    c.loop[LOOP_SEEKER] = {cyl(t * 30, 14, 1), t > 56 ? 1.f : 0.f, 0.7f, 0};
    if (at(t, dt, 58)) ev(e, EVENT_SEEKER_CALL, ahead(14, 90));
}

int main(int argc, char **argv) {
    std::string g = argv[1]; OUT = argv[2];
    auto quiet = [](Engine &e, Controls &c) { e.ambience_gain = 0; c.loop[LOOP_WATER_RUSH].level = 0; };
    if (g == "cal") {
        for (int k = 0; k < EVENT_COUNT; k++) {
            float len = k == EVENT_WHALE ? 20 : (k == EVENT_STEEL_GROAN || k == EVENT_MACHINE_CALL) ? 12 : 6;
            wav(std::string("e_") + EN[k], render(len, [&](float t, float dt, Engine &e, Controls &c) {
                quiet(e, c); if (at(t, dt, 0.3f)) ev(e, k, ref_pos(k), 1.f, k == EVENT_PING_ECHO ? 0.5f : 0.f);
            }));
        }
        for (int k = 0; k < LOOP_COUNT; k++)
            wav(std::string("l_") + LN[k], render(14, [&](float, float, Engine &e, Controls &c) {
                quiet(e, c); c.speed = 0; c.loop[k] = {loop_pos(k), 1.f, loop_param(k), 0};
            }));
        for (int d : {8, 70, 160, 300})
            wav("a_depth" + std::to_string(d), render(60, [&](float, float, Engine &, Controls &c) { c.depth = d; }));
        for (int m : {0, 1})
            wav("m_mood" + std::to_string(m), render(60, [&](float, float, Engine &e, Controls &c) { quiet(e, c); c.music = 1; c.mood = m; }));
    }
    if (g == "spatial") {
        for (int y : {0, 90, 180, 270}) {
            wav("sea_bubbles_" + std::to_string(y), render(3, [&](float t, float dt, Engine &e, Controls &c) { quiet(e, c); if (at(t, dt, .2f)) ev(e, EVENT_BUMP, cyl(y, 8, 1.6f), 1, 2); }, 9));
            wav("sea_seeker_" + std::to_string(y), render(12, [&](float, float, Engine &e, Controls &c) { quiet(e, c); c.loop[LOOP_SEEKER] = {cyl(y, 12, 1.6f), 1, .7f, 0}; }, 9));
            wav("cab_knob_" + std::to_string(y), render(1.5f, [&](float t, float dt, Engine &e, Controls &c) { quiet(e, c); if (at(t, dt, .2f)) ev(e, EVENT_KNOB, cyl(y, .6f, 1.4f)); }, 9));
        }
        for (int d : {6, 20, 60, 200})
            wav("dist_" + std::to_string(d), render(4, [&](float t, float dt, Engine &e, Controls &c) { quiet(e, c); if (at(t, dt, .2f)) ev(e, EVENT_DOLPHIN_CLICKS, ahead(d, 30)); }, 9));
    }
    if (g == "speech") {
        Clip *sp = fake_speech(14.f);
        // the worst case: everything loud at once under the voice
        for (int route = 0; route < 2; route++)
            for (int part = 0; part < 3; part++) {   // 0 both, 1 speech alone, 2 others alone
                uint32_t seq = 0;
                wav("speech_r" + std::to_string(route) + "_p" + std::to_string(part), render(14, [&](float t, float dt, Engine &e, Controls &c) {
                    if (part != 1) {
                        c.depth = 12; c.speed = 4; c.music = 1;
                        c.loop[LOOP_THRUSTER] = {{}, 1, 1, 1}; c.loop[LOOP_CABIN_HUM] = {{}, 1, 1, 0}; c.loop[LOOP_ARM_SERVO] = {{}, 1, 1, 0};
                        c.loop[LOOP_SEEKER] = {ahead(6, 40), 1, 1, 0}; c.loop[LOOP_RADIO_LINE] = {{}, 1, 0.6f, 0};
                        c.loop[LOOP_MACHINE] = {ahead(80), 1, 1, 0};
                        if (at(t, dt, 2)) ev(e, EVENT_MACHINE_CALL, ahead(100));
                        if (at(t, dt, 3)) ev(e, EVENT_PING);
                        if (at(t, dt, 5)) ev(e, EVENT_BUMP, {0.9f, 1, -0.6f}, 1.5f, 1);
                        if (at(t, dt, 7)) ev(e, EVENT_STEEL_GROAN, ahead(10));
                        if (at(t, dt, 9)) ev(e, EVENT_CHIME);
                        if (at(t, dt, 10)) ev(e, EVENT_SEEKER_CALL, ahead(6));
                    } else quiet(e, c);
                    if (at(t, dt, 1.f) && part != 2) { sp->refs++; e.clip_command({sp, ++seq, route, route ? ahead(15, -60) : V3{}, 1.f, 1.f, 0.f}); }
                }, 31));
            }
        delete sp;
    }
    if (g == "clicks") {
        // abrupt jumps of every continuous parameter
        wav("jumps", render(16, [&](float t, float, Engine &e, Controls &c) {
            int s = (int)(t / 0.5f); float a = (s & 1) ? 1.f : 0.f;
            quiet(e, c);
            float yaw = a * PI; c.head.x = {std::cos(yaw), 0, std::sin(yaw)}; c.head.z = {-std::sin(yaw), 0, std::cos(yaw)};
            c.speed = a * 6;
            c.loop[LOOP_THRUSTER] = {{}, 1, a * 2 - 1, (s & 2) ? 1.f : 0.f};
            c.loop[LOOP_CABIN_HUM] = {{}, a, a, 0}; c.loop[LOOP_ARM_SERVO] = {{}, 1, a, 0};
            c.loop[LOOP_MACHINE] = {cyl(a * 120, a ? 40.f : 300.f, -50), 1, a, 0};
            c.loop[LOOP_SEEKER] = {cyl(a * 200, a ? 6.f : 60.f, 1), (s & 4) ? 1.f : .2f, a, 0};
            c.loop[LOOP_WATER_RUSH].level = a; c.loop[LOOP_RADIO_LINE] = {{}, a, a, 0};
        }, 77, 480));
        wav("jumps_amb", render(16, [&](float t, float, Engine &, Controls &c) {
            int s = (int)(t / 2.f); c.depth = (s & 1) ? 600.f : 2.f; c.music = (s & 2) ? 1.f : 0.f; c.mood = s & 1;
            c.cabin.o = {(s & 1) ? 100.f : 0.f, 0, 0}; c.head.o = {c.cabin.o.x, 1.6f, 0};
        }, 77, 480));
        // tone-like sources only, where a click would show
        wav("jumps_tone", render(12, [&](float t, float dt, Engine &e, Controls &c) {
            int s = (int)(t / 0.4f); quiet(e, c);
            float yaw = (s % 4) * 1.57f; c.head.x = {std::cos(yaw), 0, std::sin(yaw)}; c.head.z = {-std::sin(yaw), 0, std::cos(yaw)};
            c.music = 1;
            if (at(t, dt, .3f)) { ev(e, EVENT_PING); ev(e, EVENT_MACHINE_CALL, ahead(60)); }
        }, 77, 480));
    }
    if (g == "stress") {
        Clip *sp = fake_speech(2.f); uint32_t seq = 0;
        wav("stress", render(12, [&](float t, float dt, Engine &e, Controls &c) {
            full_scene(t * 5, dt * 5, e, c, nullptr, seq);
            if (t > 1 && t < 2) { c.head.o = {NAN, INFINITY, 0}; c.head.z = {0, 0, 0}; c.cabin.x = {NAN, NAN, NAN}; c.depth = NAN; c.speed = INFINITY; c.mood = NAN; c.music = INFINITY;
                for (int k = 0; k < LOOP_COUNT; k++) c.loop[k] = {{NAN, 1e30f, -INFINITY}, INFINITY, NAN, NAN}; }
            if (t > 3 && t < 4) for (int i = 0; i < 40; i++) ev(e, (i + (int)(t * 100)) % EVENT_COUNT, cyl(i * 60, 1.3f, 1), 1.5f, i == 0 ? NAN : 3.f);
            if (t > 3 && t < 4) ev(e, -5 + (int)(t * 1000) % 40, {NAN, INFINITY, 0}, NAN, NAN);
            if (t > 5 && t < 6) { sp->refs++; e.clip_command({sp, ++seq, (int)(t * 100) % 4 - 1, {NAN, 0, 0}, NAN, INFINITY, NAN}); }
            if (t > 6 && t < 6.1f) e.clip_command({nullptr, 0, 0, {}, 0, 0, NAN});
        }));
        printf("clip refs after engine gone: %d\n", sp->refs.load());
        delete sp;
    }
    if (g == "demo") {
        Clip *sp = fake_speech(8.f); uint32_t seq = 0;
        wav("demo_dive_70s", render(70, [&](float t, float dt, Engine &e, Controls &c) { full_scene(t, dt, e, c, sp, seq); }));
        wav("demo_depth_sweep", render(60, [&](float t, float, Engine &, Controls &c) { c.depth = t < 5 ? 5 : (t - 5) * 6; c.music = 0.8f; c.mood = t / 60; }));
        wav("demo_calls", render(48, [&](float t, float dt, Engine &e, Controls &c) {
            c.depth = 140;
            for (int i = 0; i < 3; i++) if (at(t, dt, .5f + 13 * i)) ev(e, EVENT_WHALE, ahead(50, -60 + 60 * i), 1, i);
            if (at(t, dt, 34)) ev(e, EVENT_MACHINE_CALL, ahead(180));
            if (at(t, dt, 43)) ev(e, EVENT_SEEKER_CALL, ahead(12, 80));
        }));
        wav("demo_cabin", render(30, [&](float t, float dt, Engine &e, Controls &c) {
            c.loop[LOOP_CABIN_HUM] = {{}, 1, 1, 0}; c.loop[LOOP_AIR] = {{}, 1, 0, 0};
            const int k[] = {EVENT_GRAB, EVENT_CLOTH, EVENT_LIGHT_SWITCH, EVENT_KNOB, EVENT_PING, EVENT_GLASS_TICK, EVENT_RADIO_CLICK, EVENT_CHIME, EVENT_HULL_GROAN, EVENT_POWER_DOWN, EVENT_POWER_UP};
            for (int i = 0; i < 11; i++) if (at(t, dt, 1 + 2.4f * i)) ev(e, k[i]);
        }));
        delete sp;
    }
    if (g == "bench") {
        auto now = [] { timespec ts; clock_gettime(CLOCK_THREAD_CPUTIME_ID, &ts); return ts.tv_sec + ts.tv_nsec * 1e-9; };
        auto run = [&](const char *nm, Script s) { double t0 = now(); render(20, s); printf("%-12s %.2f %%\n", nm, (now() - t0) / 20 * 100); };
        run("empty", [&](float, float, Engine &e, Controls &c) { quiet(e, c); });
        run("ambience", [&](float, float, Engine &e, Controls &c) { c.depth = 10; });
        for (int k = 0; k < LOOP_COUNT; k++) run(LN[k], [&](float, float, Engine &e, Controls &c) { quiet(e, c); c.loop[k] = {loop_pos(k), 1, loop_param(k), 0}; });
        run("music", [&](float, float, Engine &e, Controls &c) { quiet(e, c); c.music = 1; });
        run("events8", [&](float t, float dt, Engine &e, Controls &c) { quiet(e, c); if (std::fmod(t, 0.25f) < dt) ev(e, EVENT_BUMP, ahead(8), 1, 1); });
        run("whale", [&](float t, float dt, Engine &e, Controls &c) { quiet(e, c); if (at(t, dt, .1f)) ev(e, EVENT_WHALE, ahead(20)); });
    }
    if (g == "cpu") {
        for (int heavy = 0; heavy < 2; heavy++) {
            auto now = [] { timespec ts; clock_gettime(CLOCK_THREAD_CPUTIME_ID, &ts); return ts.tv_sec + ts.tv_nsec * 1e-9; };
            double best = 1e9;
            for (int rep = 0; rep < 3; rep++) {
                Clip *sp = fake_speech(8.f); uint32_t seq = 0;
                double t0 = now();
                auto r = render(70, [&](float t, float dt, Engine &e, Controls &c) {
                    full_scene(t, dt, e, c, sp, seq);
                    if (heavy) {
                        for (int k = 0; k < LOOP_COUNT; k++) c.loop[k].level = 1;
                        c.loop[LOOP_SEEKER].pos = ahead(10); c.loop[LOOP_MACHINE].pos = ahead(100);
                        c.loop[LOOP_THRUSTER].param = 1; c.loop[LOOP_ARM_SERVO].param = 1; c.music = 1.5f; c.speed = 4; c.depth = 20;
                        if (std::fmod(t, 0.25f) < dt) ev(e, (int)(t * 4) % EVENT_COUNT, ahead(8, t * 37), 1, 0.5f);
                    }
                });
                best = std::min(best, now() - t0);
                delete sp;
            }
            printf("CPU %s: %.2f %% of one core\n", heavy ? "worst case (everything at once)" : "full scene", best / 70.0 * 100.0);
        }
    }
    return 0;
}
