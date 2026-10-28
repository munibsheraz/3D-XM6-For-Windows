# XM6 Tracker v2

Run Start XM6.cmd. Select your XM6 headphones and press Start.
In Windows Settings > System > Sound > Volume mixer, set your music app output to CABLE Input (VB-Audio Virtual Cable). Keep the Windows default output on your headphones. Close the old tracker app first; both use the same sensor port.

Audio: music app -> VB-CABLE -> Python capture/bass split -> OpenAL HRTF -> headphones.
Sensor: Sony bridge -> local UDP -> listener orientation. Sensor loss holds the last direction and does not stop audio. Recenter when tracking returns.

This version removes automatic Windows routing, COM dependencies, the routing watchdog, silence-meter recovery, repair elevation, and packaging infrastructure. It retains stereo bass, the spatial toggle, speaker width, and gradual recentering. Queues are bounded; buffering is larger than v1, trading some latency for scheduling tolerance.

Each launch writes logs/session-*.log and logs/native-*.log; each playback session writes a tracker log. Open logs is available in the app. Audio errors remain displayed until the next Start. Stopping this app leaves your explicit music-app cable routing in place; switch that app back to Default to listen without the renderer.

Requires Windows, installed VB-CABLE, connected headphones, and Python 3.10+ to recreate the environment. Dependencies: numpy, sounddevice (plus cffi and pycparser). The local .venv is already installed. The Sony helper and OpenAL DLL are reused from v1, with their license files under tools. This is an experimental local build, not a signed standalone executable.

Controls: Speaker height ranges from -45° (below) to +45° (above), with 0° at ear level. Output volume ranges from 0% (mute) to 100%; default 75%. All sliders apply during playback. This volume controls the renderer, independently of Windows volume.

Equalizer: gentle complementary bass (<200 Hz), mid (200 Hz–4 kHz), and treble (>4 kHz) bands, each +/-12 dB, processed before spatial rendering. Flat is sample-transparent. Preamp (-12 to 0 dB) provides manual boost headroom; begin with preamp lowered by your largest boost. This is not a peak limiter or a guarantee against clipping after HRTF mixing. Reset EQ returns all four controls to 0 dB.
