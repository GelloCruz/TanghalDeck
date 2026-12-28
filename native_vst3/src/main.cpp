#include "public.sdk/source/vst/hosting/hostclasses.h"
#include "public.sdk/source/vst/hosting/module.h"
#include "public.sdk/source/vst/hosting/plugprovider.h"
#include "pluginterfaces/vst/ivstaudioprocessor.h"
#include "pluginterfaces/vst/ivstcomponent.h"

#include <algorithm>
#include <cmath>
#include <filesystem>
#include <iostream>
#include <string>

namespace {
using Steinberg::Vst::HostApplication;
using Steinberg::Vst::IComponent;
using Steinberg::Vst::IAudioProcessor;
using Steinberg::Vst::PluginContextFactory;
using VST3::Hosting::Module;

void printUsage()
{
    std::cout << "TanghalDeck Native VST3 Host\n"
              << "Usage:\n"
              << "  tanghaldeck_vst3_host.exe --probe <plugin.vst3>\n"
              << "  tanghaldeck_vst3_host.exe --process-test <plugin.vst3>\n";
}

int processTest(IComponent* component, IAudioProcessor* processor)
{
    constexpr Steinberg::int32 kBlockSize = 512;
    constexpr Steinberg::int32 kChannels = 2;

    if (component->getBusCount(Steinberg::Vst::MediaTypes::kAudio,
                               Steinberg::Vst::BusDirections::kInput) < 1 ||
        component->getBusCount(Steinberg::Vst::MediaTypes::kAudio,
                               Steinberg::Vst::BusDirections::kOutput) < 1) {
        std::cerr << "ERROR: The plugin needs at least one audio input and output bus for this test.\n";
        return 7;
    }

    Steinberg::Vst::BusInfo inputInfo {};
    Steinberg::Vst::BusInfo outputInfo {};
    if (component->getBusInfo(Steinberg::Vst::MediaTypes::kAudio,
                              Steinberg::Vst::BusDirections::kInput, 0, inputInfo) != Steinberg::kResultOk ||
        component->getBusInfo(Steinberg::Vst::MediaTypes::kAudio,
                              Steinberg::Vst::BusDirections::kOutput, 0, outputInfo) != Steinberg::kResultOk) {
        std::cerr << "ERROR: Could not read the plugin audio bus layout.\n";
        return 8;
    }

    if (inputInfo.channelCount != kChannels || outputInfo.channelCount != kChannels) {
        std::cerr << "ERROR: First audio bus must be stereo for this initial process test (input="
                  << inputInfo.channelCount << ", output=" << outputInfo.channelCount << ").\n";
        return 9;
    }

    Steinberg::Vst::SpeakerArrangement inputArrangement = Steinberg::Vst::kSpeakerArrStereo;
    Steinberg::Vst::SpeakerArrangement outputArrangement = Steinberg::Vst::kSpeakerArrStereo;
    if (processor->setBusArrangements(&inputArrangement, 1, &outputArrangement, 1) != Steinberg::kResultOk) {
        std::cerr << "ERROR: Plugin rejected stereo bus arrangement.\n";
        return 10;
    }

    if (component->activateBus(Steinberg::Vst::MediaTypes::kAudio,
                               Steinberg::Vst::BusDirections::kInput, 0, true) != Steinberg::kResultOk ||
        component->activateBus(Steinberg::Vst::MediaTypes::kAudio,
                               Steinberg::Vst::BusDirections::kOutput, 0, true) != Steinberg::kResultOk) {
        std::cerr << "ERROR: Could not activate plugin audio buses.\n";
        return 11;
    }

    Steinberg::Vst::ProcessSetup setup {};
    setup.processMode = Steinberg::Vst::ProcessModes::kRealtime;
    setup.symbolicSampleSize = Steinberg::Vst::SymbolicSampleSizes::kSample32;
    setup.maxSamplesPerBlock = kBlockSize;
    setup.sampleRate = 48000.0;

    if (processor->setupProcessing(setup) != Steinberg::kResultOk ||
        component->setActive(true) != Steinberg::kResultOk) {
        std::cerr << "ERROR: Plugin could not enter the active processing state.\n";
        return 12;
    }

    float inputLeft[kBlockSize] {};
    float inputRight[kBlockSize] {};
    float outputLeft[kBlockSize] {};
    float outputRight[kBlockSize] {};
    float* inputChannels[] = {inputLeft, inputRight};
    float* outputChannels[] = {outputLeft, outputRight};

    Steinberg::Vst::AudioBusBuffers inputBus {};
    inputBus.numChannels = kChannels;
    inputBus.channelBuffers32 = inputChannels;
    Steinberg::Vst::AudioBusBuffers outputBus {};
    outputBus.numChannels = kChannels;
    outputBus.channelBuffers32 = outputChannels;

    Steinberg::Vst::ProcessData data {};
    data.processMode = Steinberg::Vst::ProcessModes::kRealtime;
    data.symbolicSampleSize = Steinberg::Vst::SymbolicSampleSizes::kSample32;
    data.numSamples = kBlockSize;
    data.numInputs = 1;
    data.numOutputs = 1;
    data.inputs = &inputBus;
    data.outputs = &outputBus;

    if (processor->setProcessing(true) != Steinberg::kResultOk) {
        component->setActive(false);
        std::cerr << "ERROR: Plugin refused to start processing.\n";
        return 13;
    }

    const auto result = processor->process(data);
    processor->setProcessing(false);
    component->setActive(false);

    if (result != Steinberg::kResultOk) {
        std::cerr << "ERROR: VST3 process() returned failure.\n";
        return 14;
    }

    const bool finiteOutput =
        std::all_of(outputLeft, outputLeft + kBlockSize, [](float v) { return std::isfinite(v); }) &&
        std::all_of(outputRight, outputRight + kBlockSize, [](float v) { return std::isfinite(v); });
    if (!finiteOutput) {
        std::cerr << "ERROR: Plugin produced non-finite samples.\n";
        return 15;
    }

    std::cout << "PROCESS_STATUS: one_stereo_block_processed\n";
    std::cout << "SAMPLE_RATE: 48000\n";
    std::cout << "BLOCK_SIZE: " << kBlockSize << '\n';
    return 0;
}

int runPlugin(const std::filesystem::path& pluginPath, bool runProcessTest)
{
    if (!std::filesystem::exists(pluginPath)) {
        std::cerr << "ERROR: Plugin path does not exist: " << pluginPath.string() << '\n';
        return 2;
    }

    std::string error;
    auto module = Module::create(pluginPath.string(), error);
    if (!module) {
        std::cerr << "ERROR: Could not load VST3 module: " << error << '\n';
        return 3;
    }

    auto factory = module->getFactory();
    const auto classes = factory.classInfos();

    std::cout << "MODULE: " << module->getName() << '\n';
    std::cout << "PATH: " << module->getPath() << '\n';

    for (const auto& info : classes) {
        if (info.category() != "Audio Module Class")
            continue;

        std::cout << "EFFECT: " << info.name()
                  << " | vendor=" << info.vendor()
                  << " | version=" << info.version() << '\n';

        HostApplication hostApplication;
        PluginContextFactory::instance().setPluginContext(&hostApplication);

        Steinberg::Vst::PlugProvider provider(factory, info, true);
        Steinberg::IPtr<IComponent> component = provider.getComponent();
        if (!component) {
            std::cerr << "ERROR: VST3 component initialization failed.\n";
            return 4;
        }

        auto processor = Steinberg::U::cast<IAudioProcessor>(component);
        if (!processor) {
            std::cerr << "ERROR: Component does not expose IAudioProcessor.\n";
            return 5;
        }

        std::cout << "LOAD_STATUS: component_initialized\n";
        std::cout << "PROCESSOR_STATUS: audio_processor_available\n";
        return runProcessTest ? processTest(component, processor) : 0;
    }

    std::cerr << "ERROR: No VST3 audio-effect class was found in this bundle.\n";
    return 6;
}
} // namespace

int main(int argc, char* argv[])
{
    if (argc != 3) {
        printUsage();
        return 1;
    }

    const std::string command = argv[1];
    if (command == "--probe")
        return runPlugin(std::filesystem::path(argv[2]), false);
    if (command == "--process-test")
        return runPlugin(std::filesystem::path(argv[2]), true);

    printUsage();
    return 1;
}
