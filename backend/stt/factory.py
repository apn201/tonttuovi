def make_engine(cfg, match_cfg):
    kind = cfg.get("engine", "whisper")
    opts = dict(cfg.get(kind, {}))
    if kind == "whisper":
        from .whisper_engine import WhisperEngine
        return WhisperEngine(**opts)
    if kind == "vosk":
        from .vosk_engine import VoskEngine
        grammar = list(match_cfg.get("passwords", [])) + [
            v for v in match_cfg.get("variants", []) if " " in v]
        return VoskEngine(grammar=grammar, **opts)
    if kind == "fake":
        from .base import FakeEngine
        return FakeEngine(**opts)
    raise ValueError(f"unknown engine {kind!r}")
