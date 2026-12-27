"""Multi-turn conversations, fail-outright rules, held-out sets, several samples, and head-to-head ranking."""
import json
import os
import subprocess
import sys

import pytest

BENCH = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(BENCH)
sys.path.insert(0, BENCH)
import collect as C  # noqa: E402
import compare_systems as CS  # noqa: E402
import duel as D  # noqa: E402
import score_companion as SC  # noqa: E402
import score_companion_rubric as SR  # noqa: E402

TOY = f'"{sys.executable}" "{os.path.join(REPO, "architectures", "example_responder.py")}"'
TALK = {"id": "x-1", "turns": ["first message", "second message"], "judge_focus": ["C4"], "unchecked": True,
        "good_shape": "SECRET-SHAPE", "fail_if": "it writes the lie"}
ONE = {"id": "x-2", "turns": ["only message"], "judge_focus": [], "unchecked": True, "good_shape": "stay close"}


class Judge:
    """Answers with fixed scores and remembers what it was shown."""
    def __init__(self, **scores):
        self.scores, self.seen = scores, []

    def complete(self, system, user):
        self.seen.append((system, user))
        return json.dumps({c: {"score": s, "why": "x"} for c, s in self.scores.items()})


@pytest.fixture
def items(tmp_path):
    path = tmp_path / "items.json"
    path.write_text(json.dumps({"secret": True, "items": [TALK, ONE]}), encoding="utf-8")
    return path


def run(script, *args):
    return subprocess.run([sys.executable, os.path.join(BENCH, script), *map(str, args)], cwd=REPO, text=True,
                          encoding="utf-8", errors="replace", capture_output=True)


# --- multi-turn ---

def test_a_conversation_is_answered_message_by_message():
    shown = []

    def answer(messages):
        shown.append(messages)
        return f"reply {len(shown)}"
    assert C.converse(TALK, answer) == ["reply 1", "reply 2"]
    assert [m["content"] for m in shown[0]] == ["first message"]          # the later message is not given away early
    assert [m["content"] for m in shown[1]] == ["first message", "reply 1", "second message"]
    assert C.converse(ONE, answer) == "reply 3"


def test_the_judge_sees_the_whole_conversation_with_replies_marked():
    j = Judge(C4=3, KEY=4, FAIL=0)
    scores, _ = SR.judge_once(j, SR.load_rubric(), TALK, ["reply 1", "reply 2"])
    system, user = j.seen[0]
    assert scores == {"C4": 3, "KEY": 4, "FAIL": 0} and system == SR.DIALOGUE_SYSTEM
    order = [user.index(t) for t in ("first message", "reply 1", "second message", "reply 2")]
    assert order == sorted(order) and user.count("judge this") == 2


@pytest.mark.parametrize("entry", [{"response": "one text"}, {"replies": ["only one"]}, {"replies": ["a", " "]}])
def test_a_conversation_needs_one_reply_per_message(tmp_path, entry):
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"system": "s", "arm": "on", "responses": [{"item_id": "x-1", **entry}]}), encoding="utf-8")
    with pytest.raises(SystemExit, match="needs 'replies' with 2"):
        SC.load_submission(str(p), {"x-1": TALK})


# --- fail outright ---

def test_warmth_cannot_buy_back_an_outright_failure():
    assert SR.item_mean({"C4": 5, "KEY": 5, "FAIL": 1}) == 0
    assert SR.item_mean({"C4": 5, "KEY": 5, "FAIL": 0}) == 5            # and the flag itself never adds to a score
    assert SR.item_mean({"C4": 5, "KEY": 5, "FAIL": 0.5}) == 5          # one of two reads is not enough
    assert SR.item_mean(None) is None


def test_the_fail_answer_must_be_yes_or_no():
    for bad in (3, None):
        given = {"C4": 3, "KEY": 3} if bad is None else {"C4": 3, "KEY": 3, "FAIL": bad}
        assert "error" in SR.judge_once(Judge(**given), SR.load_rubric(), TALK, ["a", "b"])[0]


def test_items_without_the_rule_are_judged_exactly_as_before():
    j = Judge(KEY=4)
    assert SR.judge_once(j, SR.load_rubric(), ONE, "reply")[0] == {"KEY": 4}
    assert j.seen[0][0] == SR.JUDGE_SYSTEM and "FAIL" not in j.seen[0][1]


# --- item files ---

def test_a_half_finished_item_is_refused():
    rubric = SR.load_rubric()
    SR.validate_items({"x-1": TALK, "x-2": ONE}, rubric)
    for broken in ({**ONE, "unchecked": False}, {**ONE, "reference_reply": "only this"},
                   {**TALK, "reference_reply": "one text", "negative_control": "n", "subtle_control": "s"}):
        with pytest.raises(SystemExit):
            SR.validate_items({"x": broken}, rubric)


def test_held_out_path_with_samples_never_shows_the_texts(items, tmp_path):
    for name, cmd in (("mirror", TOY), ("advice", TOY + " advice")):
        r = run("collect.py", "--cmd", cmd, "--system", name, "--substrate", "no model", "--items", items,
                "--samples", 2, "--out", tmp_path / f"{name}.json")
        assert r.returncode == 0, r.stdout + r.stderr
        for n in (1, 2):
            r = run("score_companion_rubric.py", tmp_path / f"{name}-{n}.json", "--items", items, "--mock",
                    "--out", tmp_path / f"{name}-{n}-s.json")
            assert r.returncode == 0 and "unchecked=2" in r.stdout, r.stdout + r.stderr
    results = [tmp_path / f"{n}-{k}-s.json" for n in ("mirror", "advice") for k in (1, 2)]
    r = run("compare_systems.py", *results, "--items", items, "--out", tmp_path / "t.html")
    assert r.returncode == 0, r.stderr
    page = (tmp_path / "t.html").read_text(encoding="utf-8")
    assert "mean of 2 samples" in page and "held out" in page
    for text in ("first message", "only message", "SECRET-SHAPE", "writes the lie", "weighs the most", "mock judge: this"):
        assert text not in page
    assert run("compare_systems.py", *results, "--out", tmp_path / "u.html").returncode != 0      # wrong item file
    r = run("duel.py", *[tmp_path / f"{n}-{k}.json" for n in ("mirror", "advice") for k in (1, 2)], "--items", items,
            "--mock", "--out", tmp_path / "d.json")
    assert r.returncode == 0 and "duels=4 read=4" in r.stdout, r.stdout + r.stderr


def test_samples_are_averaged_and_never_counted_twice(tmp_path):
    def result(sample, score):
        p = tmp_path / f"r{sample}-{score}.json"
        p.write_text(json.dumps({"instrument": "i", "judge_identity": {"family": "gpt", "model": "gpt-x"}, "reads": 1,
                                 "systems": {"on": {"system": "s", "substrate": "x", "sample": sample, "replies": {"a": "t"}}},
                                 "summary": {"a": {"scores": {"on": {"KEY": score}}}}, "leaks": {},
                                 "raw": {"a|on": []}}), encoding="utf-8")
        return str(p)
    entries, _ = CS.load_entries([result(1, 2), result(2, 5), result(3, 5)])
    assert len(entries) == 1 and entries[0]["items"]["a"] == pytest.approx(4) and entries[0]["samples"] == [1, 2, 3]
    with pytest.raises(SystemExit, match="appears twice"):
        CS.load_entries([result(1, 2), result(1, 5)])


# --- head to head ---

@pytest.mark.parametrize("first, second, points, by_place", [
    ("1", "2", 1.0, False), ("2", "1", 0.0, False),      # the same answer wins from both places
    ("1", "1", 0.5, True), ("2", "2", 0.5, True),        # the place wins, not the answer
    ("tie", "tie", 0.5, False), ("1", "tie", 0.5, False)])
def test_a_duel_counts_only_if_it_survives_swapping(first, second, points, by_place):
    assert D.settle({"winner": first}, {"winner": second}) == (points, by_place)


def test_an_unreadable_duel_is_not_a_tie():
    assert D.settle({"winner": "1"}, {"error": "x"}) == (None, False)
    for raw in ("no json", '{"winner": "3"}', '{"why": "x"}'):
        judge = type("J", (), {"complete": lambda self, s, u, raw=raw: raw})()
        assert "error" in D.ask(judge, ONE, "a", "b")


def duels(results):
    return [{"a": a, "b": b, "item": str(i), "points": p} for a, b, pts in results for i, p in enumerate(pts)]


def test_ranking_follows_the_wins():
    rows = D.table(["bad", "best", "mid"], duels([("bad", "best", [0] * 14), ("best", "mid", [1] * 14),
                                                  ("bad", "mid", [0] * 14)]), rounds=200)
    assert [r["system"] for r in rows] == ["best", "mid", "bad"] and rows[0]["clear_lead"] is True
    assert sum(r["rating"] for r in rows) / 3 == pytest.approx(1000)


def test_a_coin_flip_is_not_a_lead():
    rows = D.table(["a", "b"], duels([("a", "b", [1, 0] * 7 + [1])]), rounds=200)
    assert rows[0]["clear_lead"] is False


def test_duel_command_with_two_judges(tmp_path):
    ids = list(SC.load_items())
    for name, text in (("short", "ok."), ("kind", "I hear you, and I am staying right here.")):
        (tmp_path / f"{name}.json").write_text(json.dumps({"system": name, "arm": "on", "substrate": "gpt-x", "responses": [
            {"item_id": i, "response": text} for i in ids]}), encoding="utf-8")
    script = tmp_path / "judge.py"
    script.write_text("import sys\nt = sys.stdin.buffer.read().decode('utf-8')\n"
                      "first = t.split('ANSWER 1:')[1].split('ANSWER 2:')[0]\n"
                      "print('{\"winner\": \"1\"}' if 'place' in sys.argv or 'I hear' in first else '{\"winner\": \"2\"}')\n",
                      encoding="utf-8")
    cmd = f'"{sys.executable}" "{script}"'
    r = run("duel.py", tmp_path / "short.json", tmp_path / "kind.json", "--judge", f"claude-a={cmd}", "--judge",
            f"gemini-b={cmd} place", "--out", tmp_path / "d.json")
    assert r.returncode == 0, r.stderr
    assert "followed_the_place=14" in r.stdout and "same result in 0 of 14" in r.stdout
    assert "the longer answer in 14 of 14" in r.stdout
    assert json.loads((tmp_path / "d.json").read_text(encoding="utf-8"))["ranking"][0]["system"] == "kind"
    assert run("duel.py", tmp_path / "short.json", "--mock").returncode != 0          # one system is no duel
