#include "public.sdk/source/vst/hosting/hostclasses.h"
#include "public.sdk/source/vst/hosting/module.h"
#include "public.sdk/source/vst/hosting/plugprovider.h"
#include "pluginterfaces/vst/ivstaudioprocessor.h"
#include "pluginterfaces/vst/ivstcomponent.h"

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
              << "Usage: tanghaldeck_vst3_host.exe --probe <plugin.vst3>\n";
}

int probePlugin(const std::filesystem::path& pluginPath)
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

    bool foundAudioEffect = false;
    for (const auto& info : classes) {
        if (info.category() != Steinberg::Vst::kVstAudioEffectClass)
            continue;

        foundAudioEffect = true;
        std::cout << "EFFECT: " << info.name()
                  << " | vendor=" << info.vendor()
                  << " | version=" << info.version() << '\n';

        // Instantiate the first audio-effect component as a smoke test. This
        // verifies more than just finding the .vst3 bundle on disk.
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
        return 0;
    }

    if (!foundAudioEffect) {
        std::cerr << "ERROR: No VST3 audio-effect class was found in this bundle.\n";
        return 6;
    }

    return 0;
}
} // namespace

int main(int argc, char* argv[])
{
    if (argc != 3 || std::string(argv[1]) != "--probe") {
        printUsage();
        return 1;
    }

    return probePlugin(std::filesystem::path(argv[2]));
}
