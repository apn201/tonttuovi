"""faster-whisper engine, for the PC (spec 7.2)."""
from .base import Engine, pcm_to_float, resample


class WhisperEngine(Engine):
    name = "whisper"

    def __init__(self, model="small", device="auto", compute_type="int8",
                 language="en", initial_prompt="Ken sent me.", **_):
        from faster_whisper import WhisperModel
        self._make = lambda dev: WhisperModel(model, device=dev, compute_type=compute_type)
        self.model = self._make(device)
        self.device = device
        self.language = language
        self.initial_prompt = initial_prompt
        self.model_name = model
        # Warm up: the first transcription is ~3x slower. Pay it at startup, not at the door.
        import numpy as np
        try:
            self.transcribe(np.zeros(8000, dtype="<i2").tobytes(), 8000)
        except Exception as e:
            print("whisper: warm-up failed:", e)

    def transcribe(self, pcm, rate):
        audio = resample(pcm_to_float(pcm), rate, 16000)
        try:
            return self._run(audio)
        except RuntimeError as e:
            # "auto" picked CUDA but cuBLAS/cuDNN are missing: fall back to CPU once.
            if self.device == "cpu":
                raise
            print("whisper: GPU failed (%s), falling back to CPU" % e)
            self.device = "cpu"
            self.model = self._make("cpu")
            return self._run(audio)

    def _run(self, audio):
        segments, _ = self.model.transcribe(
            audio,
            language=self.language,
            initial_prompt=self.initial_prompt,
            beam_size=1,
            vad_filter=False,  # the Echo already cut it
            condition_on_previous_text=False,
        )
        return " ".join(s.text.strip() for s in segments).strip()
