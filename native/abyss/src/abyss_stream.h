// Thin Godot binding over core/engine.h.
#pragma once
#include <atomic>
#include <map>
#include <memory>
#include <vector>

#include <godot_cpp/classes/audio_frame.hpp>
#include <godot_cpp/classes/audio_stream.hpp>
#include <godot_cpp/classes/audio_stream_playback.hpp>
#include <godot_cpp/variant/dictionary.hpp>
#include <godot_cpp/variant/packed_byte_array.hpp>
#include <godot_cpp/variant/packed_vector2_array.hpp>
#include <godot_cpp/variant/string.hpp>
#include <godot_cpp/variant/transform3d.hpp>
#include <godot_cpp/variant/vector3.hpp>

#include "engine.h"

namespace godot {

class AbyssStream : public AudioStream {
    GDCLASS(AbyssStream, AudioStream)

public:
    enum Loop {
        LOOP_THRUSTER, LOOP_WATER_RUSH, LOOP_CABIN_HUM, LOOP_AIR, LOOP_SONAR_IDLE,
        LOOP_ARM_SERVO, LOOP_RADIO_LINE, LOOP_MACHINE, LOOP_SEEKER, LOOP_KELP
    };
    enum Sound {
        EVENT_PING, EVENT_PING_ECHO, EVENT_CLAW_GRAB, EVENT_CLAW_DROP, EVENT_BUMP, EVENT_SCRAPE,
        EVENT_HULL_GROAN, EVENT_GLASS_TICK, EVENT_LIGHT_SWITCH, EVENT_POWER_DOWN, EVENT_POWER_UP,
        EVENT_WHALE, EVENT_DOLPHIN_CLICKS, EVENT_FISH_BURST, EVENT_BUBBLES, EVENT_STEEL_GROAN,
        EVENT_MACHINE_CALL, EVENT_SEEKER_CALL, EVENT_CHIME, EVENT_RADIO_CLICK, EVENT_KNOB,
        EVENT_GRAB, EVENT_CLOTH
    };
    enum ClipRoute { ROUTE_RADIO, ROUTE_SEA };

    // main-thread -> audio-thread hand-off and meters
    abyss::SharedControls shared;
    abyss::ClipStatus clip_status;
    std::atomic<float> meter_rms{0.f}, meter_peak{0.f};

    AbyssStream();
    ~AbyssStream();

    void set_listener(const Transform3D &xform);
    void set_cabin(const Transform3D &xform);
    void set_depth(float metres);
    void set_speed(float metres_per_second);
    void set_loop(int kind, float level, float param, float param2, const Vector3 &pos);
    void event(int kind, const Vector3 &pos, float strength, float param);
    void set_music(float mood, float level);

    bool load_clip(const String &id, const PackedByteArray &pcm16, int rate);
    bool play_clip(const String &id, int route, const Vector3 &pos, float gain, float speed);
    void stop_clip(float fade);
    bool clip_playing() const;
    float clip_time() const;

    PackedVector2Array render_offline(float seconds);
    Dictionary get_levels() const;
    bool is_ready() const;

    Ref<AudioStreamPlayback> _instantiate_playback() const override;
    String _get_stream_name() const override;
    double _get_length() const override;

protected:
    static void _bind_methods();

private:
    void collect_clips();
    std::map<String, abyss::Clip *> clips;   // main thread only
    std::vector<abyss::Clip *> retired;      // replaced, may still be sounding
    uint32_t clip_seq = 0;
    // declared last: released before anything it points into
    std::unique_ptr<abyss::Engine> offline;
};

class AbyssStreamPlayback : public AudioStreamPlayback {
    GDCLASS(AbyssStreamPlayback, AudioStreamPlayback)

public:
    void setup(const Ref<AbyssStream> &s, float mix_rate);

    void _start(double from_pos) override;
    void _stop() override;
    bool _is_playing() const override;
    int32_t _get_loop_count() const override;
    double _get_playback_position() const override;
    void _seek(double position) override;
    int32_t _mix(AudioFrame *buffer, float rate_scale, int32_t frames) override;

protected:
    static void _bind_methods() {}

private:
    Ref<AbyssStream> stream;   // declared first: outlives the engine
    std::unique_ptr<abyss::Engine> engine;
    std::atomic<bool> active{false};
    uint64_t mixed = 0;
};

} // namespace godot

VARIANT_ENUM_CAST(AbyssStream::Loop);
VARIANT_ENUM_CAST(AbyssStream::Sound);
VARIANT_ENUM_CAST(AbyssStream::ClipRoute);
