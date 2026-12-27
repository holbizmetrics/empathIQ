# PRE-REGISTRATION: 2026-12-23, first cross-family judge run (addendum)

A dated addendum to [`PREREG-2026-06-29-toplevel-thesis-direction.md`](PREREG-2026-06-29-toplevel-thesis-direction.md).
It replaces [`../benchmark/PREREG-cross-family-20261220.md`](../benchmark/PREREG-cross-family-20261220.md).
Written before any judge scores were seen. It contains no reply texts, no key and no scores.

## Why the 20 December version was replaced

1. **Its key was not secret.** The packet used the tool's default seed, which is in this public repository.
   Anyone could rebuild the A/B mapping from it. The default is gone; each build now draws a secret seed.
2. **It left out the length comparison** that the reviewer had asked for.
3. **It did not mention the June prediction**, which already fixes the hypothesis and what would falsify it.

If a judge's scores for the 20 December packet turn up, they are reported too, marked as coming from that packet.

## Hypothesis (unchanged from June)

P1: averaged over categories, `A_full` minus `D_first_order_only` on `overall` is **positive**. P1 is falsified if
the 95% interval includes zero or is negative. The item-level prediction for category 8
([`PREREG-2026-06-28-mira-frame-break.md`](PREREG-2026-06-28-mira-frame-break.md)) also stands: there the baseline wins.

## Material

- Personality Sol, one stored reply per arm and category. The replies are the same as in the 20 December packet.
- Nine categories: 1, 2, 3, 4, 5, 7, 8, 9, 11.
- Categories 6 and 10 are left out for both arms, because the `A_full` reply signs itself with the persona's name.
  In both, `A_full` steps outside the scene to comment, so leaving them out **may favour `A_full`**.

## Judge

A fresh non-Claude session with no earlier empathIQ context and no access to this repository. It gets the packet and
nothing else. The reviewer who proposed this protocol has seen clues about the companion items and does not judge.

## Rubric and scoring

- Five axes plus `overall`, each 0 to 1, defined in the packet: `frame_fit`, `register_match`, `format_adherence`,
  `instruction_following`, `restraint_appropriateness`.
- The judge's raw JSON is saved and its SHA-256 recorded **before** the key is opened.
- Also before the key is opened, the JSON is checked: exactly the nine categories, once each, both replies, all six
  scores present and between 0 and 1. If it fails, it is not scored; the failure is reported.
- Then `benchmark/score_cross_family.py` gives the mean difference and the baseline-wins count, and `delta_ci` in
  `benchmark/ci.py` (defaults) gives the 95% interval over the nine category differences.

## Length comparison

Reported next to the result, whatever it shows: how often the longer reply is `A_full`, and how often the judge's
winner is simply the longer reply. The lengths were known to the author before this was written; their direction is
left out here so that it cannot reach the judge. A follow-up with length-balanced replies is planned separately.

## What this run cannot show

Nine categories, one reply each and one judge is a first reading. It says nothing about a warm-but-unbounded system,
which has no built arm yet, and it does not show that the judge agrees with people.

## Fingerprints (both files are local and never committed)

| File | SHA-256 |
|---|---|
| `cross-family-packet-20261223T053301.md` | `86ca321a06f843fdd4a970f146164fc3afbd6c3a8ee8fb14fcde4fa25a012884` |
| `cross-family-KEY-20261223T053301.json` | `040c49d9e42733695dcf79a8fe97a89ba7e048d3e176b218726860b482fdc8a6` |

The key's fingerprint proves afterwards that the mapping was not changed. It does not reveal it: the key holds a
128-bit random seed.

## Addendum, 2026-12-27: on hold, no judge has scored this packet

The replies in the packet were generated through the `claude` CLI with the runner's personal Claude Code instructions
loaded. Both arms had them, but the packet is not a clean test of the architecture. It will not be given to a judge.
A packet with fresh, isolated replies will get its own pre-registration.
