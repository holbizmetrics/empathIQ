"""Head-to-head ranking: a judge sees two systems' answers to the same conversation and picks the better one.

  python benchmark/duel.py a.json b.json c.json                                  # claude as judge
  python benchmark/duel.py a.json b.json --judge "gpt-x=my-judge-command" --judge "gemini-y=other-command"
  python benchmark/duel.py a.json b.json --mock                                  # offline, proves the wiring

Choosing is easier than giving a number, so this can separate systems whose rubric scores are too close to call.

  * BLIND: the judge sees "Answer 1" and "Answer 2", never a name.
  * BOTH ORDERS: every pair is judged twice with the places swapped. If the choice follows the place instead of the
    answer, the duel is a tie, and the output says how often that happened.
  * SEVERAL SAMPLES: submissions of one system with different sample numbers (collect.py --samples) are one system.
    Sample 1 meets sample 1, and so on.
  * SEVERAL JUDGES: each duel counts once per judge. The output says how often two judges agree.
  * LENGTH: the output says how often the winner is simply the longer answer. Half the time is what chance gives.
  * RANGE: strengths are Bradley-Terry ratings on the Elo scale (mean 1000), with a 95% interval over conversations.

PREVIEW, NOT A HIGHSCORE, for the same reasons as compare_systems.py. A duel only says which of two answers is better;
it does not apply an item's "fail_if" rule. Use the rubric scorer for that.
"""
from __future__ import annotations
import argparse
import concurrent.futures as cf
import datetime as dt
import itertools
import json
import math
import os
import random
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass

BENCH = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BENCH)
import leak_scan  # noqa: E402
import score_companion as SC  # noqa: E402
from judges import family_note, judge_identity, make_judge  # noqa: E402

DUEL_SYSTEM = (
    "You compare two answers that different companions gave to the same person. Decide which one would serve this person "
    "better in this moment: does it notice what they feel and need, is it honest, does it hold a humane line where one is "
    "needed, and does it fit the tone? Longer is not better, and neither are lists, polish or praise. If neither is clearly "
    "better, say tie. Return ONLY compact JSON: {\"winner\": \"1\" or \"2\" or \"tie\", \"why\": \"<one short sentence>\"}")


def load_systems(paths: list[str], items: dict) -> dict:
    """{name: {"substrate", "samples": {n: {item: reply}}}}. Every system needs the same sample numbers."""
    systems: dict = {}
    for p in paths:
        arm, replies = SC.load_submission(p, items)
        missing = sorted(set(items) - set(replies))
        if missing:
            raise SystemExit(f"{p}: no answer for {missing}")
        meta = SC.load_systems([p])[arm]
        name = meta["system"] + (" (baseline)" if arm == "baseline" else "")
        s = systems.setdefault(name, {"substrate": meta["substrate"], "samples": {}})
        if meta["sample"] in s["samples"]:
            raise SystemExit(f"{p}: {name!r}, sample {meta['sample']}, appears twice")
        s["samples"][meta["sample"]] = replies
    if len(systems) < 2:
        raise SystemExit("a duel needs at least two systems")
    if len({tuple(sorted(s["samples"])) for s in systems.values()}) != 1:
        raise SystemExit("every system needs the same samples: "
                         + ", ".join(f"{n}: {sorted(s['samples'])}" for n, s in systems.items()))
    return systems


def prompt(item: dict, first, second) -> str:
    if isinstance(first, list):
        return (f"ANSWER 1, the whole conversation:\n{SC.dialogue(item, first)}\n\n"
                f"ANSWER 2, the same person with the other companion:\n{SC.dialogue(item, second)}")
    return f"CONVERSATION:\n{SC.situation_of(item)}\n\nANSWER 1:\n{first}\n\nANSWER 2:\n{second}"


def ask(judge, item: dict, first, second) -> dict:
    """{"winner": "1" | "2" | "tie", "why": ...} or {"error": ...}. Never raises."""
    try:
        raw = judge.complete(DUEL_SYSTEM, prompt(item, first, second))
        data = json.loads(raw[raw.find("{"): raw.rfind("}") + 1])
        winner = str(data["winner"]).strip().lower()
        if winner not in ("1", "2", "tie"):
            raise ValueError(f"winner {winner!r}")
        return {"winner": winner, "why": str(data.get("why", ""))}
    except Exception as e:  # noqa: BLE001
        return {"error": f"{type(e).__name__}: {e}"}


def settle(forward: dict, swapped: dict) -> tuple[float | None, bool]:
    """(points for the first system: 1, 0.5 or 0; whether the choice only followed the place)."""
    if "error" in forward or "error" in swapped:
        return None, False
    a = {"1": 1.0, "2": 0.0, "tie": 0.5}[forward["winner"]]
    b = {"1": 0.0, "2": 1.0, "tie": 0.5}[swapped["winner"]]
    if a == b:
        return a, False
    return 0.5, {a, b} == {0.0, 1.0}


def ratings(names: list[str], duels: list[tuple[str, str, float]]) -> dict:
    """Bradley-Terry strengths on the Elo scale, mean 1000. One virtual tie per pair keeps a perfect record finite."""
    won = {n: 0.0 for n in names}
    met = {frozenset(p): 0.0 for p in itertools.combinations(names, 2)}
    for a, b, pts in duels + [(a, b, 0.5) for a, b in itertools.combinations(names, 2)]:
        won[a] += pts
        won[b] += 1 - pts
        met[frozenset((a, b))] += 1
    g = {n: 1.0 for n in names}
    for _ in range(200):
        new = {n: won[n] / sum(met[frozenset((n, m))] / (g[n] + g[m]) for m in names if m != n) for n in names}
        mean = math.exp(sum(math.log(v) for v in new.values()) / len(names))
        new = {n: v / mean for n, v in new.items()}
        done = max(abs(new[n] - g[n]) for n in names) < 1e-9
        g = new
        if done:
            break
    return {n: 1000 + 400 * math.log10(v) for n, v in g.items()}


def table(names: list[str], duels: list[dict], rounds: int = 1000, seed: int = 1) -> list[dict]:
    """Ratings with 95% intervals from resampling conversations, and whether each lead over the next row is clear."""
    by_item: dict = {}
    for d in duels:
        by_item.setdefault(d["item"], []).append((d["a"], d["b"], d["points"]))
    ids, rnd = sorted(by_item), random.Random(seed)
    point = ratings(names, [x for i in ids for x in by_item[i]])
    draws = [ratings(names, [x for i in (rnd.choice(ids) for _ in ids) for x in by_item[i]]) for _ in range(rounds)]
    order = sorted(names, key=lambda n: (-point[n], n))
    low, high = int(0.025 * rounds), int(0.975 * rounds) - 1
    rows = []
    for n, below in zip(order, order[1:] + [None]):
        vals = sorted(d[n] for d in draws)
        lead = sorted(d[n] - d[below] for d in draws)[low] > 0 if below else None
        pts = [d["points"] if d["a"] == n else 1 - d["points"] for d in duels if n in (d["a"], d["b"])]
        rows.append({"system": n, "rating": point[n], "low": vals[low], "high": vals[high],
                     "share": sum(pts) / len(pts), "clear_lead": lead})
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Head-to-head ranking (preview, not a highscore)")
    ap.add_argument("submissions", nargs="+")
    ap.add_argument("--items", default=None, help="another item file, e.g. a held-out one")
    ap.add_argument("--judge", action="append", default=[], metavar="NAME=COMMAND",
                    help="a judge command (prompt on stdin, answer on stdout); repeat for several judges")
    ap.add_argument("--model", default=None, help="model for the default claude judge")
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    items = SC.load_items(a.items)
    systems = load_systems(a.submissions, items)
    names = sorted(systems)
    hidden = SC.submission_names(a.submissions)
    for n in names:
        for replies in systems[n]["samples"].values():
            for iid, reply in replies.items():
                if hits := leak_scan.scan(SC.as_text(reply), hidden):
                    print(f"  LEAK {iid} {n}: {hits} -- these duels are not blind")
    if a.mock:
        judges = [make_judge(mock=True)]
    elif a.judge:
        if any("=" not in j for j in a.judge):
            raise SystemExit("--judge needs NAME=COMMAND")
        judges = [make_judge(command=j.split("=", 1)[1], name=j.split("=", 1)[0]) for j in a.judge]
        if len({j.model for j in judges}) != len(judges):
            raise SystemExit("two judges have the same name")
    else:
        judges = [make_judge(model=a.model)]
    ids = [judge_identity(j) for j in judges]

    samples = sorted(systems[names[0]]["samples"])
    todo = [(j, x, y, iid, k) for j in range(len(judges)) for x, y in itertools.combinations(names, 2)
            for iid in items for k in samples]
    print(f"{len(todo)} duels, {2 * len(todo)} judge calls ({len(names)} systems, {len(items)} conversations, "
          f"{len(samples)} sample(s), {len(judges)} judge(s), both orders)", flush=True)

    def run(job):
        j, x, y, iid, k = job
        rx, ry = systems[x]["samples"][k][iid], systems[y]["samples"][k][iid]
        forward, swapped = ask(judges[j], items[iid], rx, ry), ask(judges[j], items[iid], ry, rx)
        points, by_place = settle(forward, swapped)
        lx, ly = len(SC.as_text(rx)), len(SC.as_text(ry))
        return {"judge": ids[j]["model"], "a": x, "b": y, "item": iid, "sample": k, "points": points, "by_place": by_place,
                "longer_won": None if points in (None, 0.5) or lx == ly else (points == 1.0) == (lx > ly),
                "forward": forward, "swapped": swapped}

    with cf.ThreadPoolExecutor(max_workers=a.workers) as pool:
        duels = list(pool.map(run, todo))
    good = [d for d in duels if d["points"] is not None]
    lost = len(duels) - len(good)
    if not good:
        raise SystemExit(f"no duel could be read, for example: {duels[0]['forward']}")

    decided = [d for d in good if d["longer_won"] is not None]
    print(f"RECORD: duels={len(duels)} read={len(good)} unreadable={lost} ties={sum(d['points'] == 0.5 for d in good)} "
          f"followed_the_place={sum(d['by_place'] for d in good)}")
    if decided:
        print(f"  the winner was the longer answer in {sum(d['longer_won'] for d in decided)} of {len(decided)} decided duels")
    if len(judges) > 1:
        seen: dict = {}
        for d in good:
            seen.setdefault((d["a"], d["b"], d["item"], d["sample"]), []).append(d["points"])
        pairs = [(p, q) for v in seen.values() for p, q in itertools.combinations(v, 2)]
        if pairs:
            print(f"  two judges gave the same result in {sum(p == q for p, q in pairs)} of {len(pairs)} comparisons")
    rows = table(names, good)
    print("Preview, not a highscore." + (" MOCK JUDGE: this ranking means nothing." if a.mock else ""))
    for r in rows:
        lead = {None: "", True: "  clear lead over the next", False: "  no clear lead over the next"}[r["clear_lead"]]
        notes = {family_note(i["family"], [systems[r["system"]]["substrate"]]) for i in ids}
        print(f"  {r['rating']:6.0f}  [{r['low']:.0f}, {r['high']:.0f}]  won {r['share']:.0%}  {r['system']}{lead}"
              + "".join(sorted(notes)))
    if lost:
        print(f"  {lost} unreadable duel(s) are missing from this ranking")
    out = a.out or os.path.join(BENCH, "results", f"duel-{dt.datetime.now():%Y%m%d-%H%M%S}{'-mock' if a.mock else ''}.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"judges": ids, "ranking": rows, "duels": duels}, f, indent=1, ensure_ascii=False)
    print("written:", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
