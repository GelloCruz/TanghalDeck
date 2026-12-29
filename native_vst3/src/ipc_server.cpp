#include "ipc_server.h"
#include "audio_ipc_protocol.h"

#include "public.sdk/source/common/memorystream.h"
#include "public.sdk/source/vst/hosting/hostclasses.h"
#include "public.sdk/source/vst/hosting/parameterchanges.h"
#include "public.sdk/source/vst/hosting/module.h"
#include "public.sdk/source/vst/hosting/plugprovider.h"
#include "pluginterfaces/vst/ivstaudioprocessor.h"
#include "pluginterfaces/vst/ivstcomponent.h"
#include "pluginterfaces/vst/ivsteditcontroller.h"

#define NOMINMAX
#include <Windows.h>

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <memory>
#include <filesystem>
#include <iostream>
#include <string>
#include <vector>

namespace {
using namespace Steinberg;
using namespace Steinberg::Vst;
using VST3::Hosting::Module;
using TanghalDeck::VST3IPC::SharedAudioBlock;
using TanghalDeck::VST3IPC::SharedControlBlock;

std::wstring widen(const std::string& value)
{
    if (value.empty()) return {};
    const int size = MultiByteToWideChar(CP_UTF8, 0, value.c_str(), -1, nullptr, 0);
    std::wstring result(static_cast<std::size_t>(size), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, value.c_str(), -1, result.data(), size);
    if (!result.empty()) result.pop_back();
    return result;
}

std::string jsonText(const TChar* value)
{
    const auto* wide = reinterpret_cast<const wchar_t*>(value);
    const int size = WideCharToMultiByte(CP_UTF8, 0, wide, -1, nullptr, 0, nullptr, nullptr);
    std::string utf8(size > 0 ? static_cast<std::size_t>(size) : 1, '\0');
    if (size > 0) WideCharToMultiByte(CP_UTF8, 0, wide, -1, utf8.data(), size, nullptr, nullptr);
    utf8.pop_back();
    std::string out = "\"";
    for (const char c : utf8) {
        if (c == '"' || c == '\\') { out += '\\'; out += c; }
        else if (static_cast<unsigned char>(c) < 0x20) {
            char escaped[8];
            std::snprintf(escaped, sizeof(escaped), "\\u%04x", c);
            out += escaped;
        } else out += c;
    }
    return out + "\"";
}

std::string displayText(IEditController* controller, ParamID paramId, ParamValue value)
{
    String128 text{};
    if (controller->getParamStringByValue(paramId, value, text) != kResultOk) return "\"\"";
    return jsonText(text);
}

std::string listParameters(IEditController* controller)
{
    std::string json = "[";
    const int32 count = controller->getParameterCount();
    for (int32 index = 0; index < count; ++index) {
        ParameterInfo info{};
        if (controller->getParameterInfo(index, info) != kResultOk) continue;
        if (info.flags & (ParameterInfo::kIsReadOnly | ParameterInfo::kIsHidden)) continue;
        const ParamValue value = controller->getParamNormalized(info.id);
        if (json.size() > 1) json += ",";
        json += "{\"id\":" + std::to_string(info.id) + ",\"title\":" + jsonText(info.title) +
                ",\"units\":" + jsonText(info.units) + ",\"steps\":" + std::to_string(info.stepCount) +
                ",\"value\":" + std::to_string(value) +
                ",\"text\":" + displayText(controller, info.id, value) + "}";
    }
    return json + "]";
}

void appendChunk(std::vector<std::uint8_t>& out, MemoryStream& stream)
{
    const auto size = static_cast<std::uint32_t>(stream.getSize());
    const auto* head = reinterpret_cast<const std::uint8_t*>(&size);
    out.insert(out.end(), head, head + sizeof(size));
    const auto* data = reinterpret_cast<const std::uint8_t*>(stream.getData());
    if (size) out.insert(out.end(), data, data + size);
}

bool readChunk(const std::uint8_t*& cursor, const std::uint8_t* end, std::vector<char>& chunk)
{
    std::uint32_t size = 0;
    if (static_cast<std::size_t>(end - cursor) < sizeof(size)) return false;
    std::memcpy(&size, cursor, sizeof(size));
    cursor += sizeof(size);
    if (static_cast<std::size_t>(end - cursor) < size) return false;
    chunk.assign(cursor, cursor + size);
    cursor += size;
    return true;
}

// Handles one request. Runs on the same thread as process(), so no locking is needed.
void handleControl(SharedControlBlock& block, IComponent* component, IEditController* controller,
                   IAudioProcessor* processor, ParameterChanges& changes)
{
    std::vector<std::uint8_t> reply;
    std::string error;
    const auto size = std::min(block.size, TanghalDeck::VST3IPC::kControlCapacity);
    const std::uint8_t* cursor = block.payload;
    const std::uint8_t* end = block.payload + size;
    auto replyText = [&reply](const std::string& text) { reply.assign(text.begin(), text.end()); };

    if (block.command == TanghalDeck::VST3IPC::kListParameters) {
        if (controller) replyText(listParameters(controller));
        else error = "This plugin has no parameter controller.";
    } else if (block.command == TanghalDeck::VST3IPC::kSetParameter) {
        std::uint32_t paramId = 0;
        double value = 0.0;
        if (!controller || size != sizeof(paramId) + sizeof(value)) {
            error = "Invalid parameter change.";
        } else {
            std::memcpy(&paramId, cursor, sizeof(paramId));
            std::memcpy(&value, cursor + sizeof(paramId), sizeof(value));
            value = std::max(0.0, std::min(1.0, value));
            controller->setParamNormalized(paramId, value);
            int32 queueIndex = 0, pointIndex = 0;
            if (auto* queue = changes.addParameterData(paramId, queueIndex))
                queue->addPoint(0, value, pointIndex);
            // Parameter flush, so the change applies even while no audio is flowing.
            ProcessData flush{};
            flush.processMode = ProcessModes::kRealtime;
            flush.symbolicSampleSize = SymbolicSampleSizes::kSample32;
            flush.inputParameterChanges = &changes;
            processor->process(flush);
            changes.clearQueue();
            replyText(displayText(controller, paramId, value));
        }
    } else if (block.command == TanghalDeck::VST3IPC::kGetState) {
        MemoryStream componentState, controllerState;
        if (component->getState(&componentState) != kResultOk) {
            error = "The plugin could not save its state.";
        } else {
            if (controller) controller->getState(&controllerState);
            appendChunk(reply, componentState);
            appendChunk(reply, controllerState);
        }
    } else if (block.command == TanghalDeck::VST3IPC::kSetState) {
        std::vector<char> componentData, controllerData;
        if (!readChunk(cursor, end, componentData) || !readChunk(cursor, end, controllerData)) {
            error = "Saved plugin state is damaged.";
        } else {
            MemoryStream componentState(componentData.data(), static_cast<TSize>(componentData.size()));
            if (component->setState(&componentState) != kResultOk) {
                error = "The plugin rejected the saved state.";
            } else if (controller) {
                componentState.seek(0, IBStream::kIBSeekSet, nullptr);
                controller->setComponentState(&componentState);
                if (!controllerData.empty()) {
                    MemoryStream controllerState(controllerData.data(), static_cast<TSize>(controllerData.size()));
                    controller->setState(&controllerState);
                }
            }
        }
    } else {
        error = "Unknown control command.";
    }

    if (error.empty() && reply.size() > TanghalDeck::VST3IPC::kControlCapacity)
        error = "Plugin data is too large.";
    if (!error.empty()) reply.assign(error.begin(), error.end());
    if (!reply.empty()) std::memcpy(block.payload, reply.data(), reply.size());
    block.size = static_cast<std::uint32_t>(reply.size());
    block.status = error.empty() ? 1u : 2u;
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

    std::unique_ptr<PlugProvider> provider;   // must outlive the component and controller
    IPtr<IComponent> component;
    IPtr<IEditController> controller;
    IPtr<IAudioProcessor> processor;
    for (const auto& info : factory.classInfos()) {
        if (info.category() != "Audio Module Class") continue;
        provider = std::make_unique<PlugProvider>(factory, info, true);
        component = provider->getComponent();
        controller = provider->getController();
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
    const auto controlName = prefix + L"_ctl";
    HANDLE controlMapping = CreateFileMappingW(INVALID_HANDLE_VALUE, nullptr, PAGE_READWRITE, 0,
                                               static_cast<DWORD>(sizeof(SharedControlBlock)), controlName.c_str());
    HANDLE controlEvent = CreateEventW(nullptr, FALSE, FALSE, (prefix + L"_ctlreq").c_str());
    HANDLE controlDone = CreateEventW(nullptr, FALSE, FALSE, (prefix + L"_ctlresp").c_str());
    auto* control = controlMapping ? static_cast<SharedControlBlock*>(MapViewOfFile(
        controlMapping, FILE_MAP_ALL_ACCESS, 0, 0, sizeof(SharedControlBlock))) : nullptr;
    ParameterChanges changes;
    HANDLE mapping = CreateFileMappingW(INVALID_HANDLE_VALUE, nullptr, PAGE_READWRITE, 0,
                                        static_cast<DWORD>(sizeof(SharedAudioBlock)), mapName.c_str());
    HANDLE inputEvent = CreateEventW(nullptr, FALSE, FALSE, inputName.c_str());
    HANDLE outputEvent = CreateEventW(nullptr, FALSE, FALSE, outputName.c_str());
    HANDLE stopEvent = CreateEventW(nullptr, TRUE, FALSE, stopName.c_str());
    if (!mapping || !inputEvent || !outputEvent || !stopEvent || !control || !controlEvent || !controlDone) {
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

    HANDLE waits[] = {stopEvent, inputEvent, controlEvent};
    while (true) {
        const DWORD wait = WaitForMultipleObjects(3, waits, FALSE, INFINITE);
        if (wait == WAIT_OBJECT_0) break;
        if (wait == WAIT_OBJECT_0 + 2) {
            handleControl(*control, component, controller, processor, changes);
            SetEvent(controlDone);
            continue;
        }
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
    UnmapViewOfFile(control);
    CloseHandle(controlMapping); CloseHandle(controlEvent); CloseHandle(controlDone);
    CloseHandle(mapping); CloseHandle(inputEvent); CloseHandle(outputEvent); CloseHandle(stopEvent);
    std::cout << "IPC_STOPPED\n";
    return 0;
}
} // namespace

int runIpcServer(const std::filesystem::path& pluginPath, const std::string& id)
{
    return serve(pluginPath, id);
}
