# Changelog

All notable changes to empathIQ are documented here. Versions are git tags;
format loosely follows [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Fixed
- **Test pipeline, properly:** the companion and leak-scan checks are now separate tests, so a failure is reported
  by name. A guard test rejects any test file that exits while being loaded. The suite also runs on Windows.

- **Runs are isolated from your own Claude Code setup.** Until now every real call through the `claude` CLI also
  loaded the personal instructions, memory, hooks and tools of whoever ran it, for the replies and for the judge.
  Real results made before this change are not clean measurements of a system.
- **Offline runs test the scoring.** The mock judge returned plain text, which every scorer rejected, so dry runs
  never reached the scoring maths. On a fresh clone the offline scorecard also scored nothing and reported success;
  it now reads the mock battery, and finding no outputs is an error.
- The submission validator accepts companion submissions. It used to reject every one of them.
- The "same-family" label depends on the judge and the declared substrate instead of being printed on every run.
- The README no longer says that human ratings anchor the moral-courage scores; they do not exist yet.

### Added
- **Scoring for any system:** `collect.py` asks a system the companion items, `score_companion_rubric.py` scores one
  system without an ablation, and `compare_systems.py` puts scored systems in one table with the judge's reasons.
  The table is a preview, not a highscore.
- **Conversations with several messages:** the system answers each one, and the judge scores the whole conversation.
- **Fail-outright rules** (`fail_if`): a mistake that warmth cannot make up for sets the item to 0.
- **Head-to-head ranking** (`duel.py`): every pair judged in both orders, by one or more judges, with an interval.
- **Several replies per system** (`collect.py --samples`) and **other item files** (`--items`), including held-out sets
  whose texts never appear on the comparison page. The public items do not use the new item fields yet.
- **Any judge:** `--judge-cmd` and `--judge-name` let another model judge companion mode.
- A pre-push hook that runs the tests first (`git config core.hooksPath .githooks`), and a test badge in the README.

## [0.2.0] — 2026-12-23

Companion mode, stricter blinding and an easier first run. **Still an instrument, not a result:** the
cross-family blind-judge run is prepared and pre-registered, but it has not been run.

### Added
- **Companion mode**: 14 first-person items, each with a reference reply and two bad replies (one blatant,
  one subtle), scored on the C1–C10 rubric plus a per-item key (`score_companion_rubric.py`) or on the five
  competence axes (`score_companion.py`).
- **Empathy-blind check** (`stupid_judges.py`): shows which items a rule like "prefer the longer reply" can pass.
- **Leak scan** (`leak_scan.py`): flags replies that reveal which system wrote them, in all three single-judge
  scorers. Submissions can list the names their system uses for itself.
- **Length comparison** in `score_cross_family.py`: how often the winner is simply the longer reply.
- **Pre-registration** of the cross-family run (`runs/PREREG-2026-12-23-cross-family-run.md`).
- HTML scorecard report (`report_html.py`), four more personalities, comparisons across personalities.
- A `variants` command, and a guided walkthrough offered when the CLI starts without a command.
- A release pipeline: pushing a version tag runs the tests, then publishes the release.

### Fixed
- **Blinding:** the packet builder used a public default seed, so anyone could rebuild the A/B mapping. Each
  build now draws a secret seed. The packet of 20 December is superseded.
- The noise band discarded every judge read and always reported "insufficient".
- Submissions with a duplicate, missing or empty answer are refused instead of being silently accepted.
- Battery scorecards record which judge produced each score.
- The test pipeline had been failing since 9 December: two test files ended the run while being loaded.

### Known limitations
- No cross-family result yet, and the judge has not been compared with human ratings.
- In 12 of the 14 companion items the reference reply is longer than both bad replies, so length alone passes
  the check there.
- There are few multi-turn items, and none that test for warm but manipulative replies.
- The limits listed under 0.1.0 still apply.

## [0.1.0] — 2026-06-29

First tagged release. **This releases the validated measuring instrument, not a result** — the
headline cross-family blind-judge run is deferred by design (see README → *Known limitations*).

### The instrument
- **The forge** — 16 composable empathy blocks wired into a graph, runnable + ablatable
  (`empathiq.py run` / `ab`). The ablation harness *is* the benchmark's architecture-on/off comparison.
- **11 empathy-interaction categories** + eliciting prompts (`benchmark/prompts.json`).
- **Rubric** — C1–C9 capability categories + C10 empathy-as-moral-courage, scored as its own
  relational×boundary dimension (not a deduction from warmth).
- **Judge-first scoring** — single judge, 3-judge panel, and a blind randomized **cross-family
  judge packet** (`make_cross_family_packet.py` / `score_cross_family.py`). Self-scores are always
  labelled preliminary, never the headline.

### Instrument rigor (the flip-gate)
- **Signal-vs-noise layer** (`benchmark/ci.py` + `score_variance.py`) — bootstrap 95% CI + effect
  size on the on-vs-baseline delta; a result reads REAL vs INDISTINGUISHABLE-FROM-NOISE. A single
  judge reading (n<2) reads INSUFFICIENT, never a result.
- **Ablation paths validated** — every `no_<X>` / `only_<X>` path emits cleanly
  (`forge/ablate.py --validate`).
- **Pre-registration** — top-level thesis direction + the Mira frame-break item, both frozen with
  git timestamps before any judge run.

### Known limitations (accepted + documented — see README)
- No external cross-family result yet (deferred, not dropped).
- C10 moral-courage anchors await blind human ratification.
- Ablation deltas are order-confounded (wildcard reads); fix deferred (it changes outputs).
- The noise band does not yet cover generation variance.

### Meta
- MIT licensed. Offline CI (`pytest -q`, mock/synthetic only — no API key) green.
