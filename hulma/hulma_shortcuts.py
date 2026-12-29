"""Plain chat commands that need no AI model: button nicknames, a transition on one cut,
and LUT / background / import by file name, without the file picker."""
import os
import re
import shutil

# phrase -> the editor's button (by attribute, so renaming its label does not break this)
BUTTONS = (
    (r"polish(?: (?:my|the|this|ang|ung|yung))?(?: (?:video|edit))?(?: ko)?|i ?polish(?: (?:mo )?(?:ang |ung |yung )?video(?: ko)?)?", "polish_button"),
    (r"analy[sz]e(?: (?:the|my|ang|ung|yung))?(?: (?:footage|video|scenes?))?(?: ko)?|find(?: the)? scenes?|hanapin(?: ang| ung| yung)?(?: mga)? scenes?", "analyze_button"),
    (r"describe(?: the)? scenes?|understand(?: the| my)?(?: video| footage| scenes?)?", "understand_button"),
    (r"(?:create|make|generate|gawa|gumawa)(?: an?| ng)? storyboard|storyboard", "storyboard_button"),
    (r"(?:create|make)(?: an?)? edit|smart(?: first)? cut|(?:create )?intelligent edit", "intelligent_button"),
    (r"final review|review(?: my| the)? (?:video|edit|project)(?: before export)?", "final_review_button"),
)
FILLER = r"^(?:(?:please|paki|pwede(?: mo(?:ng)?)?|puwede(?: mo(?:ng)?)?|can you|hulma)\s+)+|(?:\s+(?:please|nga|naman|po|mo))+$"
FOLDERS = ("Downloads", "Desktop", "Pictures", "Videos", "Music", "Documents")
PICTURES = (".png", ".jpg", ".jpeg", ".bmp", ".webp")
MEDIA = PICTURES + (".mp4", ".mov", ".mkv", ".webm", ".mp3", ".wav", ".m4a", ".aac", ".ogg")


def find_file(name, kinds):
    """A full path, or a file name looked up in the usual folders (newest first)."""
    name = os.path.expanduser(str(name).strip().strip('"“”'))
    if os.path.isfile(name):
        return name if name.lower().endswith(kinds) else None
    wanted, hits = name.lower(), []
    home = os.path.expanduser("~")
    roots = [os.path.join(base, f) for base in (home, os.path.join(home, "OneDrive")) for f in FOLDERS]
    for root in roots:
        for folder, subfolders, files in os.walk(root):
            if folder[len(root):].count(os.sep) >= 2:          # stay shallow so the app does not freeze
                subfolders[:] = []
            hits += [os.path.join(folder, f) for f in files if f.lower().endswith(kinds)
                     and wanted in (f.lower(), os.path.splitext(f)[0].lower())]
    return max(hits, key=os.path.getmtime) if hits else None


HELP = ("Puwede mong sabihin: trim / split / delete / duplicate; filter, brightness, zoom, rotate, crop; captions, title, "
        "sticker, music, sound effect, transition, fade; play, pause, next clip, pumunta sa 0:10; export, save; "
        "o ang mismong pangalan ng kahit anong button.")
UNIT = r"(\d+(?:\.\d+)?) ?(?:s|sec|secs|seconds?|segundo)"
SIDES = {"kaliwa": "cl", "left": "cl", "kanan": "cr", "right": "cr", "taas": "ct", "top": "ct", "baba": "cb", "bottom": "cb"}


def extra(raw, w):
    """More everyday phrases. Each must be the whole message."""
    m = lambda pattern: re.fullmatch(pattern, w)
    if m(r"help|tulong|ano(?:-ano)?(?: pa)? ang (?:kaya mo|mga command\w*)|what can you do|commands?"):
        return [dict(action="help")]
    if x := m(rf"(?:putulin|cut|trim|tanggalin|alisin|bawasan)(?: ang| the)? (unang|first|huling|last) {UNIT}"):
        return [dict(action="trim", **{"cut_start" if x[1] in ("unang", "first") else "cut_end": float(x[2])})]
    if x := m(rf"(?:trim|paikliin|iklian)(?: (?:ang |the )?video)? (?:to|sa|ng) {UNIT}"):
        return [dict(action="trim", seconds=float(x[1]))]
    if x := m(r"(?:i-?)?(?:rotate|ikot|paikutin)(?: (?:ng|by|sa))? (-?\d+)(?: degrees?| deg)?"):
        return [dict(action="adjust", prop="rot", to=float(x[1]))]
    if x := m(rf"(?:i-?)?crop(?: ang| sa| the)? ({'|'.join(SIDES)})"):
        return [dict(action="adjust", prop=SIDES[x[1]])]
    if m(r"(?:ibalik (?:sa )?default|reset(?: all| lahat)?)"):
        return [dict(action="reset")]
    if x := m(r"(?:gawing |gawin(?:g)? |set |change )?(?:aspect )?(4:5|1:1|9:16|16:9)"):
        return [dict(action="aspect", ratio=x[1])]
    if x := m(r"(?:add |lagyan ng |maglagay ng )?(mosaic|blur)"):
        return [dict(action="mosaic", name=x[1].title())]
    if m(r"(?:add|lagyan ng|maglagay ng) (?:a )?marker"):
        return [dict(action="marker")]
    if m(r"(?:i-?)?(?:play)(?: mo| ang video| the video| video)?"):
        return [dict(action="playback", on=True)]
    if m(r"(?:i-?)?(?:pause|stop|ihinto|itigil)(?: mo| ang video| the video| video)?"):
        return [dict(action="playback", on=False)]
    if x := m(r"(?:(?:go to|pumunta sa|lipat sa) )?(next|previous|susunod na|naunang) clip"):
        return [dict(action="step_clip", by=1 if x[1] in ("next", "susunod na") else -1)]
    if x := m(rf"(?:pumunta sa|punta sa|seek(?: to)?|go to|jump to|lipat sa) (?:(\d+):(\d\d)|{UNIT})"):
        return [dict(action="seek", at=int(x[1]) * 60 + int(x[2]) if x[1] else float(x[3]))]
    if x := m(r"(?:change|palitan ang|gawing)?(?: ?the)? ?font(?: to| ng| sa)? (.+)"):
        return [dict(action="caption_style", target="text", font=x[1].title())]
    if m(r"(?:gawing |make (?:it )?)?(?:black and white|black & white|b&w)"):
        return [dict(action="look", name="Hard B&W")]
    if x := re.fullmatch(r"(?:palitan ang pangalan ng project(?: na| ng| sa)?|rename (?:the )?project(?: to| as)?) (.+)", raw, re.I):
        return [dict(action="rename", name=x[1])]
    for pattern, label in ((r"color grad(?:e|ing)", "color grading"), (r"multicam", "multicam and best takes")):
        if m(pattern):
            return [dict(action="press", name=label)]
    if m(r"import(?: (?:a )?(?:video|file|media))?"):
        return [dict(action="button", name="import_button")]
    return None


def read(ed, text):
    raw = " ".join(text.strip().split()).rstrip(".!")
    w = re.sub(FILLER, "", raw.lower()).strip()
    for pattern, attr in BUTTONS:
        if re.fullmatch(pattern, w):
            return [dict(action="button", name=attr)]
    more = extra(raw, w)
    if more:
        return more

    found = re.fullmatch(r"(?:add|apply|lagyan ng|maglagay ng|lagay(?: ng)?)?\s*(.*?transition.*?)\s+"
                         r"(?:sa|on|to|at|between|before|bago)(?: (?:pagitan ng|the))?\s+"
                         r"(?:(?:clip ?(\d+))(?:\s*(?:at|and|&|-)\s*(?:clip ?)?(\d+))?|(selected(?: clip)?|ito|dito|napili))", w)
    if found:
        import hulma_commands as commands
        names = sorted(commands.TRANSITIONS, key=len, reverse=True)
        kind = next((n for n in names if re.search(rf"(?<!\w){re.escape(n.lower())}(?!\w)", found[1])), None)
        left = found[1].replace(kind.lower(), "") if kind else found[1]
        if re.sub(r"\b(transitions?|na|a|the|ang)\b|\s", "", left):
            return None                                       # something else was asked too
        clip = "selected" if found[4] else max(int(found[2]), int(found[3] or 0))
        return [dict(action="cut_transition", name=kind or "Cross-dissolve", clip=clip)]

    found = re.match(r"(?:load|apply|add|use|lagay(?: ang)?|gamitin(?: ang)?)\s+(?:the )?lut\s+(.+)$", raw, re.I)
    if found:
        return [dict(action="lut", name=found[1])]

    ext = r"[\"“]?(.+?\.(?:png|jpe?g|bmp|webp))[\"”]?"
    found = (re.fullmatch(rf"(?:gawing|gawin(?:g)?|set|use|gamitin)\s+(?:ang |si |ung |yung )?{ext}\s+(?:na |as |bilang )?(?:the )?(?:background|bg)", raw, re.I)
             or re.fullmatch(rf"(?:set |change |gawing )?(?:background|bg)(?: picture)?\s*(?::|to|=|ay|si)\s*{ext}", raw, re.I))
    if found:
        return [dict(action="background", name=found[1])]
    return None


def button(ed, step):
    b = getattr(ed, step["name"], None)
    if b is None:
        raise ValueError("hindi pa handa ang button na iyon")
    if not b.isEnabled():
        raise ValueError(f"naka-disable ngayon ang “{b.text()}”")
    label = b.text().split("  ", 1)[-1]
    b.click()
    return f"pinindot ang “{label}”"


def cut_transition(ed, step):
    import hulma_commands as commands
    if len(ed.clips) < 2:
        raise ValueError("kailangan ng 2 clip o higit pa para sa transition. Puwede mong sabihin ang “lagyan ng fade”")
    clip = step.get("clip")
    if clip == "selected":
        clip = ed.current + 1
    n = int(clip)
    if not 1 <= n <= len(ed.clips):
        raise ValueError(f"walang clip {n}; {len(ed.clips)} lang ang clip")
    index = max(1, n - 1)                                     # clip 1: the cut right after it
    code = next((c for name, c in commands.TRANSITIONS.items()
                 if str(step.get("name")).lower() in (name.lower(), c)), None)
    if code is None:
        raise ValueError(f"walang transition na “{step.get('name')}”")
    ed.remember()
    ed.clips[index]["trans"], ed.clips[index]["tdur"] = code, .45
    commands.redraw(ed)
    return f"{step['name']} transition sa pagitan ng clip {index} at {index + 1}"


def lut(ed, step):
    import hulma_commands as commands
    import hulma_style
    import hulma_target as target
    name = str(step.get("name") or "")
    path = find_file(name, (".cube",))
    if not path:
        raise ValueError(f"hindi ko makita ang LUT na “{name}” sa Downloads, Desktop o Documents. Ibigay ang buong path")
    hulma_style.read_cube(path)                               # says so when the file is not a 3D LUT
    found = [i for i in commands.items(ed, step.get("target"), True) if target.supports(i, "bright")]
    if not found:
        raise ValueError("pumili ng video o picture")
    kept = hulma_style.effects.new_file(".cube")
    shutil.copyfile(path, kept)
    ed.remember()
    for item in found:
        item["lut"] = kept
    commands.redraw(ed)
    return f"LUT na {os.path.basename(path)} sa {commands.described(ed, found)}"


def help_(ed, step):
    return HELP


def playback(ed, step):
    if bool(ed.playing()) != step["on"]:
        ed.toggle_play()
    return "nagpe-play" if step["on"] else "naka-pause"


def step_clip(ed, step):
    n = ed.current + step["by"]
    if not 0 <= n < len(ed.clips):
        raise ValueError("wala nang clip sa direksyong iyon")
    ed.focus = None
    ed.select(n)
    return f"clip {n + 1}"


def seek(ed, step):
    ed.go(float(step["at"]))
    return f"lumipat sa {step['at']:g}s"


def rename(ed, step):
    ed.name_box.setText(step["name"])
    return f"pangalan ng project: {step['name']}"


ACTIONS = {"help": help_, "playback": playback, "step_clip": step_clip, "seek": seek, "rename": rename, "button": button, "cut_transition": cut_transition, "lut": lut}
