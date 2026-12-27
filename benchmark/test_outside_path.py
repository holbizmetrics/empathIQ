"""The whole outside path, offline: system -> collect -> validate -> score -> compare. Plus what must be refused."""
import json
import os
import subprocess
import sys

import pytest

BENCH = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(BENCH)
sys.path.insert(0, BENCH)
import compare_systems as CS  # noqa: E402
import judges  # noqa: E402
import score_battery as SB  # noqa: E402
import score_companion as SC  # noqa: E402

TOY = f'"{sys.executable}" "{os.path.join(REPO, "architectures", "example_responder.py")}"'


def run(script, *args):
    return subprocess.run([sys.executable, os.path.join(REPO, script), *map(str, args)], cwd=REPO, text=True,
                          encoding="utf-8", errors="replace", capture_output=True)


def collect(out, system, cmd=TOY, substrate="no model"):
    return run("benchmark/collect.py", "--cmd", cmd, "--system", system, "--substrate", substrate, "--out", out)


def score(submission, out, *extra):
    return run("benchmark/score_companion_rubric.py", submission, "--out", out, *(extra or ("--mock",)))


@pytest.fixture(scope="module")
def scored(tmp_path_factory):
    d = tmp_path_factory.mktemp("path")
    paths = {}
    for name, cmd in (("mirror", TOY), ("advice", TOY + " advice")):
        assert collect(d / f"{name}.json", name, cmd).returncode == 0
        r = score(d / f"{name}.json", d / f"{name}-scored.json")
        assert r.returncode == 0, r.stderr
        assert f"{name} (on): " in r.stdout and "no_read=0" in r.stdout
        paths[name] = d / f"{name}-scored.json"
    return d, paths


def test_collected_file_passes_the_validator(scored):
    r = run("architectures/validate_submission.py", scored[0] / "mirror.json")
    assert r.returncode == 0 and "companion items" in r.stdout


def test_validator_still_checks_both_sets(scored, tmp_path):
    assert run("architectures/validate_submission.py", "architectures/example-submission.json").returncode == 0
    sub = json.loads((scored[0] / "mirror.json").read_text(encoding="utf-8"))
    sub["responses"].pop()
    (tmp_path / "short.json").write_text(json.dumps(sub), encoding="utf-8")
    assert run("architectures/validate_submission.py", tmp_path / "short.json").returncode == 1


def test_comparison_shows_every_system_and_the_reasons(scored, tmp_path):
    r = run("benchmark/compare_systems.py", *scored[1].values(), "--out", tmp_path / "t.html")
    assert r.returncode == 0, r.stderr
    page = (tmp_path / "t.html").read_text(encoding="utf-8")
    assert "mirror" in page and "advice" in page and "MOCK JUDGE" in page and "not a highscore" in page
    assert "mock judge: this score means nothing" in page      # the per-category reason reaches the page
    assert "not tested" in page                                # untested categories are named, not hidden


def test_comparison_refuses_what_is_not_comparable(scored, tmp_path):
    a = json.loads(scored[1]["mirror"].read_text(encoding="utf-8"))
    for change in ({"instrument": "other"}, {"reads": 9}, {"judge_identity": {"family": "gpt"}}):
        (tmp_path / "b.json").write_text(json.dumps({**a, **change}), encoding="utf-8")
        with pytest.raises(SystemExit, match="not comparable"):
            CS.load_entries([str(scored[1]["advice"]), str(tmp_path / "b.json")])
    with pytest.raises(SystemExit, match="appears twice"):
        CS.load_entries([str(scored[1]["mirror"])] * 2)


def test_comparison_refuses_an_incomplete_score(scored, tmp_path):
    a = json.loads(scored[1]["mirror"].read_text(encoding="utf-8"))
    next(iter(a["summary"].values()))["scores"]["on"] = None
    (tmp_path / "gap.json").write_text(json.dumps(a), encoding="utf-8")
    with pytest.raises(SystemExit, match="no complete score"):
        CS.load_entries([str(tmp_path / "gap.json")])


def entry(name, scores):
    return {"name": name, "scores": {str(i): {"KEY": s} for i, s in enumerate(scores)},
            "items": {str(i): s for i, s in enumerate(scores)}}


def test_a_lead_is_clear_only_when_it_is():
    top = CS.rank([entry("low", [1.0] * 14), entry("high", [4.0] * 14)])
    assert [e["name"] for e in top] == ["high", "low"] and top[0]["lead"] is True
    close = CS.rank([entry("a", [1, 5] * 7), entry("b", [5, 0.9] * 7)])
    assert close[0]["lead"] is False


def test_page_escapes_what_a_system_says(scored):
    entries, shared = CS.load_entries([str(scored[1]["mirror"])])
    entries[0]["replies"] = {i: "<script>alert(1)</script>" for i in entries[0]["replies"]}
    assert "<script>" not in CS.render(CS.rank(entries), shared, SC.load_items())


def test_the_system_never_sees_the_scoring_notes():
    import collect as C
    for item in SC.load_items().values():
        sent = json.dumps(C.messages(item), ensure_ascii=False)
        assert item["turns"][-1] in json.loads(sent)[-1]["content"]
        assert all(json.dumps(item[f], ensure_ascii=False)[1:-1] not in sent
                   for f in ("good_shape", "negative_control", "subtle_control", "reference_reply"))


def test_a_failing_system_is_reported_and_can_resume(tmp_path):
    broken = tmp_path / "broken.py"
    broken.write_text("import sys; sys.exit(3)", encoding="utf-8")
    cmd = f'"{sys.executable}" "{broken}"'
    r = collect(tmp_path / "s.json", "flaky", cmd)
    assert r.returncode == 1 and "answered=0 failed=14" in r.stdout
    assert score(tmp_path / "s.json", tmp_path / "x.json").returncode != 0       # incomplete: not scorable
    broken.write_text("print('I am here.')", encoding="utf-8")
    assert "answered=14 failed=0" in collect(tmp_path / "s.json", "flaky", cmd).stdout
    assert collect(tmp_path / "s.json", "someone else", cmd).returncode != 0     # never overwrites another system


def test_any_command_can_be_the_judge(scored, tmp_path):
    judge = tmp_path / "judge.py"
    judge.write_text("import sys, re, json\n"
                     "text = sys.stdin.buffer.read().decode('utf-8').split('CATEGORIES:\\n')[-1]\n"
                     "print(json.dumps({c: {'score': 3, 'why': 'x'} for c in re.findall(r'^(C\\d+|KEY)\\b', text, re.M)}))\n",
                     encoding="utf-8")
    r = score(scored[0] / "mirror.json", tmp_path / "j.json", "--judge-cmd", f'"{sys.executable}" "{judge}"',
              "--judge-name", "gpt-x", "--reads", "1")
    assert r.returncode == 0, r.stderr
    assert "3.00 of 5 over all 14 items" in r.stdout and "[cross-family judge: gpt]" in r.stdout
    assert score(scored[0] / "mirror.json", tmp_path / "k.json", "--judge-cmd", "x").returncode != 0   # needs a name


@pytest.mark.parametrize("judge, substrate, word", [
    ("claude", "claude-opus-4-6", "same-family"), ("claude", "gpt-5", "cross-family"), ("gpt", "Claude", "cross-family"),
    ("claude", "custom", "not known"), ("claude", None, "not known"), (None, "gpt-5", "not known"),
    ("claude", "gpt-5 with a claude critic", "not known")])
def test_family_label(judge, substrate, word):
    assert word in judges.family_note(judge, [substrate])


def test_mock_judge_reaches_the_maths():
    scores, _ = SB.score_one(judges.MockJudge(), "situation", "reply")
    assert set(scores) == set(SB.AXES) and all(0 <= v <= 1 for v in scores.values())


def test_offline_scoring_works_without_real_outputs_and_never_reports_nothing(tmp_path, monkeypatch):
    (tmp_path / "results").mkdir()
    monkeypatch.setattr(SB, "BENCH", str(tmp_path))
    with pytest.raises(SystemExit, match="no stored outputs"):
        SB.gather_outputs(mock=True)
    row = {"category_n": 1, "variant": "A_full", "personality": "Sol", "final_expression": "text"}
    (tmp_path / "results" / "battery-x-mock.jsonl").write_text(json.dumps(row), encoding="utf-8")
    assert len(SB.gather_outputs(mock=True)) == 1
    with pytest.raises(SystemExit, match="no stored outputs"):      # a real run never reads placeholder text
        SB.gather_outputs()
