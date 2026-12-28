# TanghalDeck Native VST3 Host

This is the first native-host milestone. It uses the official Steinberg VST3 SDK
and runs as a separate Windows process from the Python/Qt application.

## Current scope

- Load a VST3 bundle through Steinberg's hosting module API.
- Enumerate audio-effect classes in the bundle.
- Instantiate the first audio-effect component.
- Verify that the component exposes the VST3 audio processor interface.
- Run an initial 512-sample, 48 kHz stereo processing block with `--process-test`.

The process test currently supports plugins whose first audio input and output buses are stereo. The first IPC bridge milestone now adds a separate `--serve` process and a bounded shared-memory stereo block transport (48 kHz, up to 512 frames). `native_vst3_bridge.py` is the Python client. The bridge is not yet connected to the mixer callback; it is a synchronous development transport, not a production low-latency audio engine. Variable channel layouts, parameter automation, and a plugin editor remain future work.

This is a loading/initialization smoke test only. Real-time audio processing,
shared-memory transport, plugin parameter control, editor windows, and crash
supervision are later milestones. Do not connect this executable to live audio
yet.

## Requirements

- Windows 10/11 x64
- Visual Studio 2022 C++ build tools
- CMake 3.25 or newer
- Git

## Get the Steinberg SDK

Clone the SDK with its submodules:

```powershell
git clone --recursive https://github.com/steinbergmedia/vst3sdk.git third_party/vst3sdk
```

## Configure and build

From the TanghalDeck repository root:

```powershell
cmake -S native_vst3 -B build/native-vst3 -G "Visual Studio 17 2022" -A x64 -DVST3_SDK_ROOT="$PWD/third_party/vst3sdk"
cmake --build build/native-vst3 --config Release
```

## Run the IPC host\n\nStart the Python bridge with the built executable and an installed effect:\n\n```python\nfrom native_vst3_bridge import NativeVST3Bridge\n\nwith NativeVST3Bridge(\n    r"build\\native-vst3\\bin\\Release\\tanghaldeck_vst3_host.exe",\n    r"C:\\Program Files\\Common Files\\VST3\\YourEffect.vst3",\n) as host:\n    processed = host.process_block(stereo_audio)  # NumPy float32, stereo\n```\n\nThe first version accepts 1–512 frames per call, stereo float32, 48 kHz. Calls are synchronous and should be made from a test thread, never a real-time audio callback.\n\n## Probe an installed effect

```powershell
.`build\native-vst3\bin\Release\tanghaldeck_vst3_host.exe` --probe "C:\Program Files\Common Files\VST3\YourEffect.vst3"
```

The exact output directory can vary by CMake generator. A successful probe
prints the effect name and confirms component initialization and the
IAudioProcessor interface.

## Safety

Run third-party plugins only when you trust their source. The separate process
is the first step toward crash isolation, but the current smoke-test executable
does not yet implement a supervisor or audio IPC.
