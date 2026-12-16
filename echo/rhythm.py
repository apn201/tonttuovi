# Fake password check: does what was said have the rhythm of "Elf sent me"?
# Three beats, roughly a second. It does not know the words. The STT slice
# replaces the verdict, the start/end-of-speech part stays.
#
# Pure logic on 10 ms loudness values (RMS), so tools/rhythm_test.py can run the
# same file on the PC.

import array
import config as C


def count_beats(env, n, depth, min_part):
    """Syllables in env[0:n]: loud humps separated by a dip to depth * the hump.
    Works on a running average over SMOOTH blocks: a vowel heard through the air
    wobbles, and each wobble is not a beat."""
    w = C.SMOOTH
    top = acc = 0.0
    for i in range(n):
        acc += env[i] - (env[i - w] if i >= w else 0.0)
        if acc > top:
            top = acc
    if top <= 0:
        return 0
    floor = top * min_part
    beats = 0
    rising = True
    ref = acc = 0.0
    for i in range(n):
        acc += env[i] - (env[i - w] if i >= w else 0.0)
        if rising:
            if acc > ref:
                ref = acc
            elif ref >= floor and acc < ref * depth:
                beats += 1
                rising = False
                ref = acc
        else:
            if acc < ref:
                ref = acc
            elif acc >= floor and acc * depth > ref:
                rising = True
                ref = acc
    if rising and ref >= floor:
        beats += 1
    return beats


class Rhythm:
    """feed() one loudness value per 10 ms. Returns None while listening, then
    'ok', 'no' or 'silence' once. beats / dur_ms tell why."""

    def __init__(self):
        self.env = array.array("f", [0.0] * (C.LISTEN_MAX_MS // C.BLOCK_MS))
        self.floor = C.FLOOR_START
        self.reset()

    def reset(self):
        self.n = 0            # blocks since speech start
        self.last_loud = 0    # index of the last loud block
        self.loud_run = 0
        self.waited = 0
        self.speaking = False
        self.beats = 0
        self.dur_ms = 0
        self.peak = 0.0
        self._a = self._b = 0.0

    def feed(self, level):
        # 3-block average: single clicks do not count as beats
        s = (level + self._a + self._b) / 3
        self._b = self._a
        self._a = level
        start = max(C.LEVEL_MIN, self.floor * C.START_RATIO)

        if not self.speaking:
            self.waited += 1
            if s > start:
                self.env[self.loud_run] = s
                self.loud_run += 1
                if self.loud_run >= C.START_BLOCKS:
                    self.speaking = True
                    self.n = self.loud_run
                    self.last_loud = self.n - 1
                return None
            self.loud_run = 0
            # The floor follows the room down at once, up slowly.
            self.floor += (s - self.floor) * (0.2 if s < self.floor else 0.02)
            if self.waited * C.BLOCK_MS >= C.NO_SPEECH_MS:
                return "silence"
            return None

        self.env[self.n] = s
        if s > start * C.END_PART:
            self.last_loud = self.n
        self.n += 1
        quiet = (self.n - 1 - self.last_loud) * C.BLOCK_MS
        if quiet >= C.HANG_MS or self.n >= len(self.env):
            return self._verdict()
        return None

    def _verdict(self):
        n = self.last_loud + 1
        self.dur_ms = n * C.BLOCK_MS
        self.peak = max(self.env[i] for i in range(n))
        self.beats = count_beats(self.env, n, C.DIP_DEPTH, C.BEAT_MIN_PART)
        ok = (C.DUR_MIN_MS <= self.dur_ms <= C.DUR_MAX_MS
              and C.BEATS_MIN <= self.beats <= C.BEATS_MAX)
        return "ok" if ok else "no"
