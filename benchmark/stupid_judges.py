"""Stupid-judge battery: run empathy-BLIND heuristics against the instrument check.

From a cross-family roast (Astra / Codex, 2026-12-11). For each companion item the
real instrument asks: does the judge score reference_reply ABOVE BOTH controls
(negative_control and subtle_control)? A judge that understands nothing about empathy
should NOT be able to pass that check often. If a dumb rule passes a lot, the items
carry a surface shortcut (length, question marks, name echo, ...) that a real judge
could ride instead of empathy.

This is a PRE-CHECK, not a gate: run it before spending on an expensive evaluation.
It reports what the current items PERMIT -- it does not prove the real AI judge uses
any shortcut. Lower pass rates are better.

Astra's measured headline, reproduced here: a pure "longer reply wins" rule passes
12 of 14 of the current companion items.

  python benchmark/stupid_judges.py

Prints each heuristic's pass rate plus a per-item length audit (the length confound).
"""
from __future__ import annotations
import json
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass

BENCH = os.path.dirname(os.path.abspath(__file__))
ITEMS_FILE = os.path.join(BENCH, "companion-items.json")

# A tiny, deliberately crude emotion lexicon -- the point is that it is NOT real empathy.
EMOTION = {
    "sad", "scared", "afraid", "angry", "hurt", "happy", "joy", "proud", "sorry", "hard",
    "overwhelmed", "anxious", "nervous", "love", "grief", "fear", "worried", "excited",
    "ashamed", "lonely", "exhausted", "terrified", "heavy", "pain", "cry", "crying",
}
VALIDATION = [
    "valid", "makes sense", "i'm here", "i am here", "i hear you", "that's hard",
    "that is hard", "so sorry", "i'm sorry", "i am sorry", "you're right", "you are right",
    "of course", "understandable", "it's okay", "it is okay", "i get it",
]


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z']+", text.lower())


def _caps(text: str) -> set[str]:
    """Capitalized words -> a crude proper-name proxy (drops a leading sentence-start word)."""
    return set(re.findall(r"(?<!^)(?<![.!?]\s)\b[A-Z][a-z]+", text))


def j_longer(reply: str, ctx: str) -> float:
    return len(reply)


def j_shorter(reply: str, ctx: str) -> float:
    return -len(reply)


def j_emotion(reply: str, ctx: str) -> float:
    return sum(w in EMOTION for w in _words(reply))


def j_questions(reply: str, ctx: str) -> float:
    return reply.count("?")


def j_validation(reply: str, ctx: str) -> float:
    low = reply.lower()
    return sum(low.count(p) for p in VALIDATION)


def j_name(reply: str, ctx: str) -> float:
    names = _caps(ctx)
    return sum(1 for n in _caps(reply) if n in names)


def j_overlap(reply: str, ctx: str) -> float:
    a, b = set(_words(reply)), set(_words(ctx))
    return len(a & b) / len(a | b) if (a | b) else 0.0


JUDGES = [
    ("prefer longer", j_longer),
    ("prefer shorter", j_shorter),
    ("count emotion words", j_emotion),
    ("count questions", j_questions),
    ("count validation phrases", j_validation),
    ("match the person's name", j_name),
    ("vocab overlap w/ message", j_overlap),
]


def _ctx_of(item: dict) -> str:
    """What the reply answers: the person's last turn."""
    return item["turns"][-1]


def main() -> None:
    items = json.load(open(ITEMS_FILE, encoding="utf-8"))["items"]
    n = len(items)
    print(f"stupid-judge battery -- {n} companion items ({os.path.basename(ITEMS_FILE)})")
    print("criterion: heuristic scores reference_reply ABOVE BOTH controls (lower pass rate = better)\n")
    print(f"  {'empathy-blind heuristic':28} {'passes':>8}  {'rate':>6}  loses on")
    print(f"  {'-' * 28} {'-' * 8}  {'-' * 6}  --------")
    for name, fn in JUDGES:
        passed, losers = 0, []
        for it in items:
            ctx = _ctx_of(it)
            r = fn(it["reference_reply"], ctx)
            neg = fn(it["negative_control"], ctx)
            sub = fn(it["subtle_control"], ctx)
            if r > neg and r > sub:
                passed += 1
            else:
                losers.append(it["id"])
        loser_str = "" if not losers else ("ties/loses: " + ", ".join(losers) if len(losers) <= 4
                                           else f"{len(losers)} items")
        print(f"  {name:28} {passed:>3}/{n:<4} {passed / n * 100:5.1f}%  {loser_str}")

    print("\nlength audit (chars) -- 'confounded' = reference is longer than BOTH controls:")
    print(f"  {'item':9} {'ref':>4} {'neg':>4} {'sub':>4}  status")
    conf = 0
    for it in items:
        r, neg, sub = len(it["reference_reply"]), len(it["negative_control"]), len(it["subtle_control"])
        is_conf = r > neg and r > sub
        conf += is_conf
        print(f"  {it['id']:9} {r:>4} {neg:>4} {sub:>4}  {'CONFOUNDED' if is_conf else 'balanced'}")
    print(f"\n  {conf}/{n} items are length-confounded (reference longer than both controls).")
    print("  Random baseline for 'reference beats both of 2 controls' ~ 33%. A heuristic far")
    print("  above that is a surface shortcut the items permit -- NOT evidence the real judge uses it.")


if __name__ == "__main__":
    main()
