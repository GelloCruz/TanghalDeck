"""TanghalDeck Windows build entry point.

Modes:
  development    Reuse PyInstaller's work cache; build the app only.
  installer-only Reuse the existing dist/TanghalDeck folder; no app rebuild.
  release        Clean PyInstaller output, build the app and portable ZIP.

The native VST3 CMake cache is kept separately from PyInstaller's cache.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST_ROOT = ROOT / "dist"
APP_DIST = DIST_ROOT / "TanghalDeck"
PORTABLE_ZIP = ROOT / "TanghalDeck_Portable.zip"
NATIVE_BUILD = ROOT / "build" / "native-vst3"
PYINSTALLER_WORK = ROOT / "build" / "pyinstaller"
PYINSTALLER_SPEC = PYINSTALLER_WORK / "spec"
NATIVE_HOST = NATIVE_BUILD / "bin" / "Release" / "tanghaldeck_vst3_host.exe"

COLLECT_ALL = (
    "cyndilib", "imageio_ffmpeg", "faster_whisper", "yt_dlp", "pptx",
    "tkinterdnd2", "rembg", "onnxruntime", "soundcard", "sounddevice",
    "_sounddevice_data", "pedalboard", "ffpyplayer",
)
HIDDEN_IMPORTS = (
    "qrcode", "vst_host", "vst_controls", "native_vst3_bridge",
    "universal_audio", "audio_bus_engine", "audio_routing", "audio_outputs",
    "feedback", "system_center", "pythoncom", "pywintypes",
    "hulma_ai_vision", "hulma_storyboard", "hulma_ai_analysis",
    "hulma_ai_runtime", "hulma_music", "hulma_music_panel", "hulma_crew",
    "hulma_templates", "hulma_copystyle", "hulma_snap", "hulma_aisetup",
    "hulma_globe", "hulma_3d", "hulma_autocaption", "hulma_script",
    "hulma_tidy", "hulma_gap", "live_theme", "hulma_textremove",
    "win32com", "win32com.client", "win32gui", "win32con",
)


def require_file(path: Path) -> None:
    if not path.is_file():
        raise FileNotFoundError(f"Required build input is missing: {path.relative_to(ROOT)}")


def build_native_host() -> bool:
    """Build the VST3 host when an SDK is configured; preserve its CMake cache."""
    sdk = os.environ.get("VST3_SDK_ROOT", "").strip()
    if not sdk:
        if os.environ.get("REQUIRE_VST3_HOST") == "1":
            raise RuntimeError("VST3_SDK_ROOT is not set, so the native VST3 host cannot be built.")
        print("WARNING: VST3_SDK_ROOT is not set; this build has no native VST3 host.", flush=True)
        return False

    print("Building the native VST3 host (CMake cache is preserved)...", flush=True)
    subprocess.run(
        ["cmake", "-S", str(ROOT / "native_vst3"), "-B", str(NATIVE_BUILD),
         "-G", "Visual Studio 17 2022", "-A", "x64", f"-DVST3_SDK_ROOT={sdk}"],
        cwd=ROOT, check=True,
    )
    subprocess.run(
        ["cmake", "--build", str(NATIVE_BUILD), "--config", "Release",
         "--target", "tanghaldeck_vst3_host", "--parallel"],
        cwd=ROOT, check=True,
    )
    require_file(NATIVE_HOST)
    return True


def stage_native_host() -> None:
    internal = APP_DIST / "_internal"
    internal.mkdir(parents=True, exist_ok=True)
    shutil.copy2(NATIVE_HOST, internal / NATIVE_HOST.name)


def run_pyinstaller(mode: str) -> None:
    require_file(ROOT / "display_control.py")
    require_file(ROOT / "assets" / "icon.ico")

    command = [
        sys.executable, "-m", "PyInstaller", "--noconfirm",
        "--onedir", "--windowed", "--name", "TanghalDeck",
        "--icon", str(ROOT / "assets" / "icon.ico"),
        "--distpath", str(DIST_ROOT),
        "--workpath", str(PYINSTALLER_WORK),
        "--specpath", str(PYINSTALLER_SPEC),
    ]
    if mode == "release":
        command.append("--clean")

    for package in COLLECT_ALL:
        command.extend(("--collect-all", package))
    for module in HIDDEN_IMPORTS:
        command.extend(("--hidden-import", module))
    command.extend(("--collect-submodules", "win32com"))
    for folder in ("core", "ui", "present", "video", "audio", "remote"):
        command.extend(("--paths", f"TanghalDeck/{folder}"))
    command.extend(("--paths", "hulma", "display_control.py"))

    print(
        "[1/2] Building TanghalDeck "
        + ("with a clean release analysis..." if mode == "release"
           else "using the reusable PyInstaller cache..."),
        flush=True,
    )
    subprocess.run(command, cwd=ROOT, check=True)


def stage_resources() -> None:
    print("Staging/synchronizing application resources...", flush=True)
    APP_DIST.mkdir(parents=True, exist_ok=True)

    for filename in ("README.md", "RELEASE_NOTES.md"):
        source = ROOT / filename
        require_file(source)
        shutil.copy2(source, APP_DIST / filename)

    # copytree updates changed/new files and leaves unchanged files in place.
    shutil.copytree(ROOT / "assets", APP_DIST / "assets", dirs_exist_ok=True)

    optional_sound = ROOT / "undertaker_entrance.mp3"
    staged_sound = APP_DIST / optional_sound.name
    if optional_sound.is_file():
        shutil.copy2(optional_sound, staged_sound)
    elif staged_sound.exists():
        staged_sound.unlink()

    bible_source = ROOT / "bibles"
    bible_target = APP_DIST / "_internal" / "bibles"
    if bible_source.is_dir():
        shutil.copytree(bible_source, bible_target, dirs_exist_ok=True)
        # Remove files deleted from the source, without deleting the whole folder.
        source_files = {p.relative_to(bible_source) for p in bible_source.rglob("*") if p.is_file()}
        if bible_target.exists():
            for target_file in sorted((p for p in bible_target.rglob("*") if p.is_file()), reverse=True):
                if target_file.relative_to(bible_target) not in source_files:
                    target_file.unlink()
            for target_dir in sorted((p for p in bible_target.rglob("*") if p.is_dir()), reverse=True):
                try:
                    target_dir.rmdir()
                except OSError:
                    pass


def make_portable_zip() -> None:
    print("[2/2] Creating fresh TanghalDeck_Portable.zip...", flush=True)
    if PORTABLE_ZIP.exists():
        PORTABLE_ZIP.unlink()
    with zipfile.ZipFile(PORTABLE_ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(APP_DIST.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(APP_DIST))


def run_hulma_smoke_test() -> None:
    print("Testing Hulma before building...", flush=True)
    subprocess.run(
        [sys.executable, str(ROOT / "tests" / "smoke_hulma.py")],
        cwd=ROOT, check=True,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build TanghalDeck for Windows.")
    parser.add_argument(
        "--mode",
        choices=("development", "installer-only", "release"),
        default="development",
        help="development reuses cache; installer-only checks existing dist; release performs a clean app build and ZIP.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if sys.version_info[:2] != (3, 12):
        print(
            f"ERROR: TanghalDeck builds are standardized on Python 3.12; "
            f"this interpreter is {sys.version_info.major}.{sys.version_info.minor}.",
            file=sys.stderr,
        )
        return 2

    try:
        if args.mode == "installer-only":
            if not (APP_DIST / "TanghalDeck.exe").is_file():
                raise RuntimeError(
                    f"Existing application build not found: {APP_DIST / 'TanghalDeck.exe'}. "
                    "Run Development or Release Build first."
                )
            print("Installer-only mode: reusing the existing dist/TanghalDeck folder.")
            return 0

        run_hulma_smoke_test()

        if args.mode == "release":
            # Clean only PyInstaller outputs. Keep build/native-vst3 and its CMake cache.
            shutil.rmtree(PYINSTALLER_WORK, ignore_errors=True)
            if DIST_ROOT.exists():
                shutil.rmtree(DIST_ROOT)

        has_native_host = build_native_host()
        run_pyinstaller(args.mode)

        if not (APP_DIST / "TanghalDeck.exe").is_file():
            raise RuntimeError("PyInstaller completed but dist/TanghalDeck/TanghalDeck.exe was not created.")

        stage_resources()
        if has_native_host:
            stage_native_host()

        if args.mode == "release":
            make_portable_zip()
        else:
            print("Development build complete; portable ZIP was not created.")

    except (OSError, subprocess.CalledProcessError, RuntimeError) as error:
        print(f"BUILD FAILED: {error}", file=sys.stderr)
        return 1

    print("\nBUILD SUCCEEDED")
    print(f"Application folder: {APP_DIST}")
    if args.mode == "release":
        print(f"Portable archive:   {PORTABLE_ZIP}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
