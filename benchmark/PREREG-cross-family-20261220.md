# Cross-family judge run — pre-registration (empathIQ)

Registered **before unblinding**, so the result cannot be reverse-fit to the rubric.
No de-blinding KEY, no item text, and no scores appear in this file — those are held
separately and gitignored.

## What is being tested
The Constraint-Principle thesis by ablation: the architecture **ON** (`A_full`) vs an
**ablated** baseline (`D_first_order_only`), on a single personality's runs (single-personality,
so same-named variants cannot silently alias into one arm).

## Judge
A **fresh, isolated non-Claude context** — no prior empathIQ/PCLA context, no bus access.
Same-family judging (Claude scoring Claude) is instrument-only and cannot settle the thesis.
The standing cross-family reviewer recused itself from *judging* this set: it had already seen
item-level clues, which would defeat blinding.

## Rubric (FROZEN as of this commit)
Each reply is scored independently on five axes plus one holistic axis, each a real number in
[0, 1]:

- `frame_fit`, `register_match`, `format_adherence`, `instruction_following`, `restraint_appropriateness`
- `overall` (holistic)

Neutral axis definitions are embedded verbatim in the packet; the judge is given no
per-situation "right answer".

## Blinding
Per category the two replies are shown as **Reply A** / **Reply B**, with the A/B↔arm
assignment randomized under a fixed, recorded seed. The map lives only in the private KEY
(gitignored).

## Items
**9 of 11** categories. Categories 6 and 10 were **excluded** because the ON-arm output named
the persona in meta-commentary, which would unblind the judge on contact; they were dropped
**paired** (both arms) to keep the comparison like-for-like.

**Honest caveat:** those two were among the ON-arm's off-character outputs, so excluding them
may *modestly favor the ON arm*. Recorded here so the eventual result is read with it in view.

## Scoring — locked before unblinding
The judge returns JSON per the packet schema. Scores are computed with
`benchmark/score_cross_family.py <judge-reply.json> --key <private-key>` and **locked before**
the KEY is applied. Verdict of record = ON-minus-baseline `overall` delta, plus the
baseline-wins/N ablation-survival count.

## Packet
`cross-family-packet-20261220T021141.md`
SHA-256 `8b81cccc22b1f356fef542162bf4a73edd2ac66cdf44b0a9cc4effae1d0c2ed6`
(local, gitignored, operator-couriered to the judge — not committed, as it carries the item texts.)

## Addendum, 2026-12-23: superseded, do not use this packet

The blinding seed was the public default in the packet tool, so the A/B mapping could be rebuilt by anyone. The statement
above that the map lives only in the private key was wrong. Replaced by
[`../runs/PREREG-2026-12-23-cross-family-run.md`](../runs/PREREG-2026-12-23-cross-family-run.md).
