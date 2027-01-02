"""Build the TanghalDeck Windows application and portable ZIP.

Both build_exe.bat and GitHub Actions call this file so PyInstaller options,
resource copying, and portable archive contents stay consistent.
Run from the repository root with the project's supported Python version.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST_ROOT = ROOT / "dist"
APP_DIST = DIST_ROOT / "DisplayControl"
PORTABLE_ZIP = ROOT / "TanghalDeck_Portable.zip"
NATIVE_BUILD = ROOT / "build" / "native-vst3"
NATIVE_HOST = NATIVE_BUILD / "bin" / "Release" / "tanghaldeck_vst3_host.exe"

COLLECT_ALL = (
    "cyndilib",
    "imageio_ffmpeg",
    "faster_whisper",
    "yt_dlp",
    "pptx",
    "tkinterdnd2",
    "rembg",
    "onnxruntime",
    "soundcard",
    "sounddevice",
    "_sounddevice_data",
    "pedalboard",
    "ffpyplayer",
)
HIDDEN_IMPORTS = (
    "qrcode",
    "vst_host", "vst_controls", "native_vst3_bridge",
    "universal_audio", "audio_bus_engine",
    "audio_routing", "audio_outputs", "feedback",
    "system_center",
    "pythoncom",
    "pywintypes",
    "hulma_ai_vision",
    "hulma_storyboard",
    "hulma_ai_analysis",
    "hulma_ai_runtime",
    "hulma_music",
    "hulma_music_panel",
    "hulma_crew",
    "hulma_templates",
    "hulma_copystyle",
    "hulma_snap",
    "hulma_aisetup",
    "hulma_globe",
    "hulma_3d",
    "hulma_autocaption",
    "hulma_script",
    "hulma_tidy",
    "hulma_gap",
    "live_theme",
    "hulma_textremove",
    "win32com",
    "win32com.client",
    "win32gui",
    "win32con",
)


def require_file(path: Path) -> None:
    if not path.is_file():
        raise FileNotFoundError(f"Required build input is missing: {path.relative_to(ROOT)}")


def build_native_host() -> bool:
    """Compile the VST3 host when VST3_SDK_ROOT points to the Steinberg SDK.

    Release builds set REQUIRE_VST3_HOST=1 so they cannot ship without it.
    """
    sdk = os.environ.get("VST3_SDK_ROOT", "").strip()
    if not sdk:
        if os.environ.get("REQUIRE_VST3_HOST") == "1":
            raise RuntimeError("VST3_SDK_ROOT is not set, so the native VST3 host cannot be built.")
        print("WARNING: VST3_SDK_ROOT is not set; this build has no native VST3 host.", flush=True)
        return False
    print("Building the native VST3 host...", flush=True)
    subprocess.run(["cmake", "-S", str(ROOT / "native_vst3"), "-B", str(NATIVE_BUILD),
                    "-G", "Visual Studio 17 2022", "-A", "x64", f"-DVST3_SDK_ROOT={sdk}"],
                   cwd=ROOT, check=True)
    subprocess.run(["cmake", "--build", str(NATIVE_BUILD), "--config", "Release",
                    "--target", "tanghaldeck_vst3_host", "--parallel"], cwd=ROOT, check=True)
    require_file(NATIVE_HOST)
    return True


def stage_native_host() -> None:
    internal = APP_DIST / "_internal"      # where vst_host.find_native_host() looks
    internal.mkdir(parents=True, exist_ok=True)
    shutil.copy2(NATIVE_HOST, internal / NATIVE_HOST.name)


def run_pyinstaller() -> None:
    require_file(ROOT / "display_control.py")
    require_file(ROOT / "assets" / "icon.ico")

    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--windowed",
        "--name",
        "DisplayControl",
        "--icon",
        "assets/icon.ico",
    ]
    for package in COLLECT_ALL:
        command.extend(("--collect-all", package))
    for module in HIDDEN_IMPORTS:
        command.extend(("--hidden-import", module))
    command.extend(("--collect-submodules", "win32com"))
    for folder in ("core", "ui", "present", "video", "audio", "remote"):
        command.extend(("--paths", f"TanghalDeck/{folder}"))
    command.extend(("--paths", "hulma", "display_control.py"))

    print("[1/3] Building DisplayControl with the shared PyInstaller configuration...", flush=True)
    subprocess.run(command, cwd=ROOT, check=True)


def stage_resources() -> None:
    print("[2/3] Staging application resources...", flush=True)
    for filename in ("README.md", "RELEASE_NOTES.md"):
        source = ROOT / filename
        require_file(source)
        shutil.copy2(source, APP_DIST / filename)

    shutil.copytree(ROOT / "assets", APP_DIST / "assets", dirs_exist_ok=True)

    optional_sound = ROOT / "undertaker_entrance.mp3"
    if optional_sound.is_file():
        shutil.copy2(optional_sound, APP_DIST / optional_sound.name)

    bible_source = ROOT / "bibles"
    if bible_source.is_dir():
        internal_dir = APP_DIST / "_internal"
        internal_dir.mkdir(parents=True, exist_ok=True)
        bible_target = internal_dir / "bibles"
        if bible_target.exists():
            shutil.rmtree(bible_target)
        shutil.copytree(bible_source, bible_target)


def make_portable_zip() -> None:
    print("[3/3] Creating TanghalDeck_Portable.zip...", flush=True)
    if PORTABLE_ZIP.exists():
        PORTABLE_ZIP.unlink()
    with zipfile.ZipFile(PORTABLE_ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(APP_DIST.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(APP_DIST))


def main() -> int:
    if sys.version_info[:2] != (3, 12):
        print(
            f"ERROR: TanghalDeck builds are standardized on Python 3.12; "
            f"this interpreter is {sys.version_info.major}.{sys.version_info.minor}.",
            file=sys.stderr,
        )
        return 2

    try:
        print("Testing Hulma before building...", flush=True)
        subprocess.run([sys.executable, str(ROOT / "tests" / "smoke_hulma.py")], cwd=ROOT, check=True)
        if (ROOT / "build").exists():
            shutil.rmtree(ROOT / "build")
        if DIST_ROOT.exists():
            shutil.rmtree(DIST_ROOT)
        has_native_host = build_native_host()     # fail early, before the long app build
        run_pyinstaller()
        if not APP_DIST.is_dir():
            raise RuntimeError("PyInstaller completed but dist/DisplayControl was not created.")
        stage_resources()
        if has_native_host:
            stage_native_host()
        make_portable_zip()
        shutil.rmtree(ROOT / "build", ignore_errors=True)   # PyInstaller work files, not needed after a build
    except (OSError, subprocess.CalledProcessError, RuntimeError) as error:
        print(f"BUILD FAILED: {error}", file=sys.stderr)
        return 1

    print("\nBUILD SUCCEEDED")
    print(f"Application folder: {APP_DIST}")
    print(f"Portable archive:   {PORTABLE_ZIP}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
