# 1.1.43

### Bible API Key
- Added API Key button


# 1.1.42

### Windows Build System
- Added Development Build mode to reuse the PyInstaller cache and skip portable ZIP and installer generation.
- Added Installer Only mode to compile the installer using the existing application build.
- Added Release Build mode for a clean, reproducible build with portable ZIP and installer generation.
- Preserved the native VST3 build cache during release builds.
- Updated the build script to avoid unnecessary pip upgrades and reuse cached build artifacts during development.
- Configured GitHub Actions to use the full Release Build mode.

# 1.1.41

### Application Branding and Installation
- Renamed the Windows application executable from `DisplayControl.exe` to `TanghalDeck.exe`.
- Changed the installation directory to `%LOCALAPPDATA%\Programs\TanghalDeck`.
- Updated PyInstaller and installer packaging paths to use the TanghalDeck application name.
- Added a verified migration process for existing installations in `Display Control`.
- Preserved existing user settings and data in `%APPDATA%\DisplayControl`.
- Retained the existing application identifier for installation compatibility.
# 1.1.40

### PowerPoint Remote
- Space now plays or pauses a video. On a slide with animations, Space shows the animations first. (TanghalDeck's own slide show)
- Added a video time bar with ⏪ 10s and 10s ⏩ buttons, shown only to the operator.
- When presenting from Deck Studio, text boxes and videos can now be moved and resized, not just pictures.
- Double-click a text box to edit its words. Ctrl+Enter or a click outside saves, Esc cancels.

### Deck Studio
- Added the same video time bar and 10-second buttons under the slide.

### Fixes
- Fixed a crash that could happen when playing a video.
- Fixed a resized picture showing its old size again, and the flicker after resizing.
- Fixed a video possibly playing twice after its layer order was changed during a show.
- Added an error message when a recent PowerPoint file cannot be read.

# 1.1.39

### Virtual Instruments
- Previous/Next sound buttons (Page Up/Down), also assignable with MIDI Learn.
- Instrument name on each track button.
- Named setups, with one that can open together with TanghalDeck.
- Four-panel layout, sample rate choice, instrument favorites and categories.
- Browser remote: Instruments tab, with its own permission.
- Mixer window: a strip per track with its own MIDI input, audio output, level and pan.
- Output level meter and a darker theme with larger buttons.

# 1.1.38

### Hulma Creative Studio
- Added a Templates gallery: design templates and ready-to-use video edit combos.
- Added a Sidebar or Top bar layout option, and the studio now follows the app theme.
- Replaced the chat mascot with the TanghalDeck logo and its spinning orbit.

### Dashboard
- Added a Sidebar or Top bar menu option in Settings.
- The sidebar now resizes while you drag it.

### Live Production Studio
- Added streaming choices: Facebook, YouTube, Twitch, TikTok, Instagram, Kick, X and custom RTMP.
- Added a LIVE/REC timer, an audio meter and a View menu to show or hide parts.
- Added a full-screen camera multiview, and camera tiles that resize with the number of cameras.
- The studio now opens maximized.

# 1.1.37

### Dedicated Workspaces
- Added dedicated workspaces for the Lyrics Library, Bible Library, PowerPoint management and Media Library.
- Added centralized background and animation customization.
- Added slide preview and editing tools.

### HULMA AI Creative Studio
- Added a dedicated creative studio bringing together the AI Assistant, video generation and image generation.
- Added storyboard creation and scriptwriting tools.
- Added audio tools, timeline and production workspace, and creative asset management.

### System & Device Center
- Added a dedicated area for display configuration and audio device management.
- Added VST3 plugin and MIDI device management.
- Added remote access controls and performance monitoring.
- Centralized application settings, updates and diagnostics.

# 1.1.36

### Fixes
- The What's New window now shows the list of changes after an update.
- An unplugged mixer can now be reconnected.

### Recently added in 1.1.35
- Hulma AI Editor, a built-in video editor with AI-assisted tools.
- VST3 effects on each mixer channel.
- Updated audio engine with separate stream, record, master and monitor mixes.

# 1.1.35

### Hulma AI Editor
- New built-in video editor with AI-assisted editing tools.

### VST3 effects
- Each mixer channel now has a VST button to add its own VST3 effects.
- Scan for installed plugins, reorder them, and turn them on or off.
- Adjust plugin controls with sliders. Settings are saved.

### Audio
- Updated audio engine with separate stream, record, master and monitor mixes.

# 1.1.34

### Video backgrounds
- Brightness, contrast, saturation, blur and opacity now run on the graphics card, so changing them no longer drops frames.
- New Ultra (60 FPS) performance mode, chosen by hand.

### Bible
- New Text case option: Normal, UPPERCASE, lowercase, Capitalize Each Word.
- Six more versions: Ang Dating Biblia 1905 (Tagalog), Pinadayag (Cebuano), BBE, Webster, YLT, Geneva 1599.

# 1.1.33

### Audio Mixer
- New My mixer switch: Auto, On or Off.

# 1.1.32

### Audio Mixer
- Fixed: a mixer split into several input strips is now detected.

# 1.1.31

### Control window
- Larger display previews, so slides are easier to read.

### Audio Mixer
- Desktop Audio and Mic/Aux now show their EQ knobs and effects only when a mixer is detected.

### Test Band
- Each test instrument now has EQ, FX, reverb, effect, knobs and preset controls.

# 1.1.30

### Video backgrounds and performance
- Video lyrics backgrounds now play on the graphics card, including in Test mode.
- New Performance window: PC specs, speed test and quality modes.
- Smoother test screen preview while presenting.
- Fixed: with a graphics card video, Emergency black now stays black.

### Live events
- Emergency black, pre-event check and cue list.
- Live Production Studio: Preview and Program, multiple cameras, overlays and transitions.
- Media Library and Recently deleted songs.
- Safer saving of data files.

### Remote access: access control and activity log
- Each person signs in with their own 6-digit PIN, with their own permissions. The old shared access key no longer works.
- People can choose their own PIN at first sign-in.
- New activity log, signed-in device list and sign-in lockout.
- Fixed: Bible search in the browser remote did not work.
- Fixed: "Go to slide" with an empty box jumped to slide 1.
- Fixed: the PIN of a newly added person was not shown.

# 1.1.29

### Mixer FX
- Introduced Mixer FX improvements and enhanced audio processing controls.
- Improved mixer channel-level effects and audio management.

### Browser-Based Remote Control
- Enhanced browser-based remote control for Lyrics, Bible, Timer and PowerPoint.
- Improved responsive controls for desktop and mobile browsers.
- Added convenient remote presentation navigation and control.
- Maintained remote authentication and security protections.

# 1.1.28

### Remote Control UI Refresh — Batch 06
- Rebuilt the browser remote as a responsive, touch-friendly TanghalDeck control center with dedicated Lyrics, Bible, Timer and PowerPoint sections.
- Lyrics: retain the searchable song library, slide preview, presentation navigation, song editing and background/effect settings.
- Bible: search bundled and user-imported Bible versions, select a verse, present it to the chosen output, and navigate the chapter from the phone or browser.
- Timer: set minutes/seconds, start/pause, reset, view live countdown status and show the timer on the selected output.
- PowerPoint: view the running presentation status, move previous/next, jump to a slide number and end the show.
- The browser remote does not expose Camera & Live controls. Camera and live-streaming operations remain available only on the main TanghalDeck computer.
- Preserved the existing Tailscale-only access and Batch 05 authentication/audit protections. The Windows remote client remains a separate interface.
- Added regression checks for the four remote sections, responsive layout, excluded Camera & Live controls and remote action wiring.


### Stability Batch 04
- Qt Camera & Live now watches Windows camera-device changes and refreshes the camera picker automatically.
- The selected camera is tracked by its device ID; when it disconnects, TanghalDeck waits for that same camera instead of silently switching to another camera.
- Camera capture errors trigger automatic reconnect attempts with a bounded backoff, and retry timers are cancelled when the camera window closes.
- The legacy Camera & Live preview now retries indefinitely with a capped delay after FFmpeg camera-capture failures; retry backoff resets when frames resume.
- Encoder startup failures close the temporary local audio socket, and forced encoder termination now waits briefly for process exit.
- Added regression tests for camera hot-plug recovery, preview retry timing, retry cancellation and encoder cleanup.

### Stability Batch 03
- Added bounded automatic retry for microphone and desktop-audio capture after device or driver errors.
- Reconnect attempts keep the originally selected device; the app does not silently switch to another input.
- Added disconnect/reconnect status messages and reset stale audio buffers while waiting for recovery.
- Closing a channel cancels its retry wait and cleans up any DirectShow FFmpeg capture process.
- Corrected the audio-processing return statement and made retry backoff callable from capture workers; added regression tests for both.


## Stability Batch 02

- Fixed **Displays → Refresh** to call the existing `App.refresh()` method; the previous menu callback referenced a nonexistent method and raised an AttributeError.
- Preview worker shutdown now waits briefly for an in-progress capture to finish.
- Audio input meter/listener workers now have an explicit stop-and-join lifecycle when the monitor is hidden or the selected input changes.
- Main application shutdown is guarded against duplicate close requests.

## Stability foundation

- Added local rotating application logs and crash reports for uncaught main-thread, worker-thread and Tkinter callback exceptions.
- Added credential redaction for common access keys, tokens, passwords and authorization headers in diagnostic output.
- Added **Settings → Diagnostics & support → Export diagnostics report** with runtime/dependency information, active thread names and recent logs.
- Diagnostics remain on the local computer; no automatic telemetry or crash upload is performed.


- Audio Mixer: Narrow view, Channels list, peak hold, groups, shared reverb, Inspector, LUFS meter, drag to reorder, strip colours.
- Scenes: fade between scenes, including IN strips and Beta test.
- Errors are now saved to a log file.

# 1.1.27

- Updater: corrected GitHub release lookup to use the TanghalDeck repository.
- Updater: publishes the complete release notes to GitHub so the in-app What's New window shows the actual changes after updating.

# 1.1.26

- Navigation: Hide panel / Open panel button, remembered between sessions.
- Camera & Live: uses NVIDIA hardware encoding when available.
- Smoother output frame rendering while streaming or recording.
- Fixed the status message after choosing a layout preset.

# 1.1.25

- Saved Lyrics: Import and Export a song, a folder, or everything to move it to another PC, including backgrounds, text style and transitions.

# 1.1.24

- Modern Navigation: improved access to dashboard sections and application controls.
- PowerPoint Remote: added Main + Slide Cards presentation layout.
- PowerPoint Remote: responsive slide thumbnail grid with five cards per row by default.
- PowerPoint Remote: fixed preview initialization and layout panel errors.
- Timer: improved background rendering and fixed timer display flickering.
- Improved application stability and interface consistency.
- Updated release and installer configuration.

# 1.1.21

- Audio Mixer: console-style channel strips, input names, master volume and limiter.
- Input Monitor for Windows audio inputs.
- Choose which mixer inputs to stream, with an audio delay setting.
- No-audio warning and automatic reconnect for live streams.

# 1.1.18

- Improved Facebook Live microphone capture buffering and normalized mono/stereo capture before mixing.
- Increased live audio input buffering and removed the forced no-buffer mode from the PCM audio input.
- Added audio-capture failure messages for microphone and desktop-audio sources while streaming.
- Added **Show Current PPT** to bring back the active PowerPoint remote and restore/reopen its slideshow without selecting the file again.


## Stability Batch 05 — Remote access security

- Upgraded remote access keys to 256-bit random values, automatically replacing legacy shorter keys.
- Added per-client failed-key throttling and a temporary lockout after repeated failures.
- Added rotating local security audit logs for denied connections, authentication failures, key rotation, media uploads and remote actions. Sensitive request contents and credentials are not recorded.
- Added browser security response headers and explicit Tailscale-only access checks.
- Documented mobile browser access, Windows remote client access, key revocation and the current remote API scope.

## Hulma AI Director — Visual Understanding (development milestone)
- Added an offline scene-analysis module that reuses the low-resolution frames already decoded by Hulma.
- Added an **Analyze scenes** action in the AI Director panel. It reports likely scene boundaries, brightness, movement, and detail indicators without changing the timeline.
- Analysis is CPU-capable and does not require a GPU or additional machine-learning packages.
- Reports explicitly distinguish technical visual measurements from semantic recognition; people, objects, actions, and speech meaning are not identified by this milestone.
- Added automated tests for scene-change detection, time-range continuity, and invalid analysis ranges.


## Hulma AI Storyboard Generator
- Added AI-generated storyboard cards with extracted frame thumbnails and timestamps.
- Added local vision descriptions for each sampled moment, including people, objects, actions, setting, and confidence.
- Added heuristic highlight scores based on technical visual signals and scene description cues. Scores are advisory, not objective quality ratings.
- Added a reorderable storyboard preview with per-card include/exclude controls.
- Added approval-gated timeline application using source-time clip ranges and undo snapshots.
- Continuous recordings are sampled at regular intervals even when there are no camera cuts.
