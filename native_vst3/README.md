# TanghalDeck Native VST3 Host

TanghalDeck hosts VST3 audio effects in a separate Windows process using the
official Steinberg VST3 SDK. The Python mixer adapter communicates with each
host through a bounded shared-memory audio block and Windows events.

## Current implementation

- Loads the first VST3 audio-effect class in a plugin bundle.
- Activates the first input and output audio buses.
- Processes 32-bit float audio at 48 kHz, in blocks of up to 512 frames.
- Supports mono and stereo plugin buses. Mono effects are adapted to stereo
  mixer strips by sending a centered mono signal and duplicating the result.
- Keeps plugin processing out of the mixer output callback by invoking it from
  the channel capture/processing path.
- Uses a separate process per plugin, a configurable startup wait, and a short
  processing timeout. A failed or timed-out plugin is disabled and bypassed so
  the dry signal can continue.
- Retains the Pedalboard adapter as a fallback when the native executable is
  not present.

The current adapter does not yet provide plugin parameter automation, plugin
editor windows, MIDI/instrument hosting, or multibus surround routing. The first
audio input and output buses must have matching mono or stereo channel counts.
The host is Windows-only.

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

## Probe an installed effect

```powershell
.`build\native-vst3\bin\Release\tanghaldeck_vst3_host.exe` --probe "C:\Program Files\Common Files\VST3\YourEffect.vst3"
```

A successful probe prints the effect name and confirms component initialization
and the `IAudioProcessor` interface.

## Use the IPC bridge

The Python adapter is used by `vst_host.py` when the native executable is
available. For an isolated manual test:

```python
from native_vst3_bridge import NativeVST3Bridge

with NativeVST3Bridge(
    r"build\\native-vst3\\bin\\Release\\tanghaldeck_vst3_host.exe",
    r"C:\\Program Files\\Common Files\\VST3\\YourEffect.vst3",
) as host:
    processed = host.process_block(stereo_audio)
```

Input audio must be a NumPy float32 array with shape `(frames, channels)`,
where channels matches the plugin's mono or stereo input bus. Each call accepts
1–512 frames at 48 kHz. Calls are synchronous and should not be made from a
real-time audio callback.

## Safety and limitations

Third-party VST3 plugins execute in separate processes, which helps isolate a
plugin crash from the main application. It does not guarantee that every plugin
is safe, stable, or compatible. Test unfamiliar plugins before using them in a
live stream. A plugin timeout or processing error disables that plugin and
returns the unprocessed signal for that effect stage.
