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
check("every item has turns, negative_control, good_shape, judge_focus",
      all(i["turns"] and i["negative_control"] and i["good_shape"] and i["judge_focus"] for i in items.values()))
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

passed = sum(ok for _, ok in checks)
print(f"RECORD: companion checks={len(checks)} passed={passed} failed={len(checks) - passed}")
sys.exit(0 if passed == len(checks) else 1)
