"""Built-in presets, styled auto captions and one-click Pro Edit."""
import os
import random
from PySide6.QtWidgets import QComboBox, QLabel, QMessageBox
import hulma_agent as agent
import hulma_hear
import hulma_more
import hulma_engine as engine
import hulma_style
import hulma_text
import hulma_aisetup
import hulma_copystyle
import hulma_snap
import hulma_templates
import hulma_viral
from hulma_text import T

# more looks: (exposure, contrast, saturation, warmth)
hulma_style.LOOKS.update({
    "Malinis": (.02, 1.06, 1.06, 0), "Film warm": (0, 1.1, .92, .05), "Film cool": (0, 1.1, .92, -.05),
    "Moody": (-.05, 1.18, .82, -.01), "Bright food": (.05, 1.08, 1.25, .03), "Travel": (.02, 1.1, 1.22, .015),
    "Sunset": (.01, 1.06, 1.18, .1), "Faded": (.06, .86, .85, .015), "Noir": (-.03, 1.3, 0, 0), "Beach": (.05, 1.02, 1.15, -.025),
    "Fresh": (.04, 1.04, 1.18, -.015), "Crisp": (0, 1.25, 1.1, 0), "Dreamy": (.09, .84, 1.08, .025),
    "Autumn": (0, 1.1, 1.15, .11), "Winter": (.04, 1.05, .8, -.1), "Ocean": (0, 1.08, 1.2, -.11),
    "Sepia init": (.03, .95, .35, .14), "Silver": (.04, .95, 0, 0), "Matte black": (.07, .8, .9, 0),
    "Drama": (-.08, 1.35, 1.05, .01), "Pop color": (.01, 1.18, 1.65, 0), "Muted": (.01, .96, .65, 0),
    "Candle light": (-.04, 1.08, 1.05, .15), "Blue hour": (-.05, 1.08, .95, -.13), "Portrait": (.035, .98, 1.05, .035),
    "Church": (.06, 1.02, .98, .03), "Concert": (-.03, 1.22, 1.4, -.04), "Fiesta": (.025, 1.12, 1.45, .045),
    "Probinsya": (.02, 1.06, 1.2, .06), "Retro 90s": (.05, .92, 1.25, .05), "Horror": (-.1, 1.3, .45, -.06),
    "Snow white": (.13, .96, .9, -.02), "Coffee": (-.01, 1.05, .6, .1), "Neon city": (-.02, 1.2, 1.5, -.08),
    "Peach": (.06, .96, 1.05, .08), "Mint": (.05, .98, .95, -.06), "Golden": (.02, 1.1, 1.15, .13),
    "Ice": (.07, 1.1, .65, -.14), "Forest": (-.03, 1.14, 1.2, -.02), "Old photo": (.08, .82, .25, .12),
    "Hard B&&W": (0, 1.45, 0, 0), "Soft B&&W": (.07, .85, 0, 0), "Night club": (-.08, 1.22, 1.55, -.1),
    "Summer": (.05, 1.08, 1.3, .055), "Rainy day": (-.04, .94, .72, -.07), "Wedding soft": (.08, .92, .94, .03)})

hulma_style.LOOKS.update({"Clean bright": (0.04, 1.04, 1.08, 0.0), "Airy": (0.09, 0.92, 1.02, -0.01), "Sunny day": (0.05, 1.06, 1.22, 0.06), "Cloudy": (-0.02, 0.96, 0.85, -0.03), "Morning": (0.06, 0.98, 1.05, 0.04), "Noon": (0.02, 1.12, 1.15, 0.0), "Dusk light": (-0.04, 1.08, 1.08, 0.08), "Midnight blue": (-0.09, 1.15, 0.85, -0.14), "Honey": (0.03, 1.02, 1.12, 0.12), "Amber": (0.0, 1.1, 1.05, 0.16), "Rust": (-0.03, 1.16, 0.9, 0.13), "Terracotta": (0.01, 1.08, 1.0, 0.11), "Blush": (0.06, 0.95, 1.04, 0.06), "Lavender": (0.04, 0.98, 0.98, -0.05), "Sky": (0.06, 1.02, 1.1, -0.09), "Aqua": (0.02, 1.06, 1.18, -0.13), "Deep sea": (-0.07, 1.2, 1.1, -0.15), "Pine": (-0.06, 1.18, 0.95, -0.04), "Meadow": (0.03, 1.08, 1.35, 0.01), "Tropical": (0.03, 1.12, 1.5, 0.02), "Candy": (0.08, 1.0, 1.55, -0.01), "Vivid": (0.0, 1.16, 1.6, 0.0), "Ultra vivid": (0.0, 1.24, 1.85, 0.0), "Gentle": (0.03, 0.92, 0.9, 0.01), "Pale": (0.11, 0.82, 0.7, 0.0), "Ghost": (0.14, 0.78, 0.4, -0.03), "Ash": (-0.02, 1.05, 0.35, -0.02), "Steel": (0.0, 1.18, 0.45, -0.08), "Graphite": (-0.07, 1.25, 0.15, 0.0), "Newsprint": (0.05, 1.35, 0.0, 0.02), "Film noir soft": (-0.05, 1.15, 0.0, -0.01), "Silver screen": (0.08, 1.08, 0.0, 0.03), "Sepia deep": (-0.03, 1.05, 0.22, 0.18), "Antique": (0.06, 0.86, 0.45, 0.1), "Polaroid tone": (0.09, 0.88, 0.92, 0.05), "Kodak warm": (0.02, 1.08, 1.08, 0.07), "Fuji cool": (0.02, 1.08, 1.08, -0.06), "Analog": (0.05, 0.9, 0.82, 0.03), "Washed film": (0.1, 0.8, 0.75, 0.02), "Bleach bypass": (0.02, 1.35, 0.55, 0.0), "Low key": (-0.12, 1.28, 0.9, 0.02), "High key": (0.14, 0.9, 0.95, 0.0), "Punchy": (0.0, 1.32, 1.28, 0.0), "Flat log": (0.05, 0.72, 0.8, 0.0), "Stage light": (-0.04, 1.28, 1.32, 0.05), "Candle warm": (-0.07, 1.12, 1.0, 0.2), "Moonlight": (-0.08, 1.05, 0.6, -0.18), "Fireplace": (-0.05, 1.2, 1.25, 0.19), "Frost": (0.1, 1.04, 0.75, -0.16), "Harvest": (0.02, 1.1, 1.2, 0.14)})

# more edit styles: silence gap, longest shot, punch-in zoom, colour, fade, target length
for name, v in {"Travel montage": (.5, 3.5, 1.12, 1.18, 1.08, .015, .4), "Podcast": (.6, 10, 1.15, 1, 1.02, .008, .2),
                "Product ad": (.3, 2.5, 1.18, 1.12, 1.1, 0, .2), "Documentary": (.9, 10, 1.06, .95, 1.06, .012, .8),
                "Gaming": (.3, 3, 1.22, 1.2, 1.1, -.01, .15)}.items():
    engine.STYLES[name] = dict(zip(("gap", "shot", "zoom", "sat", "contrast", "warmth", "fade"), v), target=0)

# Pro Edit takes its background music from this folder, beside the app.
MUSIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "music")


CAPTIONS = {
    "Bold viral": T("v", "", "Impact", "#ffffff", outline="#000000", width=12, scale=1.5, cy=.72, anim="pop"),
    "Yellow pop": T("y", "", "Impact", "#ffe135", outline="#111111", width=10, scale=1.4, cy=.75, anim="pop"),
    "Clean box": T("c", "", "Segoe UI", "#ffffff", bg="#000000", shadow="", scale=1.0, cy=.85),
    "Cinema": T("m", "", "Georgia", "#f4efe2", scale=.85, cy=.88),
    "Neon": T("n", "", "Bahnschrift", "#ffffff", glow="#21d4fd", scale=1.3, cy=.75, anim="pop"),
    "Cute": T("u", "", "Segoe Print", "#ffffff", outline="#d6336c", width=9, scale=1.2, cy=.78, anim="pop")}

hulma_text.CATEGORIES["Titles"] = [
    T(name, sample, font, color, outline=edge, bg=back, glow=glow, width=8, scale=1.7)
    for name, sample, font, color, edge, back, glow in (
        ("Big white", "DAY 1", "Impact", "#ffffff", "#000000", "", ""),
        ("Red banner", "BREAKING", "Impact", "#ffffff", "", "#d62828", ""),
        ("Elegant", "Our Story", "Georgia", "#f6e7c1", "", "", ""),
        ("Glow pink", "PARTY", "Bahnschrift", "#ffffff", "", "", "#ff4fa3"),
        ("Lime tag", "TIPS", "Segoe UI Black", "#111111", "", "#c6f432", ""),
        ("Blue outline", "TRAVEL", "Impact", "#ffffff", "#1d4ed8", "", ""))]

# Pro Edit: (edit style, look, caption style, transition between videos, aspect or None)
PRESETS = {
    "Reels / TikTok": ("TikTok / Reels", "Matingkad", "Bold viral", "zoomin", 1),
    "Vlog": ("Vlog", "Malinis", "Yellow pop", "fade", None),
    "Talking head": ("Talking head", "Malinis", "Clean box", "fade", None),
    "Cinematic film": ("Cinematic", "Film warm", "Cinema", "fadeblack", 0),
    "Wedding": ("Wedding", "Soft pastel", "Cinema", "fade", None),
    "Product ad": ("Product ad", "Travel", "Bold viral", "slideleft", None),
    "Christmas": ("Christmas party", "Pasko", "Cute", "circleclose", None)}


def short_lines(layer, words=4):
    """Professional captions are short: a few words at a time, timed by their length."""
    parts = layer["text"].split()
    groups = [" ".join(parts[i:i + words]) for i in range(0, len(parts), words)]
    total, at = sum(map(len, groups)) or 1, layer["start"]
    for g in groups:
        dur = layer["dur"] * len(g) / total
        yield dict(layer, text=g, start=at, dur=dur)
        at += dur


class Pro:
    def __init__(self, ed):
        self.ed, self.caption_style = ed, "Bold viral"
        ai = ed.auto_button.parentWidget().layout()
        self.box = QComboBox(); self.box.addItems([*PRESETS, *hulma_templates.TEMPLATES])
        self.viral = False
        hulma_aisetup.load()
        self.snap = hulma_snap.Snap(ed)
        ai.insertWidget(0, self.box)
        ai.insertWidget(1, ed.button("★  Pro Edit (cut, color, captions)", self.run, primary=True, edits=True))
        ai.insertWidget(2, ed.button("▦  Templates", self.pick_template, edits=True))
        ai.insertWidget(3, ed.button("🔗  Copy a style (link or file)", lambda *_: hulma_copystyle.ask(ed), edits=True))
        ai.insertWidget(4, self.snap.button)
        ai.insertWidget(5, ed.button("⚙  AI Setup (for hooks and badges)", lambda *_: hulma_aisetup.Dialog(ed).exec()))
        page = ed.layout_tools.stack.widget(4).layout()
        styles = QComboBox(); styles.addItems(list(CAPTIONS))
        styles.currentTextChanged.connect(lambda n: setattr(self, "caption_style", n))
        self.styles = styles
        language = QComboBox(); language.addItems(["Tagalog / Taglish", "English", "Auto"])
        language.currentIndexChanged.connect(lambda i: setattr(hulma_hear, "LANGUAGE", ("tl", "en", "")[i]))
        page.insertWidget(0, language)
        for i, w in enumerate((ed.button("Auto caption", ed.extra.caption, primary=True, edits=True),
                               QLabel("Caption style"), styles)):
            page.insertWidget(i, w)
        ed.extra.captioned.connect(self.restyle)          # runs after the captions are added

    def pick_template(self):
        ed = self.ed
        if ed.agent.queue or ed.busy():
            return
        name = hulma_templates.gallery(ed, ed.text_picture)
        if name:
            self.box.setCurrentText(name)
            self.run(name)

    def run(self, name=None):
        ed = self.ed
        if ed.agent.queue or ed.busy():
            return
        self.viral, ed.caption_words = False, 4
        chosen = name or self.box.currentText()
        if chosen in hulma_templates.TEMPLATES:
            if hulma_templates.switch(ed, chosen):          # already heard: only the style changes
                return
            ed.template = chosen
            return self.run_viral()
        if not ed.clips:
            return ed.log("Import a video first.")
        if ed.agent.queue or ed.busy():
            return
        style, look, caption, trans, aspect = PRESETS.get(name) or PRESETS[self.box.currentText()]
        look = self.fresh("look", [look, "Malinis", "Film warm", "Travel", "Cinematic", "Golden hour"])
        caption = self.fresh("caption", [caption, "Bold viral", "Yellow pop", "Clean box", "Neon"])
        trans = self.fresh("trans", [trans, "fade", "zoomin", "slideleft", "wipeleft", "circleclose"])
        self.styles.setCurrentText(caption)
        steps = [] if aspect is None else [{"do": "vertical" if aspect else "landscape"}]
        # the look, transitions and captions are clicked by the AI mice during the edit
        ed.crew.extras = dict(look=look, trans=trans, captions=True)
        steps += [{"do": "edit", "value": style}, {"do": "hook"}]
        ed.agent.start("pro", steps, "")

    def run_viral(self):
        """Cuts the main track in its own order, so what you say is never rearranged."""
        ed = self.ed
        if not ed.clips:                                  # videos waiting in Media: put them on the timeline
            found = [getattr(ed.library.item(i), "media", None) for i in range(ed.library.count())]
            videos = [m for m in found if m and m.get("audio") and not m.get("source")]
            if not videos:
                return QMessageBox.information(ed, ed.template, "Import a video with speech first.")
            ed.remember()
            ed.clips[:] = [engine.new_clip(m) for m in videos]
            ed.select(0)
        self.viral = True
        ed.caption_words = 1
        ed.aspect.setCurrentIndex(1)                      # 9:16
        ed.crew.extras = dict(captions=True)
        ed.music_style = hulma_viral.NAME
        ed.run_plan(engine.plan_auto_edit(ed.clips, hulma_viral.NAME))

    def fresh(self, kind, choices):
        """Never the same choice twice in a row."""
        self.used = getattr(self, "used", {})
        self.used[kind] = random.choice([c for c in choices if c != self.used.get(kind)])
        return self.used[kind]

    def music(self):
        """Put one of your songs under the video, unless it already has music."""
        ed = self.ed
        if any(s["kind"] == "music" for s in ed.sounds):
            return
        songs = [f for f in (os.listdir(MUSIC) if os.path.isdir(MUSIC) else [])
                 if f.lower().endswith((".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"))]
        if not songs:
            return ed.log(f"No background music added. Put songs in this folder: {MUSIC}")
        name = self.fresh("song", songs) if len(songs) > 1 else songs[0]
        path = os.path.join(MUSIC, name)
        full = hulma_more.file_length(path)
        if not full:
            return ed.log(f"Could not read the song: {name}")
        total = sum(map(engine.length, ed.clips))
        ed.remember()
        ed.sounds.append(hulma_more.sound("music", path, 0.0, max(.2, total) if total else full))
        ed.timeline.update()
        ed.log(f"Music: {name}")

    def hook(self):
        """An opening title written from what is actually said."""
        ed = self.ed
        self.music()
        said = " ".join(l["text"] for l in ed.layers if l.get("auto"))[:3000]
        if not said:
            return
        for service in agent.services():
            try:
                title = str(agent.ask(said, service, "Write one short, catchy opening title (at most 5 words, same "
                                      'language as the speaker). Reply only with a JSON array like ["title"].')[0])
                break
            except Exception:
                continue
        else:
            return
        design = self.fresh("title", hulma_text.CATEGORIES["Titles"])
        layer = hulma_text.values(dict(design, text=title, cy=.2), *ed.canvas)
        ed.layers.append(dict(layer, kind="text", path="", start=0.0, dur=2.5))
        ed.extra.sync(); ed.stage.refresh()
        ed.log(f"Hook: {title}")

    def look(self, name):
        """Lay the look on top of each shot's own correction instead of replacing it."""
        bright, contrast, sat, warmth = hulma_style.LOOKS[name]
        for c in self.ed.clips:
            c["bright"] += bright * .6; c["warmth"] += warmth * .6
            c["contrast"] *= 1 + (contrast - 1) * .5
            c["sat"] *= 1 + (sat - 1) * .5

    def restyle(self, found, error):
        ed = self.ed
        viral, self.viral = self.viral, False
        ed.caption_words = 4
        if error or not found:
            return
        if viral:
            style = hulma_text.values(hulma_viral.WORD, *ed.canvas)
            del style["text"]
            for layer in ed.layers:
                if layer.get("auto"):
                    layer.update(style)
            return hulma_viral.finish(ed)
        style = hulma_text.values(CAPTIONS[self.caption_style], *ed.canvas)   # places the words correctly
        del style["text"]
        ed.layers[:] = [new for l in ed.layers for new in
                        (short_lines(dict(l, **style)) if l.get("auto") else [l])]
        ed.extra.sync(); ed.stage.refresh(); ed.timeline.update()
