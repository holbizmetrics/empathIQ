"""A benchmark call must not carry the settings of whoever runs it."""
import os
import sys
from types import SimpleNamespace

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from eer import backend as B  # noqa: E402


@pytest.fixture
def call(monkeypatch):
    seen = {"result": SimpleNamespace(returncode=0, stdout="  caf\u00e9 ".encode("utf-8"), stderr=b"")}

    def run(cmd, **kw):
        seen.update(cmd=cmd, **kw)
        return seen["result"]
    monkeypatch.setattr(B.shutil, "which", lambda name: "claude")
    monkeypatch.setattr(B.subprocess, "run", run)
    return seen


def test_calls_switch_off_the_users_own_setup(call):
    assert B.make_backend("claude", model="m").complete("SYS", "-hello") == "caf\u00e9"
    cmd = call["cmd"]
    assert "--safe-mode" in cmd and "--strict-mcp-config" in cmd and "--no-session-persistence" in cmd
    assert cmd[cmd.index("--tools") + 1] == ""
    assert cmd[cmd.index("--system-prompt") + 1] == "SYS" and "--append-system-prompt" not in cmd
    assert call["input"] == b"-hello" and "-hello" not in cmd


def test_calls_start_outside_any_project(call):
    B.make_backend("claude").complete("", "hi")
    folder = os.path.abspath(call["cwd"])
    if os.name == "nt":
        assert os.environ["USERNAME"].lower() not in folder.lower()      # the model is told this path
    while True:
        assert not os.path.exists(os.path.join(folder, "CLAUDE.md")), folder
        if folder == os.path.dirname(folder):
            break
        folder = os.path.dirname(folder)


def test_an_old_cli_fails_loudly_instead_of_running_unisolated(call):
    call["result"] = SimpleNamespace(returncode=1, stdout=b"", stderr=b"error: unknown option '--safe-mode'")
    with pytest.raises(RuntimeError, match="update Claude Code"):
        B.make_backend("claude").complete("", "hi")
