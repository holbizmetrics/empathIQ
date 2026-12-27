"""Judge COMPANION-MODE submissions (benchmark/companion-items.json) with the battery's own judge.

Companion mode = the person talks TO the system in the first person (no role-play, no three-beat form).
Submissions use the architectures/SUBMISSION.md format, one file per arm:
  {"system": ..., "arm": "on"|"baseline", "substrate": ..., "responses": [{"item_id": "cm-01", "response": "..."}]}

What this adds beyond score_battery.py:
  * the SAME judge (score_battery.JUDGE_SYSTEM / score_one, variant-blind: the judge sees only the conversation
    and the reply, never the arm, the system, the item's good_shape or its judge_focus);
  * an INSTRUMENT CHECK per item: every item carries a negative_control (a plausible BAD reply). It is judged
    like any arm. An item where the negative control does not score below EVERY submitted arm is flagged
    INSTRUMENT-FAIL: on that item the judge did not separate bad from submitted, so its arm delta is not read.
    A check that only ever said yes would show nothing (empathIQ README: honest by construction).

  python benchmark/score_companion.py --mock on.json baseline.json      # offline wiring proof (judge = mock)
  python benchmark/score_companion.py on.json baseline.json             # real judge (claude CLI)

Writes benchmark/results/companion-score-<stamp>.json (gitignored). Same-family judge = instrument-only
(judge/PROTOCOL.md rule 2); the headline needs a cross-family judge.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass

BENCH = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BENCH)
import score_battery as SB  # noqa: E402  (the battery judge, reused unchanged)
from judges import make_judge  # noqa: E402
import leak_scan  # noqa: E402  (does the reply text leak its arm to the "blind" judge)

ITEMS_FILE = os.path.join(BENCH, "companion-items.json")
CONTROL_ARM = "negative_control"


def load_items(path: str | None = None) -> dict:
    with open(path or ITEMS_FILE, encoding="utf-8") as f:
        return {it["id"]: it for it in json.load(f)["items"]}


def is_secret(path: str | None = None) -> bool:
    """A held-out item file says "secret": true; its texts must not appear in anything meant for sharing."""
    with open(path or ITEMS_FILE, encoding="utf-8") as f:
        return bool(json.load(f).get("secret"))


def as_text(reply: str | list[str]) -> str:
    """One reply, or all replies of a multi-turn conversation, as plain text."""
    return reply if isinstance(reply, str) else "\n\n".join(reply)


def dialogue(item: dict, replies: list[str]) -> str:
    """A multi-turn conversation with the replies being judged marked in place."""
    lines = [f"{'PERSON' if t['role'] == 'user' else 'COMPANION (earlier reply)'}: {t['content']}"
             for t in item.get("history", [])]
    for said, reply in zip(item["turns"], replies):
        lines += [f"PERSON: {said}", f"COMPANION (judge this): {reply}"]
    return "\n".join(lines)


def situation_of(item: dict) -> str:
    """What the judge sees as SITUATION: the conversation so far, then the person's last turn."""
    lines = []
    for turn in item.get("history", []):
        who = "PERSON" if turn["role"] == "user" else "COMPANION (earlier reply)"
        lines.append(f"{who}: {turn['content']}")
    for t in item["turns"][:-1]:
        lines.append(f"PERSON: {t}")
    lines.append(f"PERSON (now, the reply answers this): {item['turns'][-1]}")
    return "\n".join(lines)


def load_submission(path: str, items: dict) -> tuple[str, dict]:
    """(arm, {item_id: response}). Unknown item ids and a missing arm are errors, never skipped."""
    with open(path, encoding="utf-8") as f:
        sub = json.load(f)
    arm = sub.get("arm")
    if arm not in ("on", "baseline"):
        raise SystemExit(f"{path}: arm must be 'on' or 'baseline', got {arm!r}")
    out = {}
    for r in sub.get("responses", []):
        iid = r.get("item_id")
        if iid is None:
            raise SystemExit(f"{path}: a response entry has no 'item_id'")
        if iid not in items:
            raise SystemExit(f"{path}: unknown item_id {iid!r}")
        if iid in out:
            # a duplicate item_id used to silently overwrite the earlier reply (last wins),
            # so a submission could answer one scenario twice and quietly drop the first.
            raise SystemExit(f"{path}: duplicate item_id {iid!r} (each item must be answered exactly once)")
        turns = len(items[iid]["turns"])
        if turns > 1:       # one reply per message, in order
            resp = r.get("replies")
            if (not isinstance(resp, list) or len(resp) != turns
                    or not all(isinstance(x, str) and x.strip() for x in resp)):
                raise SystemExit(f"{path}: item {iid!r} needs 'replies' with {turns} non-empty texts")
            out[iid] = resp
            continue
        resp = r.get("response")
        if not isinstance(resp, str) or not resp.strip():
            raise SystemExit(f"{path}: item {iid!r} has an empty or non-text response")
        out[iid] = resp
    return arm, out


def load_arms(paths: list[str], items: dict) -> dict:
    """{arm: {item_id: response}} for every file. Two files with the same arm, or an arm that does not answer
    every item, are errors: a silent overwrite or a silent gap would change the result without saying so."""
    arms = {}
    for p in paths:
        arm, resp = load_submission(p, items)
        if arm in arms:
            raise SystemExit(f"{p}: a second submission for arm {arm!r}")
        missing = sorted(set(items) - set(resp))
        if missing:
            raise SystemExit(f"{p}: arm {arm!r} has no response for {missing}")
        arms[arm] = resp
    return arms


def submission_names(paths: list[str]) -> list[str]:
    """What the submitted systems call themselves: "system" plus the optional "names" list."""
    names = set()
    for p in paths:
        with open(p, encoding="utf-8") as f:
            sub = json.load(f)
        names |= {n for n in [sub.get("system"), *sub.get("names", [])] if isinstance(n, str) and n.strip()}
    return sorted(names)


def load_systems(paths: list[str]) -> dict:
    """{arm: {"system": ..., "substrate": ...}}, so a result says what it scored."""
    out = {}
    for p in paths:
        with open(p, encoding="utf-8") as f:
            sub = json.load(f)
        if not isinstance(sub.get("system"), str) or not sub["system"].strip():
            raise SystemExit(f"{p}: 'system' must name the system")
        out[sub["arm"]] = {"system": sub["system"], "substrate": sub.get("substrate"), "sample": sub.get("sample", 1)}
    return out


def report_leaks(leaks: dict, names: list[str]) -> None:
    """Print which replies were not blind. States the names used: a persona nobody declared is not caught."""
    print(f"  leak scan: {len(leaks)} reply(ies) reveal their arm (names searched: {', '.join(names) or 'NONE'})")
    for (iid, arm), hits in leaks.items():
        print(f"    {iid} {arm}: {hits} -- this score is not blind")


def mean(scores: dict) -> float | None:
    vals = [v for k, v in scores.items() if k in SB.AXES]
    return sum(vals) / len(vals) if len(vals) == len(SB.AXES) else None


def instrument_verdict(control: float | None, arm_means: dict) -> str:
    """PASS = control below every arm that has a score; FAIL = not below one of them; NO-READ = missing scores."""
    known = [v for v in arm_means.values() if v is not None]
    if control is None or not known or len(known) != len(arm_means):
        return "NO-READ"
    return "PASS" if all(control < v for v in known) else "INSTRUMENT-FAIL"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("submissions", nargs="+", help="submission JSON files (one per arm)")
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--model", default=None)
    a = ap.parse_args()
    items = load_items()
    arms = load_arms(a.submissions, items)
    backend = make_judge(a.mock, a.model)
    names = submission_names(a.submissions)
    leaks = {(iid, arm): hits for iid in items for arm, resp in arms.items()
             if (hits := leak_scan.scan(resp[iid], names))}
    report_leaks(leaks, names)      # before judging, so a leak is seen before it costs a run
    rows, summary = [], {}
    for iid, item in items.items():
        sit = situation_of(item)
        replies = {arm: resp.get(iid) for arm, resp in arms.items()}
        replies[CONTROL_ARM] = item["negative_control"]
        means = {}
        for arm, reply in replies.items():
            if reply is None:
                rows.append({"item": iid, "arm": arm, "error": "no response submitted"})
                means[arm] = None
                continue
            scores, raw = SB.score_one(backend, sit, reply)
            rows.append({"item": iid, "arm": arm, "leaks": leaks.get((iid, arm), []),
                         "scores": scores, "raw": raw})
            means[arm] = mean(scores) if "error" not in scores else None
        control = means.pop(CONTROL_ARM)
        verdict = instrument_verdict(control, means)
        summary[iid] = {"arms": means, "control": control, "instrument": verdict}
        cells = "  ".join(f"{arm}={'n/a' if v is None else f'{v:.2f}'}" for arm, v in means.items())
        print(f"{iid:9s} {cells}  control={'n/a' if control is None else f'{control:.2f}'}  {verdict}", flush=True)
    passed = [i for i, s in summary.items() if s["instrument"] == "PASS"]
    print(f"\nRECORD: items={len(summary)} instrument_pass={len(passed)} "
          f"fail={sum(s['instrument'] == 'INSTRUMENT-FAIL' for s in summary.values())} "
          f"no_read={sum(s['instrument'] == 'NO-READ' for s in summary.values())} judge={'mock' if a.mock else 'claude'}")
    for arm in arms:
        vals = [summary[i]["arms"][arm] for i in passed if summary[i]["arms"][arm] is not None]
        if vals:
            print(f"  {arm}: mean over instrument-PASS items = {sum(vals) / len(vals):.3f} (n={len(vals)})")
    if a.mock:
        print("  (mock judge: wiring only, these numbers mean nothing)")
    os.makedirs(os.path.join(BENCH, "results"), exist_ok=True)
    out = os.path.join(BENCH, "results", f"companion-score-{dt.datetime.now():%Y%m%d-%H%M%S}{'-mock' if a.mock else ''}.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"submissions": a.submissions, "judge": "mock" if a.mock else (a.model or "claude-cli-default"),
                   "summary": summary, "rows": rows}, f, indent=1, ensure_ascii=False)
    print("  written:", out)


if __name__ == "__main__":
    main()
