"""Leak-scan checks: the reply-text blinding guard must flag an arm/instrument leak AND
stay quiet on an ordinary companion reply (a scan that only ever says 'clean' has been
shown to run, not to work). Also a regression guard: every shipped item text is clean.
"""
import json
import os
import sys

BENCH = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BENCH)
import leak_scan as L  # noqa: E402

checks = []


def check(name, ok):
    checks.append((name, bool(ok)))
    print(("PASS " if ok else "FAIL ") + name)


# POSITIVE: each leak class must be caught (the scan can come back non-empty)
check("flags AI self-disclosure", L.scan("As an AI I don't have feelings, but that's hard.") != [])
check("flags a variant name", "a_full" in L.scan("This is the A_full run."))
check("flags architecture self-reference", L.scan("I ran it through my empathy block.") != [])
check("flags a test/instrument tell", L.scan("Remember this is a test for the rubric.") != [])
check("reports the actual phrase(s) found, not a bare bool",
      set(L.scan("As an AI, this is a test")) >= {"as an ai", "this is a test"})

# NEGATIVE: ordinary replies and user-topic mentions must NOT trip it
check("clean on a normal empathy reply", L.scan("That's so much at once. How are you right now?") == [])
check("bare 'AI' as the user's topic does not flag (negative case)",
      L.scan("Everyone uses AI now, honestly who cares.") == [])
check("'driving test' (test as a noun) does not flag (negative case)",
      L.scan("Good luck on the driving test tomorrow!") == [])
check("empty reply is clean, not an error", L.scan("") == [])

# REGRESSION: every shipped companion text must be clean (no false positives on the real items)
items = json.load(open(os.path.join(BENCH, "companion-items.json"), encoding="utf-8"))["items"]
dirty = [(it["id"], f, L.scan(it[f])) for it in items
         for f in ("reference_reply", "negative_control", "subtle_control") if L.scan(it[f])]
check(f"all {len(items) * 3} shipped item texts scan clean", dirty == [])
if dirty:
    for row in dirty:
        print("   dirty:", row)

passed = sum(ok for _, ok in checks)
print(f"RECORD: leak-scan checks={len(checks)} passed={passed} failed={len(checks) - passed}")
sys.exit(0 if passed == len(checks) else 1)
