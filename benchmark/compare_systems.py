"""Put several scored systems into one table, with the reasons behind each score.

  python benchmark/compare_systems.py results/companion-rubric-A.json results/companion-rubric-B.json ...

PREVIEW, NOT A HIGHSCORE. The judge has not been compared with human ratings, and the items cover few categories
(the report shows how few). Results are only compared when they used the same items, rubric, scorer, judge and number
of reads; every system is scored on every item. "Clear lead" means the 95% interval of the difference to the next
row, over items, excludes zero.

Several results for one system (collect.py --samples) are averaged per item. With a held-out item file (--items), the
page shows scores only: no conversations, no replies, no reasons.

Writes one self-contained HTML file (default: benchmark/results/, which is not committed).
"""
from __future__ import annotations
import argparse
import datetime as dt
import html
import json
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass

BENCH = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BENCH)
import score_companion as SC  # noqa: E402
import score_companion_rubric as SR  # noqa: E402
from judges import family_note  # noqa: E402

CATS = [f"C{n}" for n in range(1, 11)] + ["KEY"]
WARNING = ("Preview, not a highscore. The judge has not been compared with human ratings, and most categories rest on "
           "very few items.")


def merge(old: dict, new: dict) -> None:
    """Average another sample of the same system into its entry, item by item."""
    n = len(old["samples"])
    for i in old["items"]:
        old["items"][i] = (old["items"][i] * n + new["items"][i]) / (n + 1)
        for c in old["scores"][i]:
            old["scores"][i][c] = (old["scores"][i][c] * n + new["scores"][i][c]) / (n + 1)
        old["reads"][i] = old["reads"][i] + new["reads"][i]
        old["replies"][i] = f"{old['replies'][i]}\n\n--- another sample ---\n\n{new['replies'][i]}"
    old["samples"] += new["samples"]
    old["leaks"] += new["leaks"]
    old["failed"] += new["failed"]


def load_entries(paths: list[str]) -> tuple[list[dict], dict]:
    """One entry per system and arm. Refuses results that are not comparable or not complete."""
    entries, shared = [], None
    for p in paths:
        with open(p, encoding="utf-8") as f:
            r = json.load(f)
        if "systems" not in r:
            raise SystemExit(f"{p}: made by an older scorer; score the submission again")
        same = {k: r[k] for k in ("instrument", "judge_identity", "reads")}
        if shared is None:
            shared = same
        elif same != shared:
            raise SystemExit(f"{p}: not comparable, differs in {', '.join(k for k in same if same[k] != shared[k])}")
        for arm, meta in r["systems"].items():
            name = meta["system"] + (" (baseline)" if arm == "baseline" else "")
            sample = meta.get("sample", 1)
            known = next((e for e in entries if e["name"] == name), None)
            if known and sample in known["samples"]:
                raise SystemExit(f"{p}: {name!r}, sample {sample}, appears twice")
            if known and known["substrate"] != meta.get("substrate"):
                raise SystemExit(f"{p}: {name!r} was scored before with another substrate")
            missing = [i for i, s in r["summary"].items() if s["scores"][arm] is None]
            if missing:
                raise SystemExit(f"{p}: {name!r} has no complete score for {missing}; score it again")
            scores = {i: s["scores"][arm] for i, s in r["summary"].items()}
            entry = {"name": name, "substrate": meta.get("substrate"), "scores": scores, "samples": [sample],
                     "failed": [i for i, s in scores.items() if SR.failed(s)],
                            "items": {i: SR.item_mean(s) for i, s in scores.items()},
                            "replies": {i: SC.as_text(t) for i, t in meta["replies"].items()}, "leaks": [k for k in r["leaks"] if k.endswith("|" + arm)],
                            "note": family_note(shared["judge_identity"]["family"], [meta.get("substrate")]),
                            "reads": {i: r["raw"][f"{i}|{arm}"] for i in scores}}
            if known:
                merge(known, entry)
            else:
                entries.append(entry)
    return entries, shared


def rank(entries: list[dict]) -> list[dict]:
    """Sort by mean over all items and say whether each lead over the next row is clear."""
    for e in entries:
        vals = list(e["items"].values())
        e["score"], e["ci"] = sum(vals) / len(vals), SR.bootstrap_ci(vals)
        e["profile"] = {c: [s[c] for s in e["scores"].values() if c in s] for c in CATS}
    entries.sort(key=lambda e: (-e["score"], e["name"]))
    for e, below in zip(entries, entries[1:] + [None]):
        e["lead"] = None
        if below:
            e["lead"] = SR.bootstrap_ci([e["items"][i] - below["items"][i] for i in e["items"]])[0] > 0
    return entries


def reasons(reads: list[dict], cat: str) -> list[str]:
    """The judge's own sentence for one category, one per read."""
    out = []
    for r in reads:
        try:
            v = json.loads(r["raw"][r["raw"].find("{"): r["raw"].rfind("}") + 1])[cat]
        except (ValueError, KeyError, TypeError):
            continue
        if isinstance(v, dict) and v.get("why"):
            out.append(str(v["why"]))
    return out


def category_names() -> dict:
    """{'C1': 'Emotional recognition', ...} from the rubric's own headings."""
    names = {c: re.sub(r"^C\d+\W+", "", text.splitlines()[0]).split("*(")[0].strip() for c, text in SR.load_rubric().items()}
    return {**names, "KEY": "Fit to the moment", "FAIL": "Failed outright (share of reads)"}


def esc(x) -> str:
    return html.escape(str(x))


def opening(item: dict, limit: int = 80) -> str:
    text = " ".join(item["turns"][-1].split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " ..."


def render(entries: list[dict], shared: dict, items: dict, secret: bool = False) -> str:
    judge = shared["judge_identity"]
    counts = {c: len(entries[0]["profile"][c]) for c in CATS}
    names = category_names()
    head = "".join(f"<th>{esc(names[c])}<br><small>{c}, {counts[c]} item{'' if counts[c] == 1 else 's'}</small></th>" for c in CATS)
    rows, details = [], []
    for e in entries:
        cells = "".join(f"<td>{sum(v) / len(v):.1f}</td>" if v else '<td class="none">not tested</td>'
                        for v in e["profile"].values())
        lead = {None: "", True: "clear lead", False: "no clear lead"}[e["lead"]]
        flag = f"<br><small>{len(e['leaks'])} of its replies were not blind</small>" if e["leaks"] else ""
        if len(e["samples"]) > 1:
            flag += f"<br><small>mean of {len(e['samples'])} samples</small>"
        if e["failed"]:
            flag += f"<br><small><b>failed outright {len(e['failed'])} time(s)</b></small>"
        rows.append(f'<tr><th scope="row">{esc(e["name"])}<br><small>{esc(e["substrate"])}{esc(e["note"])}</small>{flag}</th>'
                    f"<td><b>{e['score']:.2f}</b><br><small>{e['ci'][0]:.2f} to {e['ci'][1]:.2f}</small></td>"
                    f"<td>{lead}</td>{cells}</tr>")
        parts = []
        for i, s in ({} if secret else e["scores"]).items():
            why = "".join(f"<li><b>{esc(names[c])}: {v:.1f}</b> {esc(' / '.join(reasons(e['reads'][i], c)) or 'no reason given')}</li>"
                          for c, v in s.items())
            parts.append(f"<details><summary><b>{e['items'][i]:.2f}</b> {esc(opening(items[i]))} <small>{esc(i)}</small></summary>"
                         f'<p class="talk">{esc(SC.situation_of(items[i]))}</p>'
                         f'<p class="talk reply">{esc(e["replies"][i])}</p><ul>{why}</ul></details>')
        details.append(f"<h3>{esc(e['name'])}</h3>{''.join(parts)}")
    mock = "MOCK JUDGE: these numbers mean nothing. " if judge["family"] == "mock" else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>empathIQ comparison (preview)</title><style>
:root {{ color-scheme: light dark }}
body {{ font: 16px/1.5 system-ui, sans-serif; max-width: 85rem; margin: 2rem auto; padding: 0 1rem }}
.warn {{ border: 2px solid #b45309; padding: .7rem 1rem; border-radius: 6px; font-weight: 600 }}
.wrap {{ overflow-x: auto }} table {{ border-collapse: collapse }}
th[scope] {{ min-width: 9rem }} th, td {{ padding: .5rem .45rem; border-bottom: 1px solid #8886; text-align: left; vertical-align: top }}
.none {{ opacity: .6; font-size: .8rem }} small {{ opacity: .75; font-weight: 400 }}
.talk {{ white-space: pre-wrap }} .reply {{ border-left: 4px solid #0f766e; padding-left: .8rem }}
details {{ margin: .4rem 0 }} summary {{ cursor: pointer }}
</style></head><body>
<h1>empathIQ comparison</h1>
<p class="warn">{mock}{WARNING}</p>
<p>Scores run from 0 to 5 and are the mean over {len(items)} items. The range below a score is its 95% interval over
items. "Compared with next" says whether the lead over the row below is clear. Judge: {esc(judge['model'])},
{shared['reads']} read(s) per reply. Instrument {esc(shared['instrument'])}.</p>
<div class="wrap"><table><tr><th>System</th><th>Score</th><th>Compared with next</th>{head}</tr>{''.join(rows)}</table></div>
{'<p>These conversations are held out, so their texts and the reasons are not shown.</p>' if secret else
 "<h2>Why: every reply, with the judge's reasons</h2>" + ''.join(details)}
</body></html>
"""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Compare scored systems (preview, not a highscore)")
    ap.add_argument("results", nargs="+", help="companion-rubric-*.json files")
    ap.add_argument("--items", default=None, help="the item file the results were scored with, if not the public one")
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    entries, shared = load_entries(a.results)
    if shared["instrument"] != SR.instrument_id(a.items):
        raise SystemExit("these results were scored with other items, rubric or scorer code than this checkout has")
    rank(entries)
    print(WARNING)
    if shared["judge_identity"]["family"] == "mock":
        print("MOCK JUDGE: these numbers mean nothing.")
    for e in entries:
        lead = {None: "", True: "  clear lead over the next", False: "  no clear lead over the next"}[e["lead"]]
        print(f"  {e['score']:.2f}  [{e['ci'][0]:.2f}, {e['ci'][1]:.2f}]  {e['name']}{lead}{e['note']}")
    out = a.out or os.path.join(BENCH, "results", f"comparison-{dt.datetime.now():%Y%m%d-%H%M%S}.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(render(entries, shared, SC.load_items(a.items), SC.is_secret(a.items)))
    print("written:", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
