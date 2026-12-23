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
    -2.0f,  // THRUSTER
    -1.6f,  // WATER_RUSH
    5.2f,  // CABIN_HUM
    -0.3f,  // AIR
    0.7f,  // SONAR_IDLE
    4.2f,  // ARM_SERVO
    -5.0f,  // RADIO_LINE
    14.7f,  // MACHINE
    4.0f,  // SEEKER
    6.5f,  // KELP
};

// one-shots, in EventKind order
constexpr float EVENT_DB[23] = {
    -4.0f,  // PING
    0.3f,  // PING_ECHO
    13.5f,  // CLAW_GRAB
    12.3f,  // CLAW_DROP
    17.2f,  // BUMP
    0.3f,  // SCRAPE
    3.6f,  // HULL_GROAN
    -8.7f,  // GLASS_TICK
    -0.7f,  // LIGHT_SWITCH
    -8.0f,  // POWER_DOWN
    1.9f,  // POWER_UP
    -1.5f,  // WHALE
    3.3f,  // DOLPHIN_CLICKS
    -2.1f,  // FISH_BURST
    -4.5f,  // BUBBLES
    9.4f,  // STEEL_GROAN
    5.1f,  // MACHINE_CALL
    2.9f,  // SEEKER_CALL
    -8.5f,  // CHIME
    -6.0f,  // RADIO_CLICK
    0.8f,  // KNOB
    -1.9f,  // GRAB
    -18.1f,  // CLOTH
};

constexpr float AMBIENCE_DB  = 0.0f;   // the sea bed of sound around the sub
constexpr float MUSIC_DB     = 5.0f;

// recorded speech (clips arrive levelled to -20 dBFS RMS)
constexpr float SPEECH_RADIO_DB = 2.0f;
constexpr float SPEECH_SEA_DB   = 3.0f;
constexpr float SPEECH_DUCK_DB  = -8.0f;    // everything else, while a clip talks
constexpr float SPEECH_CEIL_DB  = -33.0f;   // ...and its 500-4000 Hz never above this RMS (at gain 1)

} // namespace mix
} // namespace abyss
