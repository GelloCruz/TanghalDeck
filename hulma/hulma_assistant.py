"""Free-form commands for the AI Director: a local Ollama model turns a request into editor actions."""
import json
import os
import re
import threading
import urllib.request

from PySide6.QtCore import QObject, QTimer, Signal, QSettings
from PySide6.QtWidgets import QMessageBox

import hulma_agent
import hulma_ai_runtime as runtime
import hulma_autocaption
import hulma_commands as commands
import hulma_engine as engine
from hulma_jobs import Job
import hulma_extras as extras
import hulma_style

TRANSITIONS = {name: code for name, code in extras.TRANSITIONS if code}
LOOKS = {name.replace("&&", "&"): values for name, values in hulma_style.LOOKS.items()}

SYSTEM = f"""You control a video editor. The user writes in English, Tagalog or Taglish.
Reply with JSON only: {{"steps":[{{"action":"...", ...}}], "cannot":["requests no action can do"],"reply":"your chat answer"}}
For greetings, questions or small talk, use "steps":[] and answer in "reply", in the user's language.
For editing requests leave "reply" empty: never claim that something was done; the editor reports that itself.
Never add steps the user did not ask for.
"target" is optional: a file name, "clip 2", "selected", "all", "captions", "text", "music", "sfx", "voiceover".
Actions:
look: name, one of {list(LOOKS)}; target
adjust: prop (bright, contrast, sat, warmth, scale, x, y, rot, opacity, vol, speed, fadein, fadeout, cl, cr, ct, cb); to (exact value) or by (change) or down (true for less); target
toggle: prop (flip, flipv, blurbg, mute, voice, stab); on; target
reset: what (color, frame, audio, all); target
delete: target
remove: what (captions, title, music, sfx, voiceover, transition, background, greenscreen, fade, filter, keyframes, markers); target
trim: cut_start or cut_end (seconds to take off), or from and to, or seconds (keep only this long)
split: at
duplicate: target
place: target; start; seconds (how long it stays)
title: text, seconds, at
edit_text: text, target
caption_style: target ("captions" or "text"); color and outline and bg as #rrggbb; bigger (true/false); position (top, middle, bottom)
captions
fade: seconds, target
transition: name, one of {list(TRANSITIONS)}
background: name (picture in Media)
add_media: name
music: name (audio in Media, or a built-in mood)
aspect: ratio "16:9", "9:16", "1:1", "4:5"
remove_silence
auto_edit
highlights: seconds
freeze, reverse (clip or video layer); target
speed_ramp: name (slow, fast), main video clip
globe: name (a 3D preset such as Globe Ikot, Coin Spin, Flip Pahalang, Card Swing, Floating 3D, Fly In, Vortex Twist), a round part of a picture clip; target
remove_video_background: name (optional picture in Media), main video clip
intro, outro: text, theme
sticker: name (arrow, circle, box, line, heart, star, fire, like, check), color
text_preset: name, text
greenscreen: color (#rrggbb to make see-through); target
duck: percent (how much quieter the music gets while someone speaks)
beats: every (markers on the music beats)
split_markers
thumbnail: name
import: path (only a path the user typed)
marker: at
undo, redo
export: name, resolution (720, 1080, 2160), format (mp4, mp3, gif)
save: name
press: name (a button of the editor, exactly as listed below; use for anything the actions above cannot do)
remove_media: name (take a file out of Media)
element: name (a backdrop or overlay)
sfx: name (a built-in sound effect)
color_effect: name
motion: name (camera motion such as Zoom in, Pan left, Shake)
design: name (a text design)
mosaic: name (Mosaic or Blur)
pip: name (a file in Media, shown as picture-in-picture)
curve: name (brighten, darken, contrast, fade), channel (all, red, green, blue)
wheel: part (shadow, midtone, highlight), name (a color)
grade_reset
track_blur (motion tracking for the mosaic or blur)
ramp: name (a speed ramp)
choose: name (the exact text of a dropdown choice)
Write every text in plain words only: no HTML tags and no Markdown.
Use only these actions. Put what none of them can do in "cannot"."""


CHAT_AIS = ("Gemini", "Groq", "Claude", "Ollama")


def chat_order():
    """The AIs to try for a chat message: the one picked in AI Setup first, the rest as backup."""
    picked = QSettings("Hulma", "Editor").value("ai/chat", "auto")
    ready = {service[0] for service in hulma_agent.services()} | {"Ollama"}
    order = [name for name in CHAT_AIS if name in ready]
    if picked in order:
        order.remove(picked)
        order.insert(0, picked)
    return order


def cloud_chat(words, system, past, name):
    """Ask one online service (Gemini, Groq or Claude) whose API key is set."""
    _, variable, url, model = next(s for s in hulma_agent.services() if s[0] == name)
    key = os.environ[variable]
    turns = [*past, {"role": "user", "content": words}]
    headers = {"content-type": "application/json", "user-agent": "Hulma/1.0"}
    if name == "Claude":
        body = dict(model=model, max_tokens=2000, system=system, messages=turns)
        headers.update({"x-api-key": key, "anthropic-version": "2023-06-01"})
    else:
        body = dict(model=model, messages=[{"role": "system", "content": system}, *turns])
        headers["authorization"] = f"Bearer {key}"
    request = urllib.request.Request(url, json.dumps(body).encode(), headers)
    with urllib.request.urlopen(request, timeout=45) as reply:
        data = json.load(reply)
    return ("".join(b.get("text", "") for b in data["content"]) if name == "Claude"
            else data["choices"][0]["message"]["content"])


def chat(words, system, past, order):
    """(reply, who answered, what failed before that)."""
    failed = []
    for name in order:
        try:
            if name == "Ollama":
                reply, _ = runtime.ollama_chat(words, system, timeout=180, history=past)
            else:
                reply = cloud_chat(words, system, past, name)
            return reply, name, failed
        except Exception as error:
            failed.append(f"{name}: {error}")
    raise RuntimeError("; ".join(failed))


def wants_full_edit(words):
    """True for "edit my video" requests, which go straight to Pro Edit without asking the model."""
    w = words.lower()
    if re.search(r"\b(paa?no|how|bakit|why|wag|huwag|don't|dont)\b", w):
        return False
    features = sum(x in w for x in ("audio", "text", "caption", "effect", "transition", "filter", "keyframe"))
    return bool(re.search(r"(auto|pro).?edit|edit\w*\b.{0,25}\bvideo|video.{0,25}\bi?-?edit", w)) or features >= 3


def media_request(words, names):
    """("background" or "add", file name) for plain requests about a file in Media, else None.
    names: [(file name, is a picture)]. The name is "" when it is not clear which file is meant."""
    w = words.lower()
    if re.search(r"\b(paa?no|how|why|bakit|wag|huwag|don'?t|remove|delete|tanggal\w*|alisin)\b", w):
        return None
    named = [n for n, _ in names if n.lower() in w]
    if not named:
        named = [n for n, _ in names if re.search(rf"(?<![\w.]){re.escape(n.rsplit('.', 1)[0].lower())}(?![\w.])", w)]
    name = max(named, key=len, default="")
    if (re.search(r"\b(background|backdrop|bg)\b", w) and not re.search(r"\b(music|noise|colou?r|kulay|blur)\b", w)
            and re.search(r"\b(make|set|use|insert|add|put|gawin\w*|i?lagay|gamit\w*|as)\b", w)):
        pictures = [n for n, picture in names if picture]
        if name not in pictures:
            name = pictures[0] if len(pictures) == 1 and not named else ""
        return "background", name
    if name and "timeline" in w and re.search(r"\b(insert|add|put|place|i?lagay|isingit)\b", w):
        return "add", name
    return None


def media_items(ed):
    """File name -> (item in Media, original path, is a picture)."""
    found = {}
    for i in range(ed.library.count()):
        item = ed.library.item(i)
        path = item.media.get("source") or item.media["path"]
        found[item.media["name"]] = (item, path, path.lower().endswith(engine.IMAGES))
    return found


def set_background(ed, path):
    """The picture behind everything, from the start to the end of the project."""
    total = max([ed.duration()] + [s["at"] + s["dur"] for s in ed.sounds])
    if not ed.clips:
        if total <= 0:
            total = 5.0
        picture = hulma_autocaption.background(ed.canvas, "#000000", path)
        ed.remember()
        ed.autocap.cover(0.0, total)            # the bottom lane, under the captions
        layer = next(l for l in ed.layers if l.get("capbg"))
        layer.update(path=picture, start=0.0, dur=total)
    else:
        ed.remember()
        for c in ed.clips:
            c["bgimg"], c["blurbg"] = path, False
            if c.get("gap"):
                c["chroma"] = "#000000"         # the black filler turns see-through
            else:
                c["scale"] = min(c["scale"], .82)    # shrink the video so the picture shows
    ed.extra.sync(); ed.lanes.fit(); ed.timeline.fit(); ed.stage.refresh()


def wants_captions(words):
    """True for a plain "add captions" request."""
    w = words.lower()
    return bool(re.search(r"caption|subtitle", w)) and not re.search(
        r"\b(paa?no|how|bakit|why|wag|huwag|don'?t|remove|delete|tanggal\w*|alisin|edit|style|kulay|color)\b", w)


def caption_sounds(ed):
    """Captions for songs and voice on a timeline that has no video."""
    sounds = [s for s in ed.sounds if s.get("kind") != "sfx"]
    if not sounds:
        raise ValueError("there is no video or audio on the timeline yet. Drag the mp3 from Media first")
    ed.autocap.waiting.extend(sounds)
    ed.autocap.next()


def timeline(ed):
    """What the model needs to know about the open project."""
    return ("\n\nThe project now (never ask the user to upload what is already here):\n" + commands.state(ed)
            + "\nButtons: " + "; ".join(commands.buttons(ed)))


def parse(reply):
    data = json.loads(reply[reply.index("{"):reply.rindex("}") + 1])
    steps = [s for s in data.get("steps", []) if isinstance(s, dict) and s.get("action")]
    return steps, [str(x) for x in data.get("cannot", [])], str(data.get("reply") or "").strip()


def studio_request(ed, words):
    """Chat requests for copying a style, snap to export and AI setup. True when one was handled."""
    low = words.lower()
    import hulma_globe
    preset = hulma_globe.named(low)
    if (preset or re.search(r"\bglobe\b|parang (bola|globo)|\b3d\b.*(animat|preset|galaw)|(animat|preset).*\b3d\b", low)
            ) and not re.search(r"\b(paa?no|how|bakit|why|wag|huwag|don'?t|remove|delete|tanggal\w*|alisin)\b", low):
        try:
            number = re.search(r"\bclip ?(\d+)", low)
            ed.log("Hulma: " + commands.run(ed, dict(action="globe", name=preset,
                                                     target=f"clip {number[1]}" if number else "selected")))
        except ValueError as problem:
            ed.log(f"Hulma: {problem}")
        return True
    link = re.search(r"https?://\S+", words)
    if link and re.search(r"style|estilo|kopya|kopyahin|gaya|copy", low):
        import hulma_copystyle
        hulma_copystyle.ask(ed, link.group(0).rstrip(".,)"))
    elif re.search(r"\b(kopyahin|gayahin|copy)\b.*\b(style|estilo)\b", low):
        import hulma_copystyle
        hulma_copystyle.ask(ed)
    elif re.search(r"snap to export|snap.*export|export.*snap", low):
        if re.search(r"\b(off|patayin|huwag|stop)\b", low):
            ed.pro.snap.stop(); ed.log("Snap to export: naka-off.")
        else:
            ed.pro.snap.start()
    elif re.search(r"\bai setup\b|api key", low):
        import hulma_aisetup
        hulma_aisetup.Dialog(ed).exec()
    else:
        return False
    return True


class Assistant(QObject):
    answered = Signal(str, str, str)          # request, reply, error

    def __init__(self, ed):
        super().__init__(ed)
        self.ed, self.queue, self.waiting = ed, [], False
        self.done = self.failed = 0
        self.running = False
        self.history = []                     # recent turns, kept only while Hulma is open
        self.answered.connect(self.review)
        self.timer = QTimer(self); self.timer.timeout.connect(self.next)
        ed.ask.returnPressed.disconnect()
        ed.ask.returnPressed.connect(self.send)
        ed.ask.setPlaceholderText("Say what you want done, then press Enter")

    def send(self):
        ed, words = self.ed, self.ed.ask.text().strip()
        if not words or ed.busy() or self.waiting or self.queue:
            return
        ed.ask.clear()
        ed.log(f"You: {words}")
        if studio_request(ed, words):
            return
        if ed.clips and wants_full_edit(words):
            return self.full_edit(words)
        steps = commands.read(ed, words)          # plain commands run at once, without the AI model
        if steps:
            return self.start(steps)
        found = media_items(ed)
        asked = media_request(words, [(name, x[2]) for name, x in found.items()])
        if asked:
            action, name = asked
            if not name:
                return ed.log("Hulma: Which picture? Say its file name, for example: make t5.jpg the background.")
            return self.start([dict(action=action if action == "background" else "add_media", name=name)])
        self.waiting = True
        stop = Job()

        def cancel():
            stop.set()
            self.waiting = False
            ed.log("Cancelled.")
        order = chat_order()
        ed.tasks.start("chat", f"{order[0]} is thinking", None, cancel)

        past = self.history[-12:]
        system = SYSTEM + "\nAll filter names: " + ", ".join(hulma_style.LOOKS) + timeline(ed)      # read on the UI thread

        def work():
            try:
                reply, _, failed = chat(words, system, past, order)
                if failed:                      # kept out of the conversation; the console shows why
                    print("Hulma chat used a backup AI:", "; ".join(failed))
                stop.post(self.answered.emit, words, reply, "")
            except Exception as error:
                stop.post(self.answered.emit, words, "", str(error))
        stop.start(work)

    def full_edit(self, words):
        ed = self.ed
        # keep the video's shape unless a vertical video was asked for
        preset = "Reels / TikTok" if re.search(r"reels|tiktok|vertical|9:16", words.lower()) else "Vlog"
        plan = (f"Pro Edit ({preset}): cuts, color filter, slow zoom keyframes, transitions, captions, "
                "opening title, and music from the music folder.")
        if QMessageBox.question(ed, "Here is the plan", plan + "\n\nContinue?") != QMessageBox.Yes:
            return ed.log("Cancelled.")
        ed.log("Hulma: Okay, editing your video now. Press Ctrl+Z if you don't like it.")
        ed.pro.run(preset)

    def review(self, words, reply, error):
        ed = self.ed
        self.waiting = False
        ed.tasks.finish("chat", not error)
        try:
            if error:
                raise ValueError(error)
            if "{" in reply:
                steps, cannot, answer = parse(reply)
            else:                       # the model answered in plain text
                steps, cannot, answer = [], [], reply.strip()
        except (ValueError, AttributeError, TypeError) as problem:
            return ed.log(f"Hulma: I didn't understand that or no AI could answer ({problem}). "
                          "Nothing changed. Try something direct, e.g. “remove captions” or “lower the volume”.")
        self.history = (self.history + [{"role": "user", "content": words},
                                        {"role": "assistant", "content": reply}])[-12:]
        if answer and not steps:          # with steps, only what really happened is reported
            ed.log(f"Hulma: {answer}")
        for item in cannot:
            ed.log(f"Hulma: I can't do this yet: {item}")
        if not steps:
            if not answer and not cannot:
                ed.log("Nothing in that request can be done.")
            return
        plan = "\n".join(f"{n}. {commands.describe(step)}" for n, step in enumerate(steps, 1))
        if QMessageBox.question(ed, "Here is the plan", plan + "\n\nContinue?") != QMessageBox.Yes:
            return ed.log("Cancelled. Nothing changed.")
        self.start(steps)

    def start(self, steps):
        self.queue, self.done, self.failed = list(steps), 0, 0
        self.next()
        if self.queue or self.ed.busy():
            self.timer.start(200)
        else:
            self.finish()

    def next(self):
        """Run one step each time the editor is free."""
        if self.running or self.ed.busy():
            return
        if not self.queue:
            if self.timer.isActive():
                self.timer.stop()
                self.finish()
            return
        step = self.queue.pop(0)
        self.running = True                   # a step that opens a window must finish before the next one
        try:
            said = commands.run(self.ed, step)
            self.done += 1
            self.ed.log(f"Hulma: ✓ {said}")
        except Exception as error:
            self.failed += 1
            self.ed.log(f"Hulma: ✗ Couldn't do {commands.describe(step)}: {error}")
        finally:
            self.running = False
        self.ed.timeline.fit(); self.ed.stage.refresh()

    def finish(self):
        if self.failed:
            self.ed.log(f"{self.done} nagawa, {self.failed} not done." + (" Ctrl+Z to undo." if self.done else ""))
        elif self.done:
            self.ed.log("Done. Ctrl+Z to undo.")
        self.done = self.failed = 0
