#include "abyss_stream.h"

#include <godot_cpp/classes/audio_server.hpp>
#include <godot_cpp/core/class_db.hpp>

#include <cstring>
#include <type_traits>

namespace godot {

static_assert((int)AbyssStream::LOOP_KELP == (int)abyss::LOOP_KELP, "loop ids");
static_assert((int)AbyssStream::EVENT_CLOTH == (int)abyss::EVENT_CLOTH, "event ids");
static_assert((int)AbyssStream::ROUTE_SEA == (int)abyss::ROUTE_SEA, "route ids");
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

AbyssStream::~AbyssStream() {
    // no playback can be alive here: each holds a reference to this stream
    offline.reset();
    abyss::ClipCmd c;
    while (shared.pop_clip(c)) {}
    for (auto &kv : clips) delete kv.second;
    for (auto *k : retired) delete k;
}

static abyss::Frame frame(const Transform3D &x) {
    return {v3(x.origin), v3(x.basis.get_column(0)), v3(x.basis.get_column(1)), v3(x.basis.get_column(2))};
}

void AbyssStream::set_listener(const Transform3D &x) { shared.put_frame(abyss::SharedControls::I_HEAD, frame(x)); }
void AbyssStream::set_cabin(const Transform3D &x) { shared.put_frame(abyss::SharedControls::I_CABIN, frame(x)); }
void AbyssStream::set_depth(float m) { shared.put(abyss::SharedControls::I_DEPTH, m); }
void AbyssStream::set_speed(float v) { shared.put(abyss::SharedControls::I_SPEED, v); }

void AbyssStream::set_music(float mood, float level) {
    shared.put(abyss::SharedControls::I_MOOD, mood);
    shared.put(abyss::SharedControls::I_MUSIC, level);
}

void AbyssStream::set_loop(int kind, float level, float param, float param2, const Vector3 &pos) {
    ERR_FAIL_INDEX(kind, (int)abyss::LOOP_COUNT);
    abyss::LoopCtl c;
    c.pos = v3(pos); c.level = level; c.param = param; c.param2 = param2;
    shared.put_loop(kind, c);
}

void AbyssStream::event(int kind, const Vector3 &pos, float strength, float param) {
    ERR_FAIL_INDEX(kind, (int)abyss::EVENT_COUNT);
    shared.push({kind, v3(pos), strength, param});   // dropped if 512 are already waiting
}

void AbyssStream::collect_clips() {
    for (size_t i = 0; i < retired.size();) {
        if (retired[i]->refs.load(std::memory_order_acquire) == 0) {
            delete retired[i];
            retired[i] = retired.back();
            retired.pop_back();
        } else {
            i++;
        }
    }
}

bool AbyssStream::load_clip(const String &id, const PackedByteArray &pcm16, int rate) {
    collect_clips();
    abyss::Clip *c = abyss::Clip::make(reinterpret_cast<const int16_t *>(pcm16.ptr()), (int)(pcm16.size() / 2), rate);
    ERR_FAIL_NULL_V_MSG(c, false, "load_clip: need 16-bit mono PCM and a rate of 4000..192000");
    auto it = clips.find(id);
    if (it != clips.end()) retired.push_back(it->second);
    clips[id] = c;
    return true;
}

bool AbyssStream::play_clip(const String &id, int route, const Vector3 &pos, float gain, float speed) {
    collect_clips();
    auto it = clips.find(id);
    if (it == clips.end()) return false;
    abyss::ClipCmd c;
    c.clip = it->second; c.seq = clip_seq + 1; c.route = route; c.pos = v3(pos); c.gain = gain; c.speed = speed;
    c.clip->refs.fetch_add(1, std::memory_order_relaxed);
    if (!shared.push_clip(c)) {
        c.clip->refs.fetch_sub(1, std::memory_order_relaxed);
        return false;
    }
    clip_seq = c.seq;
    return true;
}

void AbyssStream::stop_clip(float fade) {
    abyss::ClipCmd c;
    c.fade = fade;
    if (shared.push_clip(c) && clip_seq) clip_status.finish(clip_seq);
}

bool AbyssStream::clip_playing() const { return clip_seq > clip_status.done.load(std::memory_order_acquire); }

float AbyssStream::clip_time() const {
    uint64_t t = clip_status.time.load(std::memory_order_relaxed);
    if (!clip_playing() || (uint32_t)(t >> 32) != clip_seq) return 0.f;
    uint32_t b = (uint32_t)t;
    float secs;
    memcpy(&secs, &b, 4);
    return secs;
}

PackedVector2Array AbyssStream::render_offline(float seconds) {
    PackedVector2Array out;
    if (!(seconds > 0.f)) return out;
    seconds = MIN(seconds, 600.f);
    float rate = server_rate();
    if (!offline || offline->fs != rate) {
        offline = std::make_unique<abyss::Engine>(rate);
        offline->status = &clip_status;
    }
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
    ClassDB::bind_method(D_METHOD("set_cabin", "xform"), &AbyssStream::set_cabin);
    ClassDB::bind_method(D_METHOD("set_depth", "metres"), &AbyssStream::set_depth);
    ClassDB::bind_method(D_METHOD("set_speed", "speed"), &AbyssStream::set_speed);
    ClassDB::bind_method(D_METHOD("set_loop", "kind", "level", "param", "param2", "pos"), &AbyssStream::set_loop, DEFVAL(0.0), DEFVAL(0.0), DEFVAL(Vector3()));
    ClassDB::bind_method(D_METHOD("event", "kind", "pos", "strength", "param"), &AbyssStream::event, DEFVAL(Vector3()), DEFVAL(1.0), DEFVAL(0.0));
    ClassDB::bind_method(D_METHOD("set_music", "mood", "level"), &AbyssStream::set_music);
    ClassDB::bind_method(D_METHOD("load_clip", "id", "pcm16", "rate"), &AbyssStream::load_clip);
    ClassDB::bind_method(D_METHOD("play_clip", "id", "route", "pos", "gain", "speed"), &AbyssStream::play_clip, DEFVAL(Vector3()), DEFVAL(1.0), DEFVAL(1.0));
    ClassDB::bind_method(D_METHOD("stop_clip", "fade"), &AbyssStream::stop_clip, DEFVAL(0.1));
    ClassDB::bind_method(D_METHOD("clip_playing"), &AbyssStream::clip_playing);
    ClassDB::bind_method(D_METHOD("clip_time"), &AbyssStream::clip_time);
    ClassDB::bind_method(D_METHOD("render_offline", "seconds"), &AbyssStream::render_offline);
    ClassDB::bind_method(D_METHOD("get_levels"), &AbyssStream::get_levels);
    ClassDB::bind_method(D_METHOD("is_ready"), &AbyssStream::is_ready);

    BIND_ENUM_CONSTANT(LOOP_THRUSTER);
    BIND_ENUM_CONSTANT(LOOP_WATER_RUSH);
    BIND_ENUM_CONSTANT(LOOP_CABIN_HUM);
    BIND_ENUM_CONSTANT(LOOP_AIR);
    BIND_ENUM_CONSTANT(LOOP_SONAR_IDLE);
    BIND_ENUM_CONSTANT(LOOP_ARM_SERVO);
    BIND_ENUM_CONSTANT(LOOP_RADIO_LINE);
    BIND_ENUM_CONSTANT(LOOP_MACHINE);
    BIND_ENUM_CONSTANT(LOOP_SEEKER);
    BIND_ENUM_CONSTANT(LOOP_KELP);
    BIND_ENUM_CONSTANT(EVENT_PING);
    BIND_ENUM_CONSTANT(EVENT_PING_ECHO);
    BIND_ENUM_CONSTANT(EVENT_CLAW_GRAB);
    BIND_ENUM_CONSTANT(EVENT_CLAW_DROP);
    BIND_ENUM_CONSTANT(EVENT_BUMP);
    BIND_ENUM_CONSTANT(EVENT_SCRAPE);
    BIND_ENUM_CONSTANT(EVENT_HULL_GROAN);
    BIND_ENUM_CONSTANT(EVENT_GLASS_TICK);
    BIND_ENUM_CONSTANT(EVENT_LIGHT_SWITCH);
    BIND_ENUM_CONSTANT(EVENT_POWER_DOWN);
    BIND_ENUM_CONSTANT(EVENT_POWER_UP);
    BIND_ENUM_CONSTANT(EVENT_WHALE);
    BIND_ENUM_CONSTANT(EVENT_DOLPHIN_CLICKS);
    BIND_ENUM_CONSTANT(EVENT_FISH_BURST);
    BIND_ENUM_CONSTANT(EVENT_BUBBLES);
    BIND_ENUM_CONSTANT(EVENT_STEEL_GROAN);
    BIND_ENUM_CONSTANT(EVENT_MACHINE_CALL);
    BIND_ENUM_CONSTANT(EVENT_SEEKER_CALL);
    BIND_ENUM_CONSTANT(EVENT_CHIME);
    BIND_ENUM_CONSTANT(EVENT_RADIO_CLICK);
    BIND_ENUM_CONSTANT(EVENT_KNOB);
    BIND_ENUM_CONSTANT(EVENT_GRAB);
    BIND_ENUM_CONSTANT(EVENT_CLOTH);
    BIND_ENUM_CONSTANT(ROUTE_RADIO);
    BIND_ENUM_CONSTANT(ROUTE_SEA);
}

// ---------------------------------------------------------------------------

void AbyssStreamPlayback::setup(const Ref<AbyssStream> &s, float mix_rate) {
    stream = s;
    engine = std::make_unique<abyss::Engine>(mix_rate);
    engine->status = &stream->clip_status;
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
