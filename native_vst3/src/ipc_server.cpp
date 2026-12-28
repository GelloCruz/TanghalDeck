#include "ipc_server.h"
#include "audio_ipc_protocol.h"

#include "public.sdk/source/vst/hosting/hostclasses.h"
#include "public.sdk/source/vst/hosting/module.h"
#include "public.sdk/source/vst/hosting/plugprovider.h"
#include "pluginterfaces/vst/ivstaudioprocessor.h"
#include "pluginterfaces/vst/ivstcomponent.h"

#define NOMINMAX
#include <Windows.h>

#include <algorithm>
#include <cstring>
#include <filesystem>
#include <iostream>
#include <string>
#include <vector>

namespace {
using namespace Steinberg;
using namespace Steinberg::Vst;
using VST3::Hosting::Module;
using TanghalDeck::VST3IPC::SharedAudioBlock;

std::wstring widen(const std::string& value)
{
    if (value.empty()) return {};
    const int size = MultiByteToWideChar(CP_UTF8, 0, value.c_str(), -1, nullptr, 0);
    std::wstring result(static_cast<std::size_t>(size), L'\\0');
    MultiByteToWideChar(CP_UTF8, 0, value.c_str(), -1, result.data(), size);
    if (!result.empty()) result.pop_back();
    return result;
}

int serve(const std::filesystem::path& pluginPath, const std::string& id)
{
    if (id.empty() || id.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-") != std::string::npos) {
        std::cerr << "ERROR: IPC id may contain only letters, numbers, '_' and '-'.\n";
        return 20;
    }
    if (!std::filesystem::exists(pluginPath)) {
        std::cerr << "ERROR: Plugin path does not exist: " << pluginPath.string() << '\n';
        return 2;
    }

    std::string loadError;
    auto module = Module::create(pluginPath.string(), loadError);
    if (!module) {
        std::cerr << "ERROR: Could not load VST3 module: " << loadError << '\n';
        return 3;
    }
    auto factory = module->getFactory();
    HostApplication hostApplication;
    PluginContextFactory::instance().setPluginContext(&hostApplication);

    IPtr<IComponent> component;
    IPtr<IAudioProcessor> processor;
    for (const auto& info : factory.classInfos()) {
        if (info.category() != "Audio Module Class") continue;
        PlugProvider provider(factory, info, true);
        component = provider.getComponent();
        if (component) processor = U::cast<IAudioProcessor>(component);
        if (component && processor) break;
    }
    if (!component || !processor) {
        std::cerr << "ERROR: No usable VST3 audio effect found.\n";
        return 4;
    }

    BusInfo inputInfo{}, outputInfo{};
    if (component->getBusInfo(MediaTypes::kAudio, BusDirections::kInput, 0, inputInfo) != kResultOk ||
        component->getBusInfo(MediaTypes::kAudio, BusDirections::kOutput, 0, outputInfo) != kResultOk) {
        std::cerr << "ERROR: Could not read the plugin's first audio bus layout.\n";
        return 5;
    }
    const auto channels = static_cast<std::uint32_t>(inputInfo.channelCount);
    if (channels == 0 || channels > TanghalDeck::VST3IPC::kMaxChannels ||
        outputInfo.channelCount != inputInfo.channelCount) {
        std::cerr << "ERROR: First input/output buses must have the same 1-"
                  << TanghalDeck::VST3IPC::kMaxChannels << " channel count (input="
                  << inputInfo.channelCount << ", output=" << outputInfo.channelCount << ").\n";
        return 5;
    }
    if (component->activateBus(MediaTypes::kAudio, BusDirections::kInput, 0, true) != kResultOk ||
        component->activateBus(MediaTypes::kAudio, BusDirections::kOutput, 0, true) != kResultOk) {
        std::cerr << "ERROR: Could not activate plugin audio buses.\n";
        return 6;
    }

    ProcessSetup setup{};
    setup.processMode = ProcessModes::kRealtime;
    setup.symbolicSampleSize = SymbolicSampleSizes::kSample32;
    setup.maxSamplesPerBlock = static_cast<int32>(TanghalDeck::VST3IPC::kMaxFrames);
    setup.sampleRate = 48000.0;
    if (processor->setupProcessing(setup) != kResultOk || component->setActive(true) != kResultOk ||
        processor->setProcessing(true) != kResultOk) {
        std::cerr << "ERROR: Plugin could not start processing.\n";
        component->setActive(false);
        return 7;
    }

    const auto prefix = std::wstring(L"Local\\TanghalDeckVST3_") + widen(id);
    const auto mapName = prefix + L"_mem";
    const auto inputName = prefix + L"_input";
    const auto outputName = prefix + L"_output";
    const auto stopName = prefix + L"_stop";
    HANDLE mapping = CreateFileMappingW(INVALID_HANDLE_VALUE, nullptr, PAGE_READWRITE, 0,
                                        static_cast<DWORD>(sizeof(SharedAudioBlock)), mapName.c_str());
    HANDLE inputEvent = CreateEventW(nullptr, FALSE, FALSE, inputName.c_str());
    HANDLE outputEvent = CreateEventW(nullptr, FALSE, FALSE, outputName.c_str());
    HANDLE stopEvent = CreateEventW(nullptr, TRUE, FALSE, stopName.c_str());
    if (!mapping || !inputEvent || !outputEvent || !stopEvent) {
        std::cerr << "ERROR: Could not create IPC mapping/events (Win32 " << GetLastError() << ").\n";
        if (mapping) CloseHandle(mapping);
        if (inputEvent) CloseHandle(inputEvent);
        if (outputEvent) CloseHandle(outputEvent);
        if (stopEvent) CloseHandle(stopEvent);
        processor->setProcessing(false);
        component->setActive(false);
        return 8;
    }

    auto* shared = static_cast<SharedAudioBlock*>(MapViewOfFile(mapping, FILE_MAP_ALL_ACCESS, 0, 0, sizeof(SharedAudioBlock)));
    if (!shared) {
        std::cerr << "ERROR: Could not map shared audio block.\n";
        CloseHandle(mapping); CloseHandle(inputEvent); CloseHandle(outputEvent); CloseHandle(stopEvent);
        processor->setProcessing(false); component->setActive(false);
        return 9;
    }
    std::memset(shared, 0, sizeof(*shared));
    shared->magic = TanghalDeck::VST3IPC::kMagic;
    shared->version = TanghalDeck::VST3IPC::kVersion;
    shared->channels = channels;
    shared->sampleRate = 48000;
    std::cout << "IPC_READY: " << id << " channels=" << channels << std::endl;

    std::vector<std::vector<float>> inputStorage(channels, std::vector<float>(TanghalDeck::VST3IPC::kMaxFrames));
    std::vector<std::vector<float>> outputStorage(channels, std::vector<float>(TanghalDeck::VST3IPC::kMaxFrames));
    std::vector<float*> inputPointers(channels);
    std::vector<float*> outputPointers(channels);
    for (std::uint32_t channel = 0; channel < channels; ++channel) {
        inputPointers[channel] = inputStorage[channel].data();
        outputPointers[channel] = outputStorage[channel].data();
    }
    AudioBusBuffers inputBus{};
    inputBus.numChannels = static_cast<int32>(channels);
    inputBus.channelBuffers32 = inputPointers.data();
    AudioBusBuffers outputBus{};
    outputBus.numChannels = static_cast<int32>(channels);
    outputBus.channelBuffers32 = outputPointers.data();
    ProcessData data{};
    data.processMode = ProcessModes::kRealtime;
    data.symbolicSampleSize = SymbolicSampleSizes::kSample32;
    data.numInputs = 1;
    data.numOutputs = 1;
    data.inputs = &inputBus;
    data.outputs = &outputBus;

    HANDLE waits[] = {stopEvent, inputEvent};
    while (true) {
        const DWORD wait = WaitForMultipleObjects(2, waits, FALSE, INFINITE);
        if (wait == WAIT_OBJECT_0) break;
        if (wait != WAIT_OBJECT_0 + 1) {
            std::cerr << "ERROR: IPC wait failed (Win32 " << GetLastError() << ").\n";
            break;
        }
        const auto frames = shared->frames;
        if (shared->magic != TanghalDeck::VST3IPC::kMagic ||
            shared->version != TanghalDeck::VST3IPC::kVersion ||
            shared->channels != channels || frames == 0 ||
            frames > TanghalDeck::VST3IPC::kMaxFrames) {
            shared->state = 3;
            std::strncpy(shared->error, "Invalid shared audio block header.", sizeof(shared->error) - 1);
            SetEvent(outputEvent);
            continue;
        }
        data.numSamples = static_cast<int32>(frames);
        for (std::uint32_t frame = 0; frame < frames; ++frame) {
            for (std::uint32_t channel = 0; channel < channels; ++channel) {
                inputStorage[channel][frame] = shared->input[frame * channels + channel];
            }
        }
        const auto result = processor->process(data);
        if (result != kResultOk) {
            shared->state = 3;
            std::strncpy(shared->error, "VST3 process() returned failure.", sizeof(shared->error) - 1);
        } else {
            for (std::uint32_t frame = 0; frame < frames; ++frame) {
                for (std::uint32_t channel = 0; channel < channels; ++channel) {
                    shared->output[frame * channels + channel] = outputStorage[channel][frame];
                }
            }
            shared->state = 2;
        }
        SetEvent(outputEvent);
    }

    processor->setProcessing(false);
    component->setActive(false);
    UnmapViewOfFile(shared);
    CloseHandle(mapping); CloseHandle(inputEvent); CloseHandle(outputEvent); CloseHandle(stopEvent);
    std::cout << "IPC_STOPPED\n";
    return 0;
}
} // namespace

int runIpcServer(const std::filesystem::path& pluginPath, const std::string& id)
{
    return serve(pluginPath, id);
}
