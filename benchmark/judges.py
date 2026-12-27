"""Where a scorer's judge comes from: a real model, any command, or an offline stand-in.

  make_judge()                                  the claude CLI
  make_judge(command="...", name="gpt-x")       any program: prompt on stdin, answer on stdout
  make_judge(mock=True)                         offline; answers in the requested JSON shape

The mock judge returns numbers made from a hash of its input. They mean nothing, but they have the
right shape, so an offline run reaches the scoring maths. (The forge's mock backend returns plain text,
which every scorer rejected, so earlier "offline dry runs" never tested the maths at all.)
"""
from __future__ import annotations
import hashlib
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "forge"))
from eer.backend import make_backend  # noqa: E402

AXES = ("frame_fit", "register_match", "format_adherence", "instruction_following",
        "restraint_appropriateness", "overall")
FAMILIES = {"claude": ("claude", "anthropic", "opus", "sonnet", "haiku", "fable"),
            "gpt": ("gpt", "openai", "codex", "chatgpt"), "gemini": ("gemini", "gemma"),
            "grok": ("grok",), "llama": ("llama",), "mistral": ("mistral", "mixtral"),
            "qwen": ("qwen",), "deepseek": ("deepseek",), "human": ("human",), "none": ("no model",)}


class MockJudge:
    name = "mock"
    model = "mock"

    def complete(self, system: str, user: str) -> str:
        def number(label: str) -> int:
            return int(hashlib.sha256(f"{system}\0{user}\0{label}".encode()).hexdigest()[:8], 16)
        if "\n\nCATEGORIES:\n" in user:
            listed = user.split("\n\nCATEGORIES:\n", 1)[1]
            cats = dict.fromkeys(re.findall(r"^(C\d+|KEY|FAIL)\b", listed, flags=re.M))
            return json.dumps({c: {"score": int(number(c) % 8 == 0) if c == "FAIL" else number(c) % 6,
                                   "why": "mock judge: this score means nothing"} for c in cats})
        if '"winner"' in system:
            return json.dumps({"winner": ("1", "2", "tie")[number("winner") % 3],
                               "why": "mock judge: this choice means nothing"})
        return json.dumps({a: round(number(a) % 101 / 100, 2) for a in AXES})


class CommandJudge:
    """Runs a command the user typed on their own machine; the shell parses it, so quoting works as usual."""
    name = "command"

    def __init__(self, command: str, model: str, timeout: int = 300):
        self.command, self.model, self.timeout = command, model, timeout

    def complete(self, system: str, user: str) -> str:
        return run_command(self.command, system + "\n\n" + user, self.timeout)


def run_command(command: str, text: str, timeout: int) -> str:
    """Text on stdin, UTF-8 answer from stdout. A failure or an empty answer is an error, never a blank reply."""
    p = subprocess.run(command, shell=True, input=text.encode("utf-8"), capture_output=True, timeout=timeout,
                       env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    out = p.stdout.decode("utf-8", errors="replace").strip()
    if p.returncode:
        raise RuntimeError(f"command exited {p.returncode}: {p.stderr.decode('utf-8', errors='replace').strip()[-300:]}")
    if not out:
        raise RuntimeError("command printed nothing")
    return out


def make_judge(mock: bool = False, model: str | None = None, command: str | None = None, name: str | None = None):
    if mock:
        return MockJudge()
    if command:
        if not name:
            raise SystemExit("--judge-cmd needs --judge-name (which model answers?)")
        return CommandJudge(command, name)
    return make_backend("claude", model=model)


def family(description: str | None) -> str | None:
    """The model family named in a free-text description; None if it names none, or more than one."""
    text = (description or "").lower()
    found = {fam for fam, words in FAMILIES.items() if any(re.search(rf"(?<![a-z]){w}", text) for w in words)}
    return found.pop() if len(found) == 1 else None


def judge_identity(judge) -> dict:
    label = getattr(judge, "model", None) or ("cli-default" if judge.name == "claude-cli" else judge.name)
    fam = "mock" if judge.name == "mock" else "claude" if judge.name == "claude-cli" else family(label)
    # results judged before isolation carry no "isolated" field, so they cannot be mixed with newer ones unnoticed
    return {"backend": judge.name, "model": label, "family": fam, "isolated": True if judge.name == "claude-cli" else None}


def family_note(judge_family: str | None, substrates: list) -> str:
    """judge/PROTOCOL.md rule 2: a judge from the system's own family tests the instrument, not the claim.
    Unknown on either side is said out loud, never assumed to be independent."""
    if judge_family == "mock":
        return ""
    fams = {family(s) for s in substrates}
    if judge_family is not None and judge_family in fams:
        return "  [same-family: instrument-only]"
    if judge_family is None or None in fams:
        return "  [family not known: treat as instrument-only]"
    return f"  [cross-family judge: {judge_family}]"
