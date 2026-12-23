// Thin Godot binding over core/engine.h.
#pragma once
#include <atomic>
#include <memory>

#include <godot_cpp/classes/audio_frame.hpp>
#include <godot_cpp/classes/audio_stream.hpp>
#include <godot_cpp/classes/audio_stream_playback.hpp>
#include <godot_cpp/variant/dictionary.hpp>
#include <godot_cpp/variant/packed_vector2_array.hpp>
#include <godot_cpp/variant/transform3d.hpp>
#include <godot_cpp/variant/vector3.hpp>

#include "engine.h"

namespace godot {

class AbyssStream : public AudioStream {
    GDCLASS(AbyssStream, AudioStream)

public:
    enum Loop {
        LOOP_ROOM_TONE, LOOP_LAMP_BUZZ, LOOP_RECORDER, LOOP_DYNAMO, LOOP_LEAK_A,
        LOOP_LEAK_B, LOOP_WATER, LOOP_PUMP_SUCK, LOOP_DISH_MOTOR, LOOP_SCRAPE
    };
    enum Sound {
        EVENT_KNOCK, EVENT_GROAN, EVENT_CREAK, EVENT_BURST, EVENT_DRIP, EVENT_RATCHET,
        EVENT_CLUNK, EVENT_RELAY, EVENT_CLOTH, EVENT_BELL, EVENT_GRAB, EVENT_TICK
    };

    // main-thread -> audio-thread hand-off and meters
    abyss::SharedControls shared;
    std::atomic<float> meter_rms{0.f}, meter_peak{0.f};

    AbyssStream();

    void set_listener(const Transform3D &xform);
    void set_headphones(float a);
    void set_hydrophone(float gain, float noise);
    void set_player_voice(bool on, float p, float tone, float power);
    void set_creature(const Vector3 &pos, bool voice_on, float p, float loud, float growl, float breath, float tone, float borrow);
    void set_loop(int kind, const Vector3 &pos, float level, float param);
    void event(int kind, const Vector3 &pos, float strength, float param);
    void set_flood(float depth);
    void set_power(float v);
    PackedVector2Array render_offline(float seconds);
    Dictionary get_levels() const;
    bool is_ready() const;

    Ref<AudioStreamPlayback> _instantiate_playback() const override;
    String _get_stream_name() const override;
    double _get_length() const override;

protected:
    static void _bind_methods();

private:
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
    Ref<AbyssStream> stream;
    std::unique_ptr<abyss::Engine> engine;
    std::atomic<bool> active{false};
    uint64_t mixed = 0;
};

} // namespace godot

VARIANT_ENUM_CAST(AbyssStream::Loop);
VARIANT_ENUM_CAST(AbyssStream::Sound);
