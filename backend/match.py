"""Normalise a transcript and fuzzy-match it against the password list (spec 7.3)."""
import re

from rapidfuzz import fuzz

_PUNCT = re.compile(r"[^\w\s']+")
_SPACES = re.compile(r"\s+")


def normalise(text):
    t = (text or "").lower().replace("’", "'")
    t = _PUNCT.sub(" ", t)
    t = t.replace("'", "")
    return _SPACES.sub(" ", t).strip()


class Matcher:
    def __init__(self, passwords, variants=(), threshold=75):
        self.passwords = [normalise(p) for p in passwords if normalise(p)]
        self.variants = {normalise(v) for v in variants if normalise(v)}
        self.threshold = threshold

    def score(self, text):
        """0-100. 100 for an exact password or a known variant."""
        t = normalise(text)
        if not t:
            return 0
        if t in self.variants or t in self.passwords:
            return 100
        best = 0.0
        for p in self.passwords:
            s = fuzz.ratio(t, p)
            # partial_ratio only when the utterance is longer than the password,
            # so "um ken sent me please" scores high but "ken" or "send me"
            # (a fragment of the password) does not.
            if len(t) > len(p):
                s = max(s, fuzz.partial_ratio(p, t))
            # Whole-word check: the first word of the password ("ken") is what
            # separates it from "santa sent me". Penalise if no word of the
            # utterance is close to it.
            first = p.split()[0]
            words = t.split()
            if words and max(fuzz.ratio(first, w) for w in words) < 60:
                s = min(s, self.threshold - 1)
            best = max(best, s)
        # Variants count only as exact hits (spec 7.3): fuzzy variants let
        # "santa sent me" in through "can sent me".
        return int(round(best))

    def check(self, text):
        s = self.score(text)
        return s >= self.threshold, s
