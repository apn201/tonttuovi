"""py -m pytest backend/tests   (or: py backend/tests/test_match.py)"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from match import Matcher, normalise  # noqa: E402

PASSWORDS = ["ken sent me"]
VARIANTS = ["can sent me", "ken send me", "kent sent me", "can't end me", "ken cent me", "kensentme"]
M = Matcher(PASSWORDS, VARIANTS, 75)

ACCEPT = [
    "Ken sent me.",
    "ken sent me",
    "KEN SENT ME!",
    "Ken, sent me",
    "um ken sent me",
    "ken sent me please",
    "Ken sent me. Ken sent me.",
    "can sent me",
    "ken send me",
    "Kent sent me",
    "Can't end me.",
    "ken cent me",
    "kensentme",
    "Ken's sent me",
    "ken sends me",
]

REJECT = [
    "santa sent me",
    "Santa sent me.",
    "ken",
    "Ken.",
    "open the door",
    "send me",
    "sent me",
    "let me in",
    "hello",
    "mitä",
    "who sent you",
    "nobody sent me",
    "my mom sent me",
    "",
    "   ",
    ".",
    "[unk]",
    "uh",
    "mm mm mm",
    "ssss",
    "thank you",
    "the cat sat on the mat",
]


def test_normalise():
    assert normalise("  Ken,  SENT me!! ") == "ken sent me"
    assert normalise("Can’t end me.") == "cant end me"
    assert normalise(None) == ""


def test_accept():
    bad = [(t, M.score(t)) for t in ACCEPT if not M.check(t)[0]]
    assert not bad, bad


def test_reject():
    bad = [(t, M.score(t)) for t in REJECT if M.check(t)[0]]
    assert not bad, bad


def test_variants_exact():
    for v in VARIANTS:
        assert M.score(v) == 100, v


def test_empty_scores_zero():
    assert M.score("") == 0
    assert M.score("!!!") == 0


if __name__ == "__main__":
    for t in ACCEPT + REJECT:
        ok, s = M.check(t)
        want = t in ACCEPT
        print(f"{'ok ' if ok == want else 'BAD'} {s:3d} {'accept' if ok else 'reject'}  {t!r}")
    test_normalise()
    test_accept()
    test_reject()
    test_variants_exact()
    test_empty_scores_zero()
    print("all match tests passed")
