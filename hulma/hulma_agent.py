"""Chat-style AI editing: several requests in one message, run one after another, with saved workflows.
With GEMINI_API_KEY or GROQ_API_KEY set, AI reads the message (the other one is the backup); without, keywords."""
import json, os, re, threading, urllib.request
from hulma_jobs import Job
from PySide6.QtCore import QObject, QTimer, QSettings, Signal
from PySide6.QtWidgets import QMessageBox
import hulma_ai_schema as ai_schema
import hulma_ai_runtime as ai_runtime
import hulma_ai_memory as ai_memory
import hulma_extras as extras
import hulma_style

RUN = {"auto": "auto edit", "silence": "remove silence", "color": "color", "voice": "audio", "stabilize": "stab",
       "vertical": "vertical", "landscape": "landscape"}
WORDS = (("shorts", "shorts"), ("smartcut", "smart cut|transcript|uhm|filler|maling take|inulit"), ("captions", "caption|subtitle"), ("pro", "pro edit|professional|propesyonal|pagandahin"), ("silence", "silence|tahimik|patlang"), ("vertical", "vertical|tiktok|reels|9:16"), ("landscape", "landscape|16:9"),
         ("voice", "voice|boses"), ("stabilize", "stab|alog"), ("fade", "fade"), ("mute", "mute|walang tunog"),
         ("transition", "transition|dissolve"), ("color", "color|kulay"), ("auto", "auto|edit|ayusin"))


def parse(text):
    steps = []
    title = re.search(r"(?:title|pamagat)\s*[:\"“]\s*([^\"”]+)", text, re.I)
    if title:
        steps.append({"do": "title", "value": title.group(1).strip()})
        text = text[:title.start()] + text[title.end():]
    for part in re.split(r",|\btapos\b|\bthen\b|\band\b|\bat saka\b|\bsaka\b", text.lower()):
        seconds = re.search(r"(\d+)\s*(?:s\b|sec|segundo)", part)
        look = next((n for n in hulma_style.LOOKS if n.lower() in part), None)
        template = next((n for n in ("viral talk", "kard pop", "neon gabi", "dyaryo", "sine", "malinis")
                         if "template" in part and re.search(rf"\b{n}\b", part)), None)
        if template:
            steps.append({"do": "pro", "value": template.title()})
        elif seconds:
            steps.append({"do": "highlights", "value": int(seconds.group(1))})
        elif look:
            steps.append({"do": "filter", "value": look})
        else:
            steps += [{"do": do} for do, keys in WORDS if re.search(keys, part)][:1]
    return steps


# free services first, tried in this order; a key that is not set is skipped
FREE = (("Gemini", "GEMINI_API_KEY", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
         "gemini-3.5-flash-lite"),
        ("Groq", "GROQ_API_KEY", "https://api.groq.com/openai/v1/chat/completions", "openai/gpt-oss-20b"))


def custom_models():
    """Models added in AI Setup: [{"name", "url", "model", "variable"}]."""
    try:
        return json.loads(QSettings("Hulma", "Editor").value("ai/custom", "[]"))
    except (TypeError, ValueError):
        return []


def hidden_models():
    """Built-in models the person deleted in AI Setup."""
    return [x for x in str(QSettings("Hulma", "Editor").value("ai/hidden", "")).split(",") if x]


def services():
    added = [(m["name"], m["variable"], m["url"], m["model"]) for m in custom_models()]
    return [x for x in (*FREE, ("Claude", "ANTHROPIC_API_KEY", "https://api.anthropic.com/v1/messages",
                                "claude-sonnet-5-6"), *added)
            if os.environ.get(x[1]) and x[0] not in hidden_models()]


def ask(text, service, system=None):
    name, variable, url, model = service
    system = system or ("Turn a video editing request (English or Tagalog) into a JSON array of steps, nothing else. Each step is "
              '{"do": name, "value": optional}. Names: ' + ", ".join([*RUN, "fade", "mute", "captions", "pro", "smartcut", "shorts"]) +
              "; highlights (value: seconds); title (value: the text); transition (value: one of "
              + ", ".join(n for n, _ in extras.TRANSITIONS) + "); filter (value: one of " + ", ".join(hulma_style.LOOKS) +
              "). Leave out anything these cannot do. Return [] if nothing fits.")
    key, user = os.environ[variable], [{"role": "user", "content": text}]
    headers = {"content-type": "application/json", "user-agent": "Hulma/1.0"}
    if name == "Claude":
        body = dict(model=model, max_tokens=2000, system=system, messages=user)
        headers.update({"x-api-key": key, "anthropic-version": "2023-06-01"})
    else:
        body = dict(model=model, messages=[{"role": "system", "content": system}, *user])
        headers["authorization"] = f"Bearer {key}"
    with urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode(), headers), timeout=30) as reply:
        data = json.load(reply)
    out = ("".join(b.get("text", "") for b in data["content"]) if name == "Claude"
           else data["choices"][0]["message"]["content"])
    return json.loads(out[out.index("["):out.rindex("]") + 1])


def plan(text, context=""):
    """Build a validated plan, preferring configured cloud AI then local Ollama."""
    failed = []
    for service in services():
        try:
            request = text + ("\n\nCurrent project context (JSON):\n" + context if context else "")
            steps = ai_schema.validate_plan(ask(request, service))
            return steps, f"Binasa ni {service[0]}."
        except Exception as error:
            failed.append(f"{service[0]}: {error}")
    try:
        request = text + ("\n\nCurrent project context (JSON):\n" + context if context else "")
        response, provider = ai_runtime.ollama_chat(
            request, ai_runtime_system_prompt(),
        )
        from hulma_ai_director import _extract_json
        steps = ai_schema.validate_plan(_extract_json(response))
        return steps, f"Read by {provider}."
    except Exception as error:
        failed.append(f"Local AI: {error}")
    fallback = ai_schema.validate_plan(parse(text))
    note = "AI providers unavailable; using keyword fallback. " + " | ".join(failed)
    return fallback, note


def ai_runtime_system_prompt():
    from hulma_ai_director import SYSTEM_PROMPT
    return SYSTEM_PROMPT


class Agent(QObject):
    planned = Signal(str, object, str)

    def __init__(self, ed):
        super().__init__(ed)
        self.ed, self.queue, self.last, self.waiting = ed, [], [], False
        self.history = []  # short, in-memory conversational context; never stored in the .hulma file
        self.store = QSettings("Hulma", "Editor")
        ed.ask.returnPressed.disconnect()
        ed.ask.returnPressed.connect(self.send)
        ed.ask.setPlaceholderText("Chat with Hulma: “Make the opening calmer, then add captions”")
        self.planned.connect(self.start)
        self.timer = QTimer(self); self.timer.timeout.connect(self.next)
        ed.stop_button.clicked.connect(self.queue.clear)

    def send(self):
        ed, text = self.ed, self.ed.ask.text().strip()
        if not text or ed.busy() or self.queue or self.waiting:
            return
        ed.ask.clear(); ed.log(f"You: {text}")
        saved = re.match(r"(save workflow|run)\s+(.+)", text, re.I)
        if saved:
            slot = "workflow/" + saved.group(2).lower().replace("/", "-")
            if saved.group(1).lower() != "run":
                if not self.last:
                    return ed.log("There is no request to save yet.")
                self.store.setValue(slot, json.dumps(self.last))
                return ed.log(f"Workflow saved: {saved.group(2)}")
            steps = self.store.value(slot)
            return self.start(text, json.loads(steps), "") if steps else ed.log("No workflow with that name.")
        self.waiting = True
        ed.log("Preparing AI editing plan…")
        # Capture a compact, path-free snapshot on the UI thread before background work.
        project_context = ai_memory.prompt_context(ed) if ed.clips else "{}"
        conversation = self.history[-8:]
        context = ("Project context (path-free JSON):\n" + project_context +
                   "\nRecent conversation (newest last):\n" +
                   json.dumps(conversation, ensure_ascii=False))
        self.history.append({"role":"user","content":text})

        stop = Job()

        def cancel():
            stop.set()
            self.waiting = False
            ed.log("Cancelled.")
        ed.tasks.start("chat", "Ollama is thinking", None, cancel)

        def work():
            steps, note = plan(text, context)
            stop.post(self.planned.emit, text, steps, note)
        stop.start(work)

    def start(self, text, steps, note):
        self.waiting = False
        self.ed.tasks.finish("chat")
        if note:
            self.ed.log(note)
        try:
            steps = ai_schema.validate_plan(steps)
        except ai_schema.PlanError as error:
            return self.ed.log(f"AI plan rejected: {error}")
        if not steps:
            return self.ed.log("No supported edit for this request yet. Try: auto edit, 30s highlights, remove silence, vertical, fade, mute, title: Hello.")
        # Human approval is required before any model-generated edit touches the timeline.
        summary = "\n".join(f"{i + 1}. {step['do']}" + (f" — {step['value']}" if "value" in step else "")
                              for i, step in enumerate(steps))
        answer = QMessageBox.question(
            self.ed, "Review AI Editing Plan",
            "Hulma prepared this editing plan:\n\n" + summary +
            "\n\nApply these changes to the current project?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            self.ed.crew.extras = None
            self.ed.log("AI plan cancelled. Your timeline was not changed.")
            return
        self.queue[:] = steps; self.last = list(steps)
        self.history.append({"role":"assistant","content":"Proposed: " + summary})
        self.history = self.history[-12:]
        self.timer.start(200)

    def next(self):
        ed = self.ed
        if ed.busy():
            return
        if not self.queue:
            return self.timer.stop()
        step = self.queue.pop(0)
        do, value = step.get("do"), step.get("value")
        if do in ("vertical", "landscape"):
            return self.old(RUN[do])
        if not ed.clips:
            self.queue.clear()
            return ed.log("Import a video first.")
        if do in RUN:
            return self.old(RUN[do])
        if do == "highlights":
            return ed.auto_edit("Highlights", int(value))
        if do == "edit":
            return ed.auto_edit(value)
        if do == "shorts":
            return ed.shorts.run()
        if do == "smartcut":
            return ed.smart.run()
        if do == "hook":
            return ed.pro.hook()
        if do == "captions":
            return ed.extra.caption()
        if do == "pro":
            self.queue.clear(); self.timer.stop()
            return ed.pro.run(value)
        ed.remember()
        if do == "look":
            ed.pro.look(value)
        elif do == "smooth":
            for prev, c in zip(ed.clips, ed.clips[1:]):
                if prev["path"] != c["path"]:
                    c["trans"] = value
        elif do == "title":
            ed.clips[0]["text"] = str(value)
        elif do == "fade":
            ed.clips[0]["fadein"], ed.clips[-1]["fadeout"] = .5, .8
        elif do == "mute":
            for c in ed.clips:
                c["mute"] = True
        elif do == "transition":
            kind = dict(extras.TRANSITIONS).get(value, "fade")
            for c in ed.clips[1:]:
                c["trans"] = kind
        elif do == "filter" and value in hulma_style.LOOKS:
            for n in range(len(ed.clips)):
                ed.select(n); ed.style_tools.look(value)
        ed.sync_inspector(); ed.stage.refresh(); ed.timeline.update()
        ed.log(f"Done: {do} {value or ''}")

    def old(self, words):
        self.ed.ask.setText(words)
        self.ed.command()
