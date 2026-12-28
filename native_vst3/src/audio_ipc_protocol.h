#pragma once

#include <cstddef>
#include <cstdint>

namespace TanghalDeck::VST3IPC {
constexpr std::uint32_t kMagic = 0x54445633; // "TDV3"
constexpr std::uint32_t kVersion = 2;
constexpr std::uint32_t kMaxChannels = 8;
constexpr std::uint32_t kMaxFrames = 512;

struct SharedAudioBlock {
    std::uint32_t magic;
    std::uint32_t version;
    std::uint32_t state;       // 0=idle, 1=input ready, 2=output ready, 3=error
    std::uint32_t frames;
    std::uint32_t channels;    // negotiated from the plugin's first audio buses
    std::uint32_t sampleRate;
    std::uint64_t sequence;
    char error[256];
    float input[kMaxFrames * kMaxChannels];  // interleaved float32
    float output[kMaxFrames * kMaxChannels]; // interleaved float32
};

static_assert(offsetof(SharedAudioBlock, sequence) == 24, "IPC sequence offset changed");
static_assert(offsetof(SharedAudioBlock, input) == 288, "IPC input offset changed");
static_assert(offsetof(SharedAudioBlock, output) ==
              288 + kMaxFrames * kMaxChannels * sizeof(float), "IPC output offset changed");
} // namespace TanghalDeck::VST3IPC
