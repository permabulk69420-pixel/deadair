#include "abyss_stream.h"

#include <godot_cpp/classes/audio_server.hpp>
#include <godot_cpp/core/class_db.hpp>

#include <type_traits>

namespace godot {

static_assert((int)AbyssStream::LOOP_SCRAPE == (int)abyss::LOOP_SCRAPE, "loop ids");
static_assert((int)AbyssStream::EVENT_TICK == (int)abyss::EVENT_TICK, "event ids");
static_assert(sizeof(AudioFrame) == 2 * sizeof(float), "AudioFrame layout");

static abyss::V3 v3(const Vector3 &v) { return {(float)v.x, (float)v.y, (float)v.z}; }

static float server_rate() {
    AudioServer *as = AudioServer::get_singleton();
    float r = as ? (float)as->get_mix_rate() : 48000.f;
    return r > 1000.f ? r : 48000.f;
}

AbyssStream::AbyssStream() {
    // build the shared tables here so the audio thread never has to
    abyss::SineTable::get();
    abyss::GlottalTables::get();
}

void AbyssStream::set_listener(const Transform3D &x) {
    using S = abyss::SharedControls;
    shared.put3(S::I_LISTEN, v3(x.origin));
    shared.put3(S::I_LISTEN + 3, v3(x.basis.get_column(0)));
    shared.put3(S::I_LISTEN + 6, v3(x.basis.get_column(1)));
    shared.put3(S::I_LISTEN + 9, v3(-x.basis.get_column(2)));
}

void AbyssStream::set_headphones(float a) { shared.put(abyss::SharedControls::I_PHONES, a); }

void AbyssStream::set_hydrophone(float gain, float noise) {
    shared.put(abyss::SharedControls::I_HYDRO, gain);
    shared.put(abyss::SharedControls::I_HYDRO + 1, noise);
}

void AbyssStream::set_player_voice(bool on, float p, float tone, float power) {
    using S = abyss::SharedControls;
    shared.put(S::I_PLAYER + 1, p);
    shared.put(S::I_PLAYER + 2, tone);
    shared.put(S::I_PLAYER + 3, power);
    shared.put(S::I_PLAYER, on ? 1.f : 0.f);
}

void AbyssStream::set_creature(const Vector3 &pos, bool voice_on, float p, float loud, float growl, float breath, float tone, float borrow) {
    using S = abyss::SharedControls;
    shared.put3(S::I_CREATURE, v3(pos));
    shared.put(S::I_CREATURE + 4, p);
    shared.put(S::I_CREATURE + 5, loud);
    shared.put(S::I_CREATURE + 6, growl);
    shared.put(S::I_CREATURE + 7, breath);
    shared.put(S::I_CREATURE + 8, tone);
    shared.put(S::I_CREATURE + 9, borrow);
    shared.put(S::I_CREATURE + 3, voice_on ? 1.f : 0.f);
}

void AbyssStream::set_loop(int kind, const Vector3 &pos, float level, float param) {
    ERR_FAIL_INDEX(kind, (int)abyss::LOOP_COUNT);
    int i = abyss::SharedControls::I_LOOP + kind * 5;
    shared.put3(i, v3(pos));
    shared.put(i + 3, level);
    shared.put(i + 4, param);
}

void AbyssStream::event(int kind, const Vector3 &pos, float strength, float param) {
    ERR_FAIL_INDEX(kind, (int)abyss::EVENT_COUNT);
    shared.push({kind, v3(pos), strength, param});   // dropped if 512 are already waiting
}

void AbyssStream::set_flood(float depth) { shared.put(abyss::SharedControls::I_FLOOD, depth); }
void AbyssStream::set_power(float v) { shared.put(abyss::SharedControls::I_POWER, v); }

PackedVector2Array AbyssStream::render_offline(float seconds) {
    PackedVector2Array out;
    if (!(seconds > 0.f)) return out;
    seconds = MIN(seconds, 600.f);
    float rate = server_rate();
    if (!offline || offline->fs != rate) offline = std::make_unique<abyss::Engine>(rate);
    int total = (int)(seconds * rate + 0.5f);
    out.resize(total);
    Vector2 *w = out.ptrw();
    float buf[512 * 2];
    for (int done = 0; done < total;) {
        int n = MIN(512, total - done);
        bool expected = false;
        if (shared.consuming.compare_exchange_strong(expected, true)) {
            offline->pull(shared);
            shared.consuming.store(false);
        }
        offline->process(buf, n);
        for (int i = 0; i < n; i++) w[done + i] = Vector2(buf[2 * i], buf[2 * i + 1]);
        done += n;
    }
    meter_rms.store(offline->out_rms.load());
    meter_peak.store(offline->out_peak.load());
    return out;
}

Dictionary AbyssStream::get_levels() const {
    float r = meter_rms.load(), p = meter_peak.load();
    Dictionary d;
    d["rms"] = r;
    d["peak"] = p;
    d["rms_db"] = 20.0 * std::log10(MAX(r, 1e-6f));
    d["peak_db"] = 20.0 * std::log10(MAX(p, 1e-6f));
    return d;
}

bool AbyssStream::is_ready() const { return true; }

Ref<AudioStreamPlayback> AbyssStream::_instantiate_playback() const {
    Ref<AbyssStreamPlayback> pb;
    pb.instantiate();
    pb->setup(Ref<AbyssStream>(const_cast<AbyssStream *>(this)), server_rate());
    return pb;
}

String AbyssStream::_get_stream_name() const { return "Abyss"; }
double AbyssStream::_get_length() const { return 0.0; }

void AbyssStream::_bind_methods() {
    ClassDB::bind_method(D_METHOD("set_listener", "xform"), &AbyssStream::set_listener);
    ClassDB::bind_method(D_METHOD("set_headphones", "amount"), &AbyssStream::set_headphones);
    ClassDB::bind_method(D_METHOD("set_hydrophone", "gain", "noise"), &AbyssStream::set_hydrophone);
    ClassDB::bind_method(D_METHOD("set_player_voice", "on", "p", "tone", "power"), &AbyssStream::set_player_voice);
    ClassDB::bind_method(D_METHOD("set_creature", "pos", "voice_on", "p", "loud", "growl", "breath", "tone", "borrow"), &AbyssStream::set_creature);
    ClassDB::bind_method(D_METHOD("set_loop", "kind", "pos", "level", "param"), &AbyssStream::set_loop);
    ClassDB::bind_method(D_METHOD("event", "kind", "pos", "strength", "param"), &AbyssStream::event);
    ClassDB::bind_method(D_METHOD("set_flood", "depth"), &AbyssStream::set_flood);
    ClassDB::bind_method(D_METHOD("set_power", "v"), &AbyssStream::set_power);
    ClassDB::bind_method(D_METHOD("render_offline", "seconds"), &AbyssStream::render_offline);
    ClassDB::bind_method(D_METHOD("get_levels"), &AbyssStream::get_levels);
    ClassDB::bind_method(D_METHOD("is_ready"), &AbyssStream::is_ready);

    BIND_ENUM_CONSTANT(LOOP_ROOM_TONE);
    BIND_ENUM_CONSTANT(LOOP_LAMP_BUZZ);
    BIND_ENUM_CONSTANT(LOOP_RECORDER);
    BIND_ENUM_CONSTANT(LOOP_DYNAMO);
    BIND_ENUM_CONSTANT(LOOP_LEAK_A);
    BIND_ENUM_CONSTANT(LOOP_LEAK_B);
    BIND_ENUM_CONSTANT(LOOP_WATER);
    BIND_ENUM_CONSTANT(LOOP_PUMP_SUCK);
    BIND_ENUM_CONSTANT(LOOP_DISH_MOTOR);
    BIND_ENUM_CONSTANT(LOOP_SCRAPE);
    BIND_ENUM_CONSTANT(EVENT_KNOCK);
    BIND_ENUM_CONSTANT(EVENT_GROAN);
    BIND_ENUM_CONSTANT(EVENT_CREAK);
    BIND_ENUM_CONSTANT(EVENT_BURST);
    BIND_ENUM_CONSTANT(EVENT_DRIP);
    BIND_ENUM_CONSTANT(EVENT_RATCHET);
    BIND_ENUM_CONSTANT(EVENT_CLUNK);
    BIND_ENUM_CONSTANT(EVENT_RELAY);
    BIND_ENUM_CONSTANT(EVENT_CLOTH);
    BIND_ENUM_CONSTANT(EVENT_BELL);
    BIND_ENUM_CONSTANT(EVENT_GRAB);
    BIND_ENUM_CONSTANT(EVENT_TICK);
}

// ---------------------------------------------------------------------------

void AbyssStreamPlayback::setup(const Ref<AbyssStream> &s, float mix_rate) {
    stream = s;
    engine = std::make_unique<abyss::Engine>(mix_rate);
}

void AbyssStreamPlayback::_start(double) { mixed = 0; active.store(true); }
void AbyssStreamPlayback::_stop() { active.store(false); }
bool AbyssStreamPlayback::_is_playing() const { return active.load(); }
int32_t AbyssStreamPlayback::_get_loop_count() const { return 0; }
double AbyssStreamPlayback::_get_playback_position() const { return engine ? (double)mixed / engine->fs : 0.0; }
void AbyssStreamPlayback::_seek(double) {}

int32_t AbyssStreamPlayback::_mix(AudioFrame *buffer, float, int32_t frames) {
    float *out = reinterpret_cast<float *>(buffer);
    if (!active.load() || !engine || stream.is_null()) {
        for (int i = 0; i < frames * 2; i++) out[i] = 0.f;
        return frames;
    }
    abyss::SharedControls &sh = stream->shared;
    bool expected = false;
    if (sh.consuming.compare_exchange_strong(expected, true)) {
        engine->pull(sh);
        sh.consuming.store(false);
    }
    engine->process(out, frames);
    mixed += frames;
    stream->meter_rms.store(engine->out_rms.load(std::memory_order_relaxed), std::memory_order_relaxed);
    stream->meter_peak.store(engine->out_peak.load(std::memory_order_relaxed), std::memory_order_relaxed);
    return frames;
}

} // namespace godot
