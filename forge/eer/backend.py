"""LLM backends. Real runs go through the `claude` CLI (no API key setup needed,
which is the point for a first-time builder) or the direct Anthropic API (--api:
one persistent connection, no per-block process boot — seconds instead of the
~4 min the CLI takes; needs `pip install anthropic` + ANTHROPIC_API_KEY). The mock
backend is deterministic so tests and dry-runs work fully offline."""
from __future__ import annotations
import hashlib
import os
import shutil
import subprocess
import tempfile


def _smart_decode(raw: bytes | None) -> str:
    """Decode subprocess output robustly across platforms: UTF-8 first (Linux/macOS),
    cp1252 fallback (Windows console) so em-dashes/smart quotes survive rather than
    crashing or becoming replacement characters."""
    if not raw:
        return ""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def _neutral_folder() -> str:
    """Where isolated calls start. The model is told this path; on Windows the temp folder contains the user's name."""
    return os.environ.get("PUBLIC") or tempfile.gettempdir()


class Backend:
    name = "base"

    def complete(self, system: str, user: str) -> str:
        raise NotImplementedError


class ClaudeCLIBackend(Backend):
    """One isolated `claude -p` call per prompt.

    A plain `claude -p` also loads the user's own setup: personal and project CLAUDE.md files, memory, hooks,
    plugins and tools. Until 27 December 2026 all of that reached every reply and every judgement, so a run
    measured the system plus the notes of whoever ran it. These flags switch it off, and the call starts in a
    neutral folder so that no project is picked up. The CLI still tells the model the date, the operating system
    and the account's email address; nothing here can remove that."""
    name = "claude-cli"
    ISOLATED = ("--safe-mode", "--tools", "", "--strict-mcp-config", "--no-session-persistence")

    def __init__(self, model: str | None = None, timeout: int = 300) -> None:
        if not shutil.which("claude"):
            raise RuntimeError("`claude` CLI not found on PATH; use --mock instead")
        self.model = model
        self.timeout = timeout

    def complete(self, system: str, user: str) -> str:
        # --system-prompt replaces Claude Code's own coding-assistant prompt instead of adding to it. The text to
        # answer goes in on stdin, so a message that starts with a dash is never read as an option.
        cmd = ["claude", "-p", "--system-prompt", system or "You are a helpful assistant.", *self.ISOLATED]
        if self.model:
            cmd += ["--model", self.model]
        # Capture bytes and decode ourselves: the default locale codec (cp1252 on
        # Windows) crashes on non-ASCII model output (em-dashes, smart quotes) and
        # silently yields empty stdout. _smart_decode tries UTF-8 (Linux/macOS) then
        # cp1252 (Windows), so em-dashes survive instead of becoming replacement chars.
        proc = subprocess.run(cmd, input=user.encode("utf-8"), capture_output=True, timeout=self.timeout,
                              cwd=_neutral_folder())
        if proc.returncode != 0:
            why = _smart_decode(proc.stderr).strip() or _smart_decode(proc.stdout).strip()
            hint = " (update Claude Code: isolated runs need --safe-mode)" if "unknown option" in why else ""
            raise RuntimeError(f"claude CLI failed ({proc.returncode}): {why}{hint}")
        return _smart_decode(proc.stdout).strip()


class AnthropicAPIBackend(Backend):
    """Direct Anthropic API via the official SDK. One persistent client for the whole
    run — no per-block process boot, so a 16-block personality finishes in ~15-25s
    instead of the ~4 min the `claude` CLI takes (one cold CLI launch per block).
    Needs `pip install anthropic` and ANTHROPIC_API_KEY in the environment."""
    name = "anthropic-api"

    def __init__(self, model: str | None = None, timeout: int = 120,
                 max_tokens: int = 1024) -> None:
        try:
            import anthropic
        except ImportError as e:  # keep the engine importable without the SDK installed
            raise RuntimeError("the api backend needs `pip install anthropic`") from e
        self._client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the env
        self.model = model or "claude-opus-4-8"
        self.timeout = timeout
        self.max_tokens = max_tokens

    def complete(self, system: str, user: str) -> str:
        msg = self._client.with_options(timeout=self.timeout).messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return "".join(b.text for b in msg.content if b.type == "text").strip()


class MockBackend(Backend):
    """Deterministic stand-in: echoes a short, hashed marker per block instruction.
    Same input -> same output, so A/B structure can be tested without API calls."""
    name = "mock"

    def complete(self, system: str, user: str) -> str:
        h = hashlib.sha256((system + "\x00" + user).encode()).hexdigest()[:8]
        head = (system.splitlines()[0] if system else "block")[:60]
        return f"[mock:{h}] {head} -> processed input of len {len(user)}"


def make_backend(kind: str, model: str | None = None, timeout: int = 300) -> Backend:
    if kind == "mock":
        return MockBackend()
    if kind == "claude":
        return ClaudeCLIBackend(model=model, timeout=timeout)
    if kind == "api":
        return AnthropicAPIBackend(model=model, timeout=timeout)
    raise ValueError(f"unknown backend {kind!r} (use 'claude', 'api', or 'mock')")
