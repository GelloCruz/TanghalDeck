"""Makes the modules under TanghalDeck/ importable by their plain names."""
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
FOLDERS = ("core", "ui", "present", "video", "audio", "remote")

for _name in FOLDERS:
    _folder = os.path.join(ROOT, "TanghalDeck", _name)
    if _folder not in sys.path:
        sys.path.append(_folder)

# Run-from-source data lives here. The installed app keeps using %APPDATA%.
DATA = os.path.join(ROOT, "data")
_DATA_FILES = (
    "settings.json",
    "display_names.json",
    "saved_lyrics.json",
    "lyrics_folders.json",
    "lyrics_style.json",
    "dashboard.json",
    "midi.json",
    "pending_update.json",
    "last_seen_version.txt",
    "test_screens.json",
    "error_log.txt",
    "media_library.json",
    "deleted_songs.json",
    "scripture_last.json",
    "scripture_style.json",
    "custom_scriptures.json",
    "camera_settings.json",
    "camera_state.json",
    "camera_command.json",
    "mixer_scenes.json",
    "scenes.json",
    "cues.json",
    "remote.json",
    "remote_peers.json",
    "remote_audit.log",
    "tanghaldeck_errors.log",
)


def migrate_data(root=ROOT, data=DATA):
    """Move data files left in the root by older versions into data/.

    If both places have the file, the newer one wins and the other is kept as .old.
    """
    os.makedirs(data, exist_ok=True)
    names = [n for f in _DATA_FILES for n in (f, f + ".bak")] + ["my_bibles", "diagnostics"]
    for name in names:
        old, new = os.path.join(root, name), os.path.join(data, name)
        if not os.path.exists(old):
            continue
        try:
            if not os.path.exists(new):
                os.replace(old, new)
            elif os.path.isfile(old):
                if os.path.getmtime(old) > os.path.getmtime(new):
                    os.replace(new, new + ".old")
                    os.replace(old, new)
                else:
                    os.replace(old, new + ".old")
        except OSError as error:
            print("Could not move", name, "into data/:", error)
