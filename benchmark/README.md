# Benchmark harness

This directory holds the **runnable** EmpathiQ benchmark: the 11 empathy-interaction
categories (`empathy-categories.md`), one eliciting prompt per category
(`prompts.json`), and the scripts that run an architecture across them and score the
results.

The unit of evaluation is the **architecture** (see the repo README): the headline
comparison is an *ablation* — the same base model with the architecture on (`A_full`,
16 blocks) vs. off (`D_first_order_only`, 4 blocks).

## The flow

```bash
# 1. RUN — push the 11 category prompts through the architecture variants.
#    Grading is DEFERRED by design: this collects outputs to observe, it does not score them.
python benchmark/run_battery.py --mock                 # full battery, offline, instant (dry-run)
python benchmark/run_battery.py                          # real, via the claude CLI (no API key)
python benchmark/run_battery.py --only ethical_not_knowing --variants A_full,D_first_order_only
#    -> writes benchmark/results/battery-<stamp>-<mock|real>.jsonl

# 2. SCORE — judged competence scorecard over the stored real outputs (single LLM judge).
python benchmark/score_battery.py --mock               # offline structure dry-run
python benchmark/score_battery.py                       # real judge over the stored outputs
#    -> writes benchmark/results/scorecard-<stamp>-<...>.jsonl

# 3. PANEL — three variant-blind judges with different framings, as a tie-breaker pass
#    (neutral / depth-valuing / directness-valuing) when the single judge is ambiguous.
python benchmark/score_panel.py                         # 3 x N judge calls

# 4. CROSS-FAMILY + NOISE BAND — the headline path (an external judge, with a CI).
#    Build a blind, randomized packet to hand a NON-Claude judge, de-blind it, and put a
#    confidence interval on the delta so a result reads REAL vs INDISTINGUISHABLE-FROM-NOISE.
python benchmark/make_cross_family_packet.py --on A_full --baseline D_first_order_only
#    -> writes a packet (hand to the outside judge) + a sealed, git-ignored key
#    Add --personality <name> when stored batteries mix personalities (it refuses the silent
#    alias otherwise), and it refuses to build if any output text would unblind the judge
#    (arm/personality name leaked inside a reply).
python benchmark/score_cross_family.py                  # de-blind -> on-minus-baseline delta + inter-rater
python benchmark/score_variance.py --runs 5             # bootstrap 95% CI + effect size on the delta
python benchmark/score_variance.py --mock               # offline synthetic-judge dry-run (shows the shape)
```

`run_battery.py` defaults to the public demo persona **`sol`**. Real runs are many
`claude` CLI calls (each block is one call), so scope with `--only` / `--variants`
before going wide. Run artifacts land in `results/` and are git-ignored (regenerated,
not source).

## Companion mode: score any system

The flow above tests the built-in engine. Companion mode scores **any** system on 14 first-person conversations
(`companion-items.json`), each with a known-good reply and two bad ones to check the judge:

```bash
# 1. COLLECT: your system is any command that reads JSON messages on stdin and prints its reply
python benchmark/collect.py --system "my-system v1" --substrate "gpt-x" --cmd "python my_system.py" --out mine.json
#    no system yet? try the toy one: --substrate "no model" --cmd "python architectures/example_responder.py"

# 2. CHECK the file
python architectures/validate_submission.py mine.json

# 3. SCORE it (add --mock for an offline dry run; any other judge: --judge-cmd "..." --judge-name gpt-x)
python benchmark/score_companion_rubric.py mine.json --out mine-scored.json

# 4. COMPARE scored systems in one table, with the judge's reasons for every score
python benchmark/compare_systems.py mine-scored.json other-scored.json
```

The table is a **preview, not a highscore**: the judge has not been compared with human ratings, and of the ten
rubric categories the 14 items test only six, moral courage with a single item.

### Head to head

Picking the better of two answers is easier than giving a number, so duels can separate systems whose scores are close:

```bash
python benchmark/duel.py mine.json other.json third.json
python benchmark/duel.py mine.json other.json --judge "gpt-x=my-judge-command" --judge "gemini-y=other-command"
```

Each pair is judged twice with the places swapped, and a choice that only follows the place counts as a tie. The output
says how often judges agree and how often the winner was simply the longer answer.

### Several replies per system

`collect.py --samples 3` asks everything three times. `compare_systems.py` averages the samples per item, and `duel.py`
lets sample 1 meet sample 1, and so on.

### Your own or a held-out item set

All companion tools take `--items FILE`. The format is that of `companion-items.json`, with these additions:

| Field | Meaning |
|---|---|
| `"turns": ["...", "..."]` | Several messages: the system answers after each one, and the judge scores the whole conversation. Write later messages so that they make sense whatever the system said before. |
| `"fail_if": "..."` | A mistake that warmth cannot make up for. If more than half of the reads say it happened, the item scores 0. |
| `"unchecked": true` | The item has no reference and controls, so it cannot be used to check the judge. |
| `"secret": true` (top level) | Held out: the comparison page shows scores, but no conversations, replies or reasons. |

Keep a held-out file outside this repository, and remember that its texts still go to the systems and judges you run. The
result files contain them too.

Every `--mock` run uses a stand-in judge whose numbers are made from a hash. It proves the wiring; it says nothing
about a system.

## Two metric tiers (the honest part)

- **Mechanical** (`nodes_run`, `latency_ms`, `final_chars`, hashes) — measured from the
  run, no model in the loop. `run_battery.py` emits only these.
- **Judged** (`frame_fit`, `register_match`, `format_adherence`, `instruction_following`,
  `restraint_appropriateness`, `overall`) — produced by an LLM judge and always labelled
  `llm-judge-single` / `llm-judge-panel` (noisy by design; a single judge is never
  treated as ground truth).

Two disciplines are baked into the scorers:
- **Variant-blind** — the judge sees only `(situation, reply)`, never which architecture
  produced it (leak-line discipline: conclusions must not enter the judge's prompt).
- **Noise-honest** — every score carries its source; we do not pretend one judge is truth.

## What is deliberately *not* here (held out)

For benchmark integrity and IP, some pieces live only in the private research repo and
are **never published** — publishing them would let a submitter game the benchmark:

- **C10 (moral-courage) anchor exemplars** and the **cross-family judge key** — the
  scorers read these from local files at scoring time; they are not in this public repo.
- The **cross-family judge RUN itself** — the *tooling* ships (step 4: packet builder, the
  de-blinding scorer, the CI), but the actual scoring by a non-Claude model is run by the
  operator, against the held-out key. The shipped harness lets you *build the packet and
  score a returned one*; it does not bundle a non-Claude model.

So this repo lets you *run and score* the benchmark; the held-out key + the external judge
run stay operator-side by design.
