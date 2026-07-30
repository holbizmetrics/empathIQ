"""Offline tests for the variance scorer's plumbing — no IO, no model, deterministic.

WHY THIS FILE EXISTS (incident-grounded, commit de0a283):
`score_variance` stored score_one's `(scores_dict, raw_text)` TUPLE as the score, so every
later `axis in scores` lookup missed, `delta_ci` got n=0, and the CI table printed
"insufficient (n<2)" on every axis — while 66 judge calls had in fact succeeded. The noise
band the README points to for "REAL vs INDISTINGUISHABLE-FROM-NOISE" had never worked on
real data, and nothing said so: the run exited 0 with a verdict-shaped table.

The existing tests all drove the MOCK judge, whose arm returned a bare dict, so the bug
could only ever live in the real-judge branch that no test touched. These tests drive the
real-judge contract with a fake scorer, and cover the guard that turns the silent version
of this failure into a loud one.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from score_variance import (  # noqa: E402
    collect_scores, pool_deltas, usable_pair_count, check_denominator,
)

AXES = ["warmth", "boundary", "courage"]
ON, BASE = "A_full", "D_first_order_only"
CATS = [1, 2, 3]
PROMPTS = {n: {"prompt": f"situation {n}"} for n in CATS}
RECS = {(n, v): {"final_expression": f"reply {n} {v}"} for n in CATS for v in (ON, BASE)}


def good_scorer(situation, reply, run, n, variant):
    """A faithful stand-in for score_battery.score_one: returns the (dict, raw) PAIR."""
    edge = 0.10 if variant == ON else 0.0
    return {ax: 0.5 + edge for ax in AXES}, "raw judge text"


def tuple_swallowing_scorer(situation, reply, run, n, variant):
    """The DEFECT, reproduced: hand back a nested pair so the score itself is a tuple —
    the shape score_variance used to store. Every axis lookup must then miss."""
    inner = ({ax: 0.5 for ax in AXES}, "raw")
    return inner, "raw"


def erroring_scorer(situation, reply, run, n, variant):
    raise RuntimeError("judge exploded")


def test_pairs_reach_the_ci_when_the_scorer_is_unpacked():
    # The regression: with a correct scorer every (run x category) pair contributes a delta,
    # so the CI is computed from n = runs * cats -- NOT "insufficient".
    scores = collect_scores(CATS, PROMPTS, RECS, ON, BASE, 2, good_scorer)
    per_axis = pool_deltas(scores, CATS, 2, ON, BASE, AXES)
    for ax in AXES:
        assert per_axis[ax]["insufficient"] is False, f"{ax} reported insufficient on clean data"
        assert per_axis[ax]["n"] == 2 * len(CATS)
        assert per_axis[ax]["mean"] > 0


def test_the_original_bug_shape_is_caught_not_reported_as_insufficient():
    # Storing the tuple makes every lookup miss -> n=0 -> "insufficient" on every axis.
    # That is the LIE. The denominator guard must refuse it.
    scores = collect_scores(CATS, PROMPTS, RECS, ON, BASE, 2, tuple_swallowing_scorer)
    per_axis = pool_deltas(scores, CATS, 2, ON, BASE, AXES)
    assert all(per_axis[ax]["insufficient"] for ax in AXES), "precondition: the bug yields n=0"

    complaint = check_denominator(scores, usable_pair_count(scores, CATS, 2, ON, BASE, AXES))
    assert complaint is not None, "successful reads that never reached the CI must be loud"
    assert "INSTRUMENT ERROR" in complaint
    assert "succeeded" in complaint


def test_clean_data_passes_the_denominator_guard_silently():
    # The control: the guard must NOT fire on a healthy run (a check that always complains
    # is as useless as one that never does).
    scores = collect_scores(CATS, PROMPTS, RECS, ON, BASE, 2, good_scorer)
    pairs = usable_pair_count(scores, CATS, 2, ON, BASE, AXES)
    assert pairs == 2 * len(CATS)
    assert check_denominator(scores, pairs) is None


def test_a_genuinely_tiny_run_is_insufficient_and_not_an_instrument_error():
    # "insufficient" is a legitimate verdict when you really did judge fewer than 2 things.
    # The guard must tell that apart from the plumbing failure above.
    scores = collect_scores([1], PROMPTS, RECS, ON, BASE, 1, good_scorer)
    per_axis = pool_deltas(scores, [1], 1, ON, BASE, AXES)
    assert all(per_axis[ax]["insufficient"] for ax in AXES)
    assert check_denominator(scores, usable_pair_count(scores, [1], 1, ON, BASE, AXES)) is None


def test_judge_exceptions_become_error_rows_and_do_not_lose_the_run():
    scores = collect_scores(CATS, PROMPTS, RECS, ON, BASE, 1, erroring_scorer)
    assert len(scores) == len(CATS) * 2
    assert all("error" in s for s in scores.values())
    # all rows errored, so nothing is "successful but dropped" -- not an instrument error
    assert check_denominator(scores, usable_pair_count(scores, CATS, 1, ON, BASE, AXES)) is None


def test_one_armed_categories_are_skipped_without_crashing():
    partial = dict(RECS)
    del partial[(2, BASE)]          # category 2 has no baseline arm
    scores = collect_scores(CATS, PROMPTS, partial, ON, BASE, 1, good_scorer)
    per_axis = pool_deltas(scores, CATS, 1, ON, BASE, AXES)
    for ax in AXES:
        assert per_axis[ax]["n"] == len(CATS) - 1, "only the fully-scored pairs count"


def test_progress_callback_reports_every_cell():
    seen = []
    collect_scores(CATS, PROMPTS, RECS, ON, BASE, 2, good_scorer,
                   lambda done, total, run, n, v, tag: seen.append((done, total, tag)))
    assert len(seen) == 2 * len(CATS) * 2
    assert seen[-1][0] == seen[-1][1] == 2 * len(CATS) * 2
    assert {t for _d, _t, t in seen} == {"ok"}
