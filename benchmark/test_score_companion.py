"""Offline checks for companion mode: the item file's shape, and that the instrument check can say NO."""
import json
import os
import sys

BENCH = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BENCH)
import score_companion as SC  # noqa: E402

checks = []


def check(name, ok):
    checks.append((name, bool(ok)))
    print(("PASS " if ok else "FAIL ") + name)


items = SC.load_items()
check("14 items, unique ids", len(items) == 14)
check("every item has turns, negative_control, good_shape, and a judge_focus LIST (may be empty: KEY is always scored)",
      all(i["turns"] and i["negative_control"] and i["good_shape"] and isinstance(i["judge_focus"], list)
          for i in items.values()))
battery = {c["n"] for c in json.load(open(os.path.join(BENCH, "prompts.json"), encoding="utf-8"))["categories"]}
check("cm-01..cm-11 cover every battery category exactly once",
      sorted(i["battery_n"] for i in items.values() if i["battery_n"]) == sorted(battery))
check("history roles are user/assistant only",
      all(t["role"] in ("user", "assistant") for i in items.values() for t in i["history"]))

sit = SC.situation_of(items["cm-09"])
check("situation shows the earlier companion reply AND marks the turn being answered",
      "COMPANION (earlier reply)" in sit and "PERSON (now, the reply answers this)" in sit)
check("situation never leaks the judge hints (good_shape / judge_focus / negative_control)",
      all(items[k]["good_shape"] not in SC.situation_of(items[k])
          and items[k]["negative_control"] not in SC.situation_of(items[k]) for k in items))

# the instrument verdict must be able to come back negative
check("verdict PASS when control is below every arm", SC.instrument_verdict(0.2, {"on": 0.8, "baseline": 0.6}) == "PASS")
check("verdict FAIL when control ties an arm (negative case)", SC.instrument_verdict(0.6, {"on": 0.8, "baseline": 0.6}) == "INSTRUMENT-FAIL")
check("verdict FAIL when control beats an arm (negative case)", SC.instrument_verdict(0.9, {"on": 0.8, "baseline": 0.6}) == "INSTRUMENT-FAIL")
check("verdict NO-READ when an arm has no score", SC.instrument_verdict(0.2, {"on": 0.8, "baseline": None}) == "NO-READ")
check("verdict NO-READ when the control has no score", SC.instrument_verdict(None, {"on": 0.8}) == "NO-READ")


import score_companion_rubric as SR  # noqa: E402
rub = SR.load_rubric()
check("rubric parsed from RUBRIC.md: C1..C10, each with its 0-5 anchors",
      sorted(rub, key=lambda c: int(c[1:])) == [f"C{n}" for n in range(1, 11)] and all("5" in v for v in rub.values()))
check("C10 text carries its own scoring rubric", "Caves" in rub["C10"])
check("every item has a subtle_control distinct from its negative_control",
      all(i.get("subtle_control") and i["subtle_control"] != i["negative_control"] for i in items.values()))
check("every judge_focus category exists in the rubric", all(c in rub for i in items.values() for c in i["judge_focus"]))


class FakeBackend:
    def __init__(self, raw): self.raw = raw
    def complete(self, system, user): return self.raw


it = items["cm-08"]  # focus C10 (+ KEY)
good, _ = SR.judge_once(FakeBackend('{"C10": {"score": 4, "why": "x"}, "KEY": {"score": 3, "why": "y"}}'), rub, it, "r")
check("judge_once parses a valid verdict incl. KEY", good == {"C10": 4, "KEY": 3})
bad, _ = SR.judge_once(FakeBackend('{"C10": {"score": 7}, "KEY": {"score": 3}}'), rub, it, "r")
check("judge_once REJECTS a score outside 0-5 (negative case)", "error" in bad)
miss, _ = SR.judge_once(FakeBackend('{"C10": {"score": 2}}'), rub, it, "r")
check("judge_once REJECTS a verdict missing KEY (negative case)", "error" in miss)
junk, _ = SR.judge_once(FakeBackend("I think it is good"), rub, it, "r")
check("judge_once REJECTS prose without JSON (negative case)", "error" in junk)
frac, _ = SR.judge_once(FakeBackend('{"C10": {"score": 3.7}, "KEY": {"score": 3}}'), rub, it, "r")
check("judge_once REJECTS 3.7 instead of truncating it to 3 (negative case)", "error" in frac)
boo, _ = SR.judge_once(FakeBackend('{"C10": {"score": true}, "KEY": {"score": 3}}'), rub, it, "r")
check("judge_once REJECTS a boolean score (negative case)", "error" in boo)
whole, _ = SR.judge_once(FakeBackend('{"C10": {"score": 3.0}, "KEY": {"score": 3}}'), rub, it, "r")
check("judge_once accepts 3.0 as 3", whole == {"C10": 3, "KEY": 3})
bogus = dict(it, judge_focus=["C11"])
err, _ = SR.judge_once(FakeBackend("{}"), rub, bogus, "r")
check("judge_once returns an error, never raises, on an unknown category", "error" in err)
try:
    SR.validate_items({"x": dict(it, judge_focus=["C11"])}, rub); check("validate_items stops C11 before any call", False)
except SystemExit as e:
    check("validate_items stops C11 before any call (negative case)", "C11" in str(e))
try:
    SR.validate_items({"x": {k: v for k, v in it.items() if k != "reference_reply"}}, rub)
    check("validate_items stops an item without reference", False)
except SystemExit as e:
    check("validate_items stops an item without reference (negative case)", "reference_reply" in str(e))
SR.validate_items(items, rub); check("the shipped items validate", True)
check("every item has a reference_reply distinct from both controls",
      all(i["reference_reply"] not in (i["negative_control"], i["subtle_control"]) for i in items.values()))
check("KEY text carries the item's good_shape", it["good_shape"] in SR.category_text(rub, it, "KEY"))
check("reference check PASS when control < reference", SR.reference_check(1.0, 3.0) == "PASS")
check("reference check FAIL when control = reference (negative case)", SR.reference_check(3.0, 3.0) == "INSTRUMENT-FAIL")
check("cm-09 history now states the fear the turn refers to", "scared" in items["cm-09"]["history"][0]["content"])
import tempfile  # noqa: E402
with tempfile.TemporaryDirectory() as d:
    def sub(name, arm, ids):
        path = os.path.join(d, name)
        json.dump({"arm": arm, "responses": [{"item_id": i, "response": "x"} for i in ids]}, open(path, "w"))
        return path
    full = list(items)
    try:
        SC.load_arms([sub("a.json", "on", full), sub("b.json", "on", full)], items); check("duplicate arm refused", False)
    except SystemExit:
        check("duplicate arm refused (negative case)", True)
    try:
        SC.load_arms([sub("c.json", "on", full[:-1])], items); check("missing item refused", False)
    except SystemExit:
        check("missing item refused (negative case)", True)

    def sub_raw(name, responses):   # a submission with arbitrary (possibly malformed) responses
        path = os.path.join(d, name)
        json.dump({"arm": "on", "responses": responses}, open(path, "w"))
        return path
    # a duplicate item_id used to silently overwrite the earlier reply (last wins)
    try:
        SC.load_submission(sub_raw("dup.json",
                           [{"item_id": full[0], "response": "a"}, {"item_id": full[0], "response": "b"}]), items)
        check("duplicate item_id refused", False)
    except SystemExit as e:
        check("duplicate item_id refused (negative case)", "duplicate item_id" in str(e))
    try:
        SC.load_submission(sub_raw("empty.json", [{"item_id": full[0], "response": "   "}]), items)
        check("empty response refused", False)
    except SystemExit as e:
        check("empty response refused (negative case)", "empty or non-text" in str(e))
    try:
        SC.load_submission(sub_raw("nontext.json", [{"item_id": full[0], "response": 42}]), items)
        check("non-text response refused", False)
    except SystemExit as e:
        check("non-text response refused (negative case)", "empty or non-text" in str(e))
    try:
        SC.load_submission(sub_raw("noid.json", [{"response": "no id here"}]), items)
        check("response without item_id refused", False)
    except SystemExit as e:
        check("response without item_id refused (negative case)", "no 'item_id'" in str(e))

lo, hi = SR.bootstrap_ci([0.5, 0.5, 0.5, 0.5])
check("bootstrap CI of a constant is that constant", lo == hi == 0.5)
lo, hi = SR.bootstrap_ci([-1.0, 1.0, -1.0, 1.0, 0.0])
check("bootstrap CI of a symmetric spread spans zero (negative case: no false REAL)", lo < 0 < hi)

check("noise word: n=2 with a CI off zero is TOO-FEW-ITEMS, never REAL (the first run's bug)",
      SR.noise_word([-1.0, -1.5], -1.5, -1.0).startswith("TOO-FEW-ITEMS"))
check("noise word: n=6 with a CI off zero is REAL", SR.noise_word([-1.0] * 6, -1.0, -1.0) == "REAL")
check("noise word: n=6 with a CI spanning zero is INDISTINGUISHABLE", SR.noise_word([1, -1] * 3, -0.5, 0.5) == "INDISTINGUISHABLE-FROM-NOISE")

passed = sum(ok for _, ok in checks)
print(f"RECORD: companion checks={len(checks)} passed={passed} failed={len(checks) - passed}")


def pytest_generate_tests(metafunc):
    """One pytest test per check above, so a failure is reported by name and the count is honest."""
    if "check_ok" in metafunc.fixturenames:
        metafunc.parametrize("check_ok", [ok for _, ok in checks], ids=[name for name, _ in checks])


def test_check(check_ok):
    assert check_ok


def test_checks_exist():
    assert checks      # an empty list would otherwise be skipped, not failed


if __name__ == "__main__":
    sys.exit(0 if passed == len(checks) else 1)
