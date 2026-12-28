#pragma once

#include <cstddef>\n#include <cstdint>

namespace TanghalDeck::VST3IPC {
constexpr std::uint32_t kMagic = 0x54445633; // "TDV3"
constexpr std::uint32_t kVersion = 1;
constexpr std::uint32_t kChannels = 2;
constexpr std::uint32_t kMaxFrames = 512;

struct SharedAudioBlock {
    std::uint32_t magic;
    std::uint32_t version;
    std::uint32_t state;       // 0=idle, 1=input ready, 2=output ready, 3=error
    std::uint32_t frames;
    std::uint32_t channels;
    std::uint32_t sampleRate;
    std::uint64_t sequence;
    char error[256];
    float input[kMaxFrames * kChannels];
    float output[kMaxFrames * kChannels];
};
} // namespace TanghalDeck::VST3IPC
