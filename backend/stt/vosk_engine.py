"""Vosk engine with a closed grammar, for the Pi 3 (spec 7.2).
It can only say one of the passwords (or variants) or [unk]."""
import json

from .base import Engine


class VoskEngine(Engine):
    name = "vosk"

    def __init__(self, model_path="models/vosk-model-small-en-us-0.15", grammar=(), **_):
        from vosk import Model, SetLogLevel
        SetLogLevel(-1)
        self.model = Model(model_path)
        words = sorted({g.lower() for g in grammar if g.strip()})
        self.grammar = json.dumps(words + ["[unk]"])

    def transcribe(self, pcm, rate):
        from vosk import KaldiRecognizer
        rec = KaldiRecognizer(self.model, rate, self.grammar)
        step = rate  # feed in 0.5 s chunks
        for i in range(0, len(pcm), step):
            rec.AcceptWaveform(pcm[i:i + step])
        text = json.loads(rec.FinalResult()).get("text", "")
        return text.replace("[unk]", "").strip()
