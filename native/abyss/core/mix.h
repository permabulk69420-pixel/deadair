// THE MIX TABLE. Every relative level in the soundscape is trimmed here, in dB.
// Each value multiplies a generator that was measured in the offline harness, so
// "+3" means exactly 3 dB louder than now. Reference targets (dBFS at the master):
//   room tone ........................ -48 RMS
//   creature, hull path, 10 m, loud .7 -24 RMS
//   console voice, facing speaker ..... -22 RMS
//   KNOCK strength 1 ................... -4 peak
#pragma once

namespace abyss {
namespace mix {

// --- voices ---
constexpr float CREATURE_HULL_DB    = -6.0f;  // structure-borne voice through the wall
constexpr float CREATURE_HYDRO_DB   = 0.5f;   // hydrophone feed (before beam gain)
constexpr float SIDETONE_DB         = -13.5f; // your own voice inside the cans
constexpr float CONSOLE_DB          = -8.0f;  // desk oscillator
constexpr float CONSOLE_ECHO_DB     = -24.0f; // your own voice coming back off the sea

// --- hydrophone / sea ---
constexpr float SEA_NOISE_DB        = -31.5f; // noise bed at noise=1
constexpr float SEA_EVENTS_DB       = -21.0f; // distant unidentifiable things
constexpr float SEA_REVERB_DB       = -6.0f;
constexpr float SPEAKER_HYDRO_DB    = -6.0f;  // hydrophone feed out of the grille (headphones off)
constexpr float PHONES_DB           = 0.0f;   // hydrophone feed in the cans

// --- headphones ducking of the room ---
constexpr float DUCK_AIR_DB         = -14.0f; // airborne room sounds
constexpr float DUCK_STRUCT_DB      = -3.0f;  // hull-borne sounds: you feel these regardless

// --- room acoustics ---
constexpr float ROOM_REFLECT_DB     = -7.0f;
constexpr float ROOM_REVERB_DB      = -15.0f;

// --- loops (at level = 1, listener at centre) ---
constexpr float LOOP_DB[10] = {
    4.0f,   // ROOM_TONE     -48 RMS
    1.5f,   // LAMP_BUZZ     -46 RMS
    0.5f,   // RECORDER      -46 RMS
    6.0f,   // DYNAMO        -28 RMS cranking
    2.0f,   // LEAK_A        -31 RMS
    2.0f,   // LEAK_B
    7.0f,   // WATER         -38 RMS
    0.0f,   // PUMP_SUCK     -30 RMS
    5.0f,   // DISH_MOTOR    -36 RMS
    3.0f,   // SCRAPE        -24 RMS
};

// --- one-shots (at strength = 1); peaks quoted at about 1 m ---
constexpr float EVENT_DB[12] = {
    -2.0f,  // KNOCK     -4 peak
    2.5f,   // GROAN     -12
    2.0f,   // CREAK     -20
    -10.0f, // BURST     -8
    -9.0f,  // DRIP      -20
    -9.0f,  // RATCHET   -19
    -6.0f,  // CLUNK     -15
    -9.0f,  // RELAY     -21
    -8.0f,  // CLOTH     -23
    11.0f,  // BELL      -12
    -3.0f,  // GRAB      -19
    -17.0f, // TICK      -31
};

} // namespace mix
} // namespace abyss
