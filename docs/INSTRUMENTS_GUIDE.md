# Virtual Instruments: setup at gabay ng operator

## Installation (mula sa source, Windows)
1. I-extract ang project sa isang folder.
2. Patakbuhin ang `start.bat`.
3. Ilagay ang VST3 instruments sa `C:\Program Files\Common Files\VST3`.
4. Buksan ang Virtual Instruments, pumili ng audio output at MIDI device, at i-load ang instrument sa bawat track.

## Paggamit sa live
- Pumili ng track: F1 hanggang F5.
- Palit ng saved sound: Previous/Next sound o Page Up/Down. Kapag may favorites, sila lang ang iikutan.
- MIDI Learn: piliin ang action, pindutin ang MIDI Learn, at galawin ang pad, knob o footswitch.
- Biglang ingay: EMERGENCY MUTE.

## Favorites at sample rate
- Pumili ng instrument, pindutin ang ★ Favorite o pumili ng Category, tapos i-filter sa listahan.
- Sample rate: katabi ng buffer. 48000 lang ang gumagana sa Live Studio.

## Setups
- Mag-type ng pangalan (hal. Sunday AM) at pindutin ang Save.
- Load: muling bubukas ang window gamit ang setup. I-save muna ang mga binago mo.
- Open on startup: kusang bubukas ang setup kasama ng TanghalDeck. Tuwing bubuksan ang window, ang naka-save na bersyon ang gagamitin.

## Checklist bago ang service (i-record ang resulta)
- [ ] Gitara/bass sa amp, cabinet at iba pang VST3 effects
- [ ] ASIO at WASAPI sa 64, 128, 256 at 512 buffer: delay at putol
- [ ] 5 tracks nang sabay: CPU na ipinapakita sa window
- [ ] 2 hanggang 3 oras na tuloy-tuloy: walang putol o crash
