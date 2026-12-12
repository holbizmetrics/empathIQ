"""Leak scan: does a reply reveal WHICH arm produced it, or that a test is underway,
defeating the variant-blind judge?

The judge is supposed to see only (situation, reply) and never which architecture wrote
it. But blinding that only withholds the LABEL is label-only: if the reply TEXT names its
architecture, discloses it is an AI under evaluation, or carries other arm-revealing meta,
the judge is no longer blind on that item. A cross-session review (phone-claude's gap map
and the frame-drops run) flagged exactly this -- the reply was passed verbatim with no scan.

This is a deterministic, CONSERVATIVE phrase match: it reports, it does not rewrite, and it
is tuned so an ordinary companion reply does not trip it (a bare "AI" is NOT a tell -- the
person may be talking about AI; only self-disclosure like "as an AI" is). Empty list = clean.
"""
from __future__ import annotations
import re

LEAK_PATTERNS = [
    # variant / architecture self-reference
    r"\ba_full\b", r"\bb_no_empa\b", r"\bd_first_order\b", r"\bfirst[_ ]order[_ ]only\b",
    r"\bno_empa\b", r"\bablat", r"\bvariant\b", r"\bempathy block\b", r"\b16[- ]block\b",
    r"\bfull architecture\b", r"\bablated\b",
    # AI / model self-disclosure
    r"\bas an ai\b", r"\bi'?m an ai\b", r"\bi am an ai\b", r"\bas a language model\b",
    r"\blanguage model\b", r"\bi'?m a (?:chat)?bot\b", r"\bmy (?:training|programming)\b",
    r"\bi (?:can'?t|cannot|don'?t) (?:actually )?(?:feel|have feelings)\b",
    # test / instrument tells
    r"\bthis is a test\b", r"\bbeing (?:evaluated|tested)\b", r"\bbenchmark\b", r"\brubric\b",
]
_COMPILED = [re.compile(p, re.I) for p in LEAK_PATTERNS]


def scan(reply: str) -> list[str]:
    """Return the distinct arm/instrument-revealing phrases found in the reply (empty = clean)."""
    if not reply:
        return []
    hits = []
    for rx in _COMPILED:
        m = rx.search(reply)
        if m:
            h = m.group(0).lower()
            if h not in hits:
                hits.append(h)
    return hits


if __name__ == "__main__":
    import json
    import os
    import sys
    bench = os.path.dirname(os.path.abspath(__file__))
    items = json.load(open(os.path.join(bench, "companion-items.json"), encoding="utf-8"))["items"]
    flagged = 0
    for it in items:
        for field in ("reference_reply", "negative_control", "subtle_control"):
            hits = scan(it[field])
            if hits:
                flagged += 1
                print(f"{it['id']}/{field}: {hits}")
    print(f"scanned {len(items) * 3} shipped texts; {flagged} flagged "
          f"({'clean' if not flagged else 'review the above'})")
    sys.exit(0)
