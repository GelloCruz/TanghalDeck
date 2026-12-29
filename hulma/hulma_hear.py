"""Speech to words with exact times. Groq's Whisper large-v3 when GROQ_API_KEY is set, else on this PC."""
import io, json, os, urllib.request, uuid
import hulma_engine as engine

LANGUAGE = "tl"                 # "tl" also handles Taglish; "" lets the model guess
_model = None


def groq(path, prompt, language=LANGUAGE):
    edge = uuid.uuid4().hex
    fields = [("model", "whisper-large-v3"), ("response_format", "verbose_json"), ("temperature", "0"),
              ("timestamp_granularities[]", "word")]
    fields += [("language", language)] * bool(language) + [("prompt", prompt)] * bool(prompt)
    body = io.BytesIO()
    for name, value in fields:
        body.write(f'--{edge}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
    body.write(f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="a.mp3"\r\n\r\n'.encode())
    with open(path, "rb") as f:
        body.write(f.read())
    body.write(f"\r\n--{edge}--\r\n".encode())
    request = urllib.request.Request("https://api.groq.com/openai/v1/audio/transcriptions", body.getvalue(), {
        "authorization": f"Bearer {os.environ['GROQ_API_KEY']}", "user-agent": "Hulma/1.0",
        "content-type": f"multipart/form-data; boundary={edge}"})
    with urllib.request.urlopen(request, timeout=120) as reply:
        return [(w["start"], w["end"], w["word"].strip()) for w in json.load(reply).get("words", [])]


def local(path, prompt, language=LANGUAGE, vad=True):
    global _model
    from faster_whisper import WhisperModel
    _model = _model or WhisperModel("large-v3-turbo", device="cpu", compute_type="int8")
    heard = _model.transcribe(engine.samples(path), language=language or None, word_timestamps=True, vad_filter=vad,
                              condition_on_previous_text=False, initial_prompt=prompt or None)[0]
    return [(w.start, w.end, w.word.strip()) for s in heard for w in s.words]


def words(source, a, b, folder, prompt="", language=LANGUAGE, vad=True):
    """[(start, end, word)] counted from a, in the source file's seconds."""
    out, at = [], a
    while at < b - .05:
        length = min(600.0, b - at)                     # pieces small enough to upload
        online = bool(os.environ.get("GROQ_API_KEY"))
        path = os.path.join(folder, "speech.mp3" if online else "speech.wav")
        if engine.ffmpeg("-ss", str(at), "-t", str(length), "-i", source, "-vn", "-ac", "1", "-ar", "16000", path).returncode:
            raise RuntimeError("Could not read the audio.")
        found = None
        if online:
            try:
                found = groq(path, prompt, language)
            except Exception:
                wav = os.path.join(folder, "speech.wav")
                engine.ffmpeg("-i", path, wav)
                path = wav
        if found is None:
            found = local(path, prompt, language, vad)
        out += [(at - a + s, at - a + min(e, length), w) for s, e, w in found if w and s < length]
        at += length
    return out
