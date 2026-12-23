// THE MIX TABLE. Every relative level in the soundscape is trimmed here, in dB.
// Values were calibrated in an offline harness for small open speakers
// (250 Hz high-pass, A-weighted).
#pragma once

namespace abyss {
namespace mix {

constexpr float ROOM_REFLECT_DB = -9.0f;
constexpr float ROOM_REVERB_DB  = -17.0f;

// loops, in LoopKind order
constexpr float LOOP_DB[10] = {
    0.0f,  // THRUSTER
    0.0f,  // WATER_RUSH
    0.0f,  // CABIN_HUM
    0.0f,  // AIR
    0.0f,  // SONAR_IDLE
    0.0f,  // ARM_SERVO
    0.0f,  // RADIO_LINE
    0.0f,  // MACHINE
    0.0f,  // SEEKER
    0.0f,  // KELP
};

// one-shots, in EventKind order
constexpr float EVENT_DB[23] = {
    0.0f,  // PING
    0.0f,  // PING_ECHO
    0.0f,  // CLAW_GRAB
    0.0f,  // CLAW_DROP
    0.0f,  // BUMP
    0.0f,  // SCRAPE
    0.0f,  // HULL_GROAN
    0.0f,  // GLASS_TICK
    0.0f,  // LIGHT_SWITCH
    0.0f,  // POWER_DOWN
    0.0f,  // POWER_UP
    0.0f,  // WHALE
    0.0f,  // DOLPHIN_CLICKS
    0.0f,  // FISH_BURST
    0.0f,  // BUBBLES
    0.0f,  // STEEL_GROAN
    0.0f,  // MACHINE_CALL
    0.0f,  // SEEKER_CALL
    0.0f,  // CHIME
    0.0f,  // RADIO_CLICK
    0.0f,  // KNOB
    0.0f,  // GRAB
    0.0f,  // CLOTH
};

constexpr float AMBIENCE_DB  = 0.0f;   // the sea bed of sound around the sub
constexpr float MUSIC_DB     = 0.0f;

// recorded speech (clips arrive levelled to -20 dBFS RMS)
constexpr float SPEECH_RADIO_DB = 2.0f;
constexpr float SPEECH_SEA_DB   = 3.0f;
constexpr float SPEECH_DUCK_DB  = -8.0f;    // everything else, while a clip talks
constexpr float SPEECH_CEIL_DB  = -33.0f;   // ...and its 500-4000 Hz never above this RMS (at gain 1)

} // namespace mix
} // namespace abyss
