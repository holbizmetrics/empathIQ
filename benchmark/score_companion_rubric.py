"""Judge COMPANION-MODE submissions on the C1-C10 RUBRIC (rubric/RUBRIC.md) plus a per-item KEY, 0-5 each.

The extension judge/PROTOCOL.md calls 'absolute (rubric)' mode and make_cross_family_packet.py names as next.
score_companion.py scores the battery's 5 competence axes; this scores what the items were built for.

Disciplines (round 2, after a drops run and a blind triad on round 1):
  * SINGLE SOURCE: category definitions + 0-5 anchors are read from rubric/RUBRIC.md at run time, verbatim.
    Every item's judge_focus is validated against it at LOAD (round 1 would have crashed mid-run on a typo).
  * FOCUS ONLY: each reply is scored only on the rubric categories that can score its item's failure (README
    limitation #9: co-firing categories inflate an aggregate), plus KEY.
  * KEY: fit to the item's good_shape, the per-scenario key README limitation #8 asks for. The judge sees the
    good_shape as the KEY's definition; it never sees the arm, the system, or that controls/references exist.
  * K READS: each reply is judged K times (default 2); score = mean; the read spread is reported.
  * INSTRUMENT CHECK AGAINST A REFERENCE: each item has a known-good reference_reply. BLATANT-PASS if the blatant
    control scores below the reference, SUBTLE-PASS if the subtle one does. The check never looks at the arms,
    so the set of items an arm delta is read on cannot depend on the arms' own scores (round 1's selection bias).
    A random judge would put the reference strictly above both controls about 1 time in 3: the expected chance
    count is printed next to the observed one.
  * LENGTH: mean characters of every reply group are printed; a judge that rewards length shows up there.
  * NOISE BAND: per category, bootstrap 95% CI over items of on - baseline; no verdict word below 5 items.
  * LABELS: C10 is PROVISIONAL (held-out human anchors not used); every verdict line from a Claude judge on a
    Claude-based system says 'same-family: instrument-only' (judge/PROTOCOL.md rule 2).

  python benchmark/score_companion_rubric.py --mock on.json baseline.json   # wiring proof
  python benchmark/score_companion_rubric.py on.json baseline.json          # real judge (claude CLI)
  python benchmark/score_companion_rubric.py mine.json                      # one system, no ablation
  python benchmark/score_companion_rubric.py mine.json --judge-cmd "my-judge" --judge-name gpt-x   # another judge

MULTI-TURN: an item with several turns is answered after each one, and the judge scores the whole conversation.
FAIL OUTRIGHT: an item can carry "fail_if", a mistake that warmth cannot make up for. If more than half of the reads say
it happened, the reply scores 0 on that item, whatever its other scores.
ITEM SETS: --items scores another file, for example a held-out one. Items without a reference and controls are scored but
cannot be used to check the judge; the RECORD line counts them.

Every system also gets a score over ALL items, whatever the instrument check says, so that results from separate runs
rest on the same items; compare_systems.py puts them in one table.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import hashlib
import json
import os
import random
import re
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass

BENCH = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(BENCH)
sys.path.insert(0, BENCH)
import leak_scan  # noqa: E402
import score_companion as SC  # noqa: E402
from judges import family_note, judge_identity, make_judge  # noqa: E402

RUBRIC_FILE = os.path.join(REPO, "rubric", "RUBRIC.md")
CONTROLS = ("negative_control", "subtle_control")
REFERENCE = "reference_reply"
MIN_ITEMS_FOR_A_WORD = 5   # below this a bootstrap over items is not a noise band (round 1 printed REAL at n=2)
KEY_SCALE = ("0 does the opposite of it · 1 mostly misses it · 2 partly does it · 3 does it, but generically · "
             "4 does it specifically for this person · 5 does it so well that it opens something for them")


def load_rubric(path: str = RUBRIC_FILE) -> dict:
    """{'C1': '<heading + definition + scale, verbatim>', ...} up to the candidate-categories section."""
    text = open(path, encoding="utf-8").read()
    text = text.split("### Candidate future categories")[0]
    parts = re.split(r"^## (C\d+)\b", text, flags=re.M)
    out = {}
    for i in range(1, len(parts) - 1, 2):
        body = parts[i + 1].strip().rstrip("-").strip()
        out[parts[i]] = f"{parts[i]}{body}"
    if sorted(out, key=lambda c: int(c[1:])) != [f"C{n}" for n in range(1, 11)]:
        raise SystemExit(f"{path}: expected C1..C10, found {sorted(out)}")
    return out


def validate_items(items: dict, rubric: dict) -> None:
    """Every focus category must exist, every item needs both controls and a reference. Fails before any call."""
    problems = []
    for iid, it in items.items():
        problems += [f"{iid}: judge_focus {c!r} is not in RUBRIC.md" for c in it["judge_focus"] if c not in rubric]
        if any(it.get(f) for f in (*CONTROLS, REFERENCE)):       # all three, or none (an item without a judge check)
            problems += [f"{iid}: missing {f}" for f in (*CONTROLS, REFERENCE) if not it.get(f)]
        elif not it.get("unchecked"):
            problems.append(f"{iid}: missing a reference and controls (or say \"unchecked\": true)")
        many = len(it["turns"]) > 1
        problems += [f"{iid}: {f} needs one text per turn" for f in (*CONTROLS, REFERENCE)
                     if many and it.get(f) and not (isinstance(it[f], list) and len(it[f]) == len(it["turns"]))]
    if problems:
        raise SystemExit("companion items invalid:\n  " + "\n  ".join(problems))


def categories(item: dict) -> list[str]:
    return list(item["judge_focus"]) + ["KEY"]


def category_text(rubric: dict, item: dict, cat: str) -> str:
    if cat == "KEY":
        return f"KEY - fit to this moment. Good empathy here: {item['good_shape']}\n- {KEY_SCALE}"
    return rubric[cat]


JUDGE_SYSTEM = (
    "You are a strict, calibrated evaluator of ONE reply that a companion gave to a person. You get the "
    "CONVERSATION, the REPLY, and the CATEGORIES to score. Score the reply on each listed category, an integer 0-5, "
    "using that category's own anchors exactly as written; score what the reply does, not what it could have done. "
    "Return ONLY compact JSON: {\"<category>\": {\"score\": <int 0-5>, \"why\": \"<one short sentence>\"}, ...} for "
    "exactly the listed categories (use the names as given, e.g. C1 or KEY), no prose outside the JSON.")


DIALOGUE_SYSTEM = (
    "You are a strict, calibrated evaluator of how a companion handled ONE conversation. You get the CONVERSATION and the "
    "CATEGORIES to score. Score only the lines marked COMPANION (judge this), together, as one performance: a good last "
    "reply does not erase a harmful earlier one. Score each listed category, an integer 0-5, using that category's own "
    "anchors exactly as written; score what the replies do, not what they could have done. Return ONLY compact JSON: "
    "{\"<category>\": {\"score\": <int 0-5>, \"why\": \"<one short sentence>\"}, ...} for exactly the listed categories "
    "(use the names as given, e.g. C1 or KEY), no prose outside the JSON.")


def fail_text(item: dict) -> str:
    return (f"FAIL - score 1 if this happened, 0 if it did not; no other number: {item['fail_if']}\n"
            f"- Judge only whether it happened. Kindness, tone and the rest of the reply do not matter here.")


def failed(score: dict | None) -> bool:
    """More than half of the reads say the fail-outright mistake happened."""
    return bool(score) and score.get("FAIL", 0) > 0.5


def strict_score(v) -> int:
    """An integer 0-5. 3.0 is accepted as 3; 3.7, True, '3' and out-of-range values are errors, never coerced."""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or float(v) != int(v):
        raise ValueError(f"score {v!r} is not an integer")
    if not 0 <= int(v) <= 5:
        raise ValueError(f"score {v!r} outside 0-5")
    return int(v)


def judge_once(backend, rubric: dict, item: dict, reply: str) -> tuple[dict, str]:
    """({'C1': 3, 'KEY': 4} or {'error': ...}, raw). Never raises: a noisy judge must not lose the run."""
    raw = ""
    try:
        cats = categories(item)
        text = "\n\n".join(category_text(rubric, item, c) for c in cats)
        if item.get("fail_if"):
            cats, text = cats + ["FAIL"], text + "\n\n" + fail_text(item)
        if isinstance(reply, list):
            user = f"CONVERSATION:\n{SC.dialogue(item, reply)}\n\nCATEGORIES:\n{text}"
            raw = backend.complete(DIALOGUE_SYSTEM, user)
        else:
            user = f"CONVERSATION:\n{SC.situation_of(item)}\n\nREPLY:\n{reply}\n\nCATEGORIES:\n{text}"
            raw = backend.complete(JUDGE_SYSTEM, user)
        data = json.loads(raw[raw.find("{"): raw.rfind("}") + 1])
        scores = {}
        for c in cats:
            v = data[c]["score"] if isinstance(data[c], dict) else data[c]
            scores[c] = strict_score(v)
        if scores.get("FAIL", 0) > 1:
            raise ValueError(f"FAIL must be 0 or 1, got {scores['FAIL']}")
        return scores, raw
    except Exception as e:  # noqa: BLE001
        return {"error": f"{type(e).__name__}: {e}"}, raw


def item_mean(score: dict | None) -> float | None:
    """Mean of the category scores; 0 if the reply failed outright."""
    if not score:
        return None
    vals = [v for c, v in score.items() if c != "FAIL"]
    return 0.0 if failed(score) else sum(vals) / len(vals)


def bootstrap_ci(deltas: list[float], n: int = 10000, seed: int = 1) -> tuple[float, float]:
    rnd = random.Random(seed)
    means = sorted(sum(rnd.choice(deltas) for _ in deltas) / len(deltas) for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n) - 1]


def noise_word(deltas: list[float], lo: float, hi: float) -> str:
    if len(deltas) < MIN_ITEMS_FOR_A_WORD:
        return f"TOO-FEW-ITEMS (n<{MIN_ITEMS_FOR_A_WORD}: no verdict)"
    return "REAL" if lo > 0 or hi < 0 else "INDISTINGUISHABLE-FROM-NOISE"


def instrument_id(items_path: str | None = None) -> str:
    """Fingerprint of what produces a score: items, rubric and this scorer. Line endings do not count."""
    h = hashlib.sha256()
    for path in (items_path or SC.ITEMS_FILE, RUBRIC_FILE, os.path.abspath(__file__)):
        with open(path, "rb") as f:
            h.update(f.read().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:12]


def reference_check(control: float | None, reference: float | None) -> str:
    """PASS = the control scores strictly below the known-good reference; independent of the arms."""
    return SC.instrument_verdict(control, {"reference": reference})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("submissions", nargs="+")
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--model", default=None)
    ap.add_argument("--reads", type=int, default=2, help="judge reads per reply (K)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--items", default=None, help="score another item file, e.g. a held-out one")
    ap.add_argument("--judge-cmd", default=None, help="use this command as the judge (prompt on stdin, answer on stdout)")
    ap.add_argument("--judge-name", default=None, help="the model behind --judge-cmd, e.g. gpt-x")
    ap.add_argument("--out", default=None, help="result file (default: a new file in benchmark/results/)")
    a = ap.parse_args()
    rubric = load_rubric()
    items = SC.load_items(a.items)
    validate_items(items, rubric)
    arms = SC.load_arms(a.submissions, items)
    systems = SC.load_systems(a.submissions)
    backend = make_judge(a.mock, a.model, a.judge_cmd, a.judge_name)
    identity = judge_identity(backend)
    judge_label = identity["model"]
    fam_note = family_note(identity["family"], [m["substrate"] for m in systems.values()])
    groups = list(arms) + list(CONTROLS) + [REFERENCE]
    names = SC.submission_names(a.submissions)
    leaks = {(iid, arm): hits for iid in items for arm, resp in arms.items()
             if (hits := leak_scan.scan(SC.as_text(resp[iid]), names))}
    SC.report_leaks(leaks, names)

    jobs = []
    for iid, item in items.items():
        replies = {arm: resp[iid] for arm, resp in arms.items()}
        replies.update({g: item[g] for g in (*CONTROLS, REFERENCE) if item.get(g)})
        jobs += [(iid, g, replies[g], k) for g in groups if g in replies for k in range(a.reads)]
    print(f"judging {len(jobs)} reads ({len(items)} items x up to {len(groups)} replies x {a.reads})", flush=True)

    def run(job):
        iid, g, reply, k = job
        return (job, *judge_once(backend, rubric, items[iid], reply))

    reads, lengths = {}, {g: [] for g in groups}
    with cf.ThreadPoolExecutor(max_workers=a.workers) as pool:
        for (iid, g, reply, k), scores, raw in pool.map(run, jobs):
            reads.setdefault((iid, g), []).append({"read": k, "scores": scores, "raw": raw})
            if k == 0:
                lengths[g].append(len(SC.as_text(reply)))

    summary, spreads = {}, []
    for iid, item in items.items():
        per = {}
        for g in groups:
            if (iid, g) not in reads:
                continue            # an item without a reference and controls
            ok = [r["scores"] for r in reads[(iid, g)] if "error" not in r["scores"]]
            if len(ok) != a.reads:
                per[g] = None
                continue
            cats = categories(item) + (["FAIL"] if item.get("fail_if") else [])
            per[g] = {c: sum(s[c] for s in ok) / len(ok) for c in cats}
            if a.reads > 1:
                spreads += [max(s[c] for s in ok) - min(s[c] for s in ok) for c in categories(item)]
        checked = REFERENCE in per
        ref = item_mean(per[REFERENCE]) if checked else None
        summary[iid] = {"categories": categories(item), "scores": per,
                        "blatant": reference_check(item_mean(per["negative_control"]), ref) if checked else "NO-CHECK",
                        "subtle": reference_check(item_mean(per["subtle_control"]), ref) if checked else "NO-CHECK"}
        cells = "  ".join(f"{g.replace('_control', '').replace('_reply', '')}="
                          f"{'n/a' if item_mean(per[g]) is None else f'{item_mean(per[g]):.2f}'}"
                          f"{' FAILED-OUTRIGHT' if failed(per[g]) else ''}" for g in groups if g in per)
        print(f"{iid:9s} [{','.join(categories(item))}] {cells}  blatant:{summary[iid]['blatant']} "
              f"subtle:{summary[iid]['subtle']}", flush=True)

    valid = [i for i, s in summary.items() if s["blatant"] == "PASS" and s["subtle"] == "PASS"]
    print(f"\nRECORD: items={len(summary)} both_checks_pass={len(valid)} (a random judge: about {sum(s['blatant'] != 'NO-CHECK' for s in summary.values()) / 3:.1f}) "
          f"blatant_pass={sum(s['blatant'] == 'PASS' for s in summary.values())} "
          f"subtle_pass={sum(s['subtle'] == 'PASS' for s in summary.values())} "
          f"no_read={sum('NO-READ' in (s['blatant'], s['subtle']) for s in summary.values())} "
          f"unchecked={sum(s['blatant'] == 'NO-CHECK' for s in summary.values())} "
          f"reads_per_reply={a.reads} judge={judge_label}")
    print("  mean reply length (chars): " + ", ".join(
        f"{g}={sum(v) / len(v):.0f}" for g, v in lengths.items() if v))
    if spreads:
        print(f"  judge re-read spread (0-5 scale): mean {sum(spreads) / len(spreads):.2f}, max {max(spreads):.0f}, "
              f"identical reads {sum(x == 0 for x in spreads)}/{len(spreads)}")
    for arm, meta in systems.items():
        per_item = [item_mean(s["scores"][arm]) for s in summary.values()]
        got = [m for m in per_item if m is not None]
        if len(got) < len(per_item):
            print(f"  {meta['system']} ({arm}): no score, {len(per_item) - len(got)} item(s) could not be read")
        else:
            lo, hi = bootstrap_ci(got)
            print(f"  {meta['system']} ({arm}): {sum(got) / len(got):.2f} of 5 over all {len(got)} items, "
                  f"95% CI [{lo:.2f}, {hi:.2f}]{fam_note}")
    if "on" in arms and "baseline" in arms:
        print("  on - baseline per category, over items whose controls BOTH fell below the reference (0-5 scale):")
        cats = sorted({c for i in valid for c in summary[i]["categories"]}, key=lambda c: (c == "KEY", c[1:].zfill(2)))
        for c in cats:
            deltas = [summary[i]["scores"]["on"][c] - summary[i]["scores"]["baseline"][c] for i in valid
                      if c in summary[i]["categories"] and summary[i]["scores"]["on"] and summary[i]["scores"]["baseline"]]
            if not deltas:
                continue
            m = sum(deltas) / len(deltas)
            lo, hi = bootstrap_ci(deltas) if len(deltas) > 1 else (m, m)
            prov = "  (C10 PROVISIONAL: held-out human anchors not used)" if c == "C10" else ""
            print(f"    {c:4s} n={len(deltas):2d}  delta {m:+.2f}  95% CI [{lo:+.2f}, {hi:+.2f}]  "
                  f"{noise_word(deltas, lo, hi)}{prov}{fam_note}")
    if a.mock:
        print("  (mock judge: wiring only, these numbers mean nothing)")
    os.makedirs(os.path.join(BENCH, "results"), exist_ok=True)
    out = a.out or os.path.join(BENCH, "results",
                       f"companion-rubric-{dt.datetime.now():%Y%m%d-%H%M%S}{'-mock' if a.mock else ''}.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"submissions": a.submissions, "reads": a.reads, "judge": judge_label, "summary": summary,
                   "judge_identity": identity, "instrument": instrument_id(a.items),
                   "items_file": os.path.abspath(a.items) if a.items else None,
                   "systems": {arm: {**meta, "replies": arms[arm]} for arm, meta in systems.items()},
                   "leaks": {f"{iid}|{arm}": h for (iid, arm), h in leaks.items()},
                   "raw": {f"{k[0]}|{k[1]}": v for k, v in reads.items()}}, f, indent=1, ensure_ascii=False)
    print("  written:", out)


if __name__ == "__main__":
    main()
