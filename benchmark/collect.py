"""Ask any system the companion items and write a submission file that can be scored.

Your system is a command. For each item it gets the conversation as JSON on stdin and prints its reply:

  {"messages": [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}, ...]}

  python benchmark/collect.py --system "my-system v1" --substrate "gpt-x" --cmd "python my_system.py" --out mine.json
  python benchmark/score_companion_rubric.py mine.json

Try it offline with the toy system: --cmd "python architectures/example_responder.py"

Replies are saved as they arrive; run the same command again to continue after a failure. The system never sees
the scoring notes (good_shape, controls, reference, judge_focus).
"""
from __future__ import annotations
import argparse
import json
import os
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import score_companion as SC  # noqa: E402
from judges import run_command  # noqa: E402


def messages(item: dict) -> list[dict]:
    """The earlier conversation, then the turn to answer. Nothing else from the item."""
    return ([{"role": t["role"], "content": t["content"]} for t in item.get("history", [])]
            + [{"role": "user", "content": t} for t in item["turns"]])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Collect a system's replies to the companion items")
    ap.add_argument("--cmd", required=True, help="your system: JSON on stdin, reply on stdout")
    ap.add_argument("--system", required=True, help="name and version, shown in comparisons")
    ap.add_argument("--substrate", required=True, help="the model underneath, or 'human', or 'no model'")
    ap.add_argument("--arm", choices=("on", "baseline"), default="on")
    ap.add_argument("--names", nargs="*", default=[], help="what the system calls itself (checked for blinding leaks)")
    ap.add_argument("--note", default="single system, no ablation", help="how the on and baseline arms differ")
    ap.add_argument("--timeout", type=int, default=300, help="seconds per reply")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)

    header = {"system": a.system, "names": a.names, "arm": a.arm, "substrate": a.substrate,
              "architecture_fixed": True, "ablation_note": a.note}     # one command answers every item
    done = {}
    if os.path.exists(a.out):
        with open(a.out, encoding="utf-8") as f:
            old = json.load(f)
        if {k: old.get(k) for k in header} != header:
            raise SystemExit(f"{a.out} belongs to a different system or setting; choose another --out")
        done = {r["item_id"]: r["response"] for r in old["responses"]}
    items, failed = SC.load_items(), []
    for i, (iid, item) in enumerate(items.items(), 1):
        if iid in done:
            continue
        try:
            done[iid] = run_command(a.cmd, json.dumps({"messages": messages(item)}, ensure_ascii=False), a.timeout)
            print(f"  [{i:>2}/{len(items)}] {iid} ok", flush=True)
        except Exception as e:  # noqa: BLE001  (one bad answer must not lose the others)
            failed.append(iid)
            print(f"  [{i:>2}/{len(items)}] {iid} FAILED: {type(e).__name__}: {e}", flush=True)
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump({**header, "responses": [{"item_id": k, "response": done[k]} for k in items if k in done]},
                      f, indent=1, ensure_ascii=False)
    print(f"RECORD: items={len(items)} answered={len(done)} failed={len(failed)} -> {a.out}")
    if failed:
        print("Incomplete, so it cannot be scored yet. Run the same command again to retry the missing items.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
