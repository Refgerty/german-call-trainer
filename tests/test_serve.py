"""deploy/serve.sh: the line for other people stands next to your own and takes nothing from it.
docker, curl and rsync are stand-ins here that write down how they were called."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

SERVE = Path(__file__).parents[1] / "deploy" / "serve.sh"
LIMITS = {"CALLS_PER_VISITOR": "2", "CALLS_PER_DAY": "40", "CALL_MINUTES": "10"}
ANSWER = '{"type":"message"}'
STAND_IN = """#!/bin/bash
echo "$(basename "$0") $* | line=${LINE_NAME:-} agent=${AGENT_NAME:-} web=${WEB_PORT:-} restart=${RESTART:-}" \\
  "code=${CODE:-} interview=${INTERVIEW_FILE:-}" >> "$CALLS"
case "$*" in *" logs "*) echo "registered worker" ;; *v1/messages*) echo "$MODEL_SAYS" ;; esac
"""


@pytest.fixture
def server(tmp_path: Path):
    """A home of the trainer with an interview of its owner, and a way to call serve.sh there."""
    commands, calls = tmp_path / "bin", tmp_path / "calls"
    commands.mkdir()
    for name in ("docker", "curl", "rsync"):
        (commands / name).write_text(STAND_IN)
        (commands / name).chmod(0o755)
    (tmp_path / "private").mkdir()
    (tmp_path / "private" / "interview.json").write_text("{}")
    (tmp_path / ".env").write_text("DEEPSEEK_API_KEY=x\n")

    def serve(*arguments: str, model: str = ANSWER, **settings: str) -> tuple[subprocess.CompletedProcess, list[str]]:
        calls.write_text("")
        surroundings = {"PATH": f"{commands}:{os.environ['PATH']}", "CALLS": str(calls), "MODEL_SAYS": model,
                        "TRAINER_HOME": str(tmp_path), **settings}
        done = subprocess.run(["bash", str(SERVE), *arguments], env=surroundings, capture_output=True, text=True)
        return done, calls.read_text().splitlines()

    return serve


def starts(calls: list[str]) -> list[str]:
    return [call for call in calls if " up -d" in call]


@pytest.mark.parametrize("missing", LIMITS)
def test_a_line_for_others_does_not_start_without_every_limit(server, missing):
    done, calls = server("open", **{name: value for name, value in LIMITS.items() if name != missing})
    assert done.returncode == 2 and missing in done.stdout and calls == []


def test_a_line_for_others_has_its_own_everything_and_no_private_interview(server, tmp_path):
    done, calls = server("open", "deepseek", **LIMITS)
    (start,) = starts(calls)
    assert done.returncode == 0 and "ready" in done.stdout
    assert "line=trainer-open agent=trainer-open web=8130 restart=unless-stopped" in start
    assert f"code={tmp_path}/open interview=\n" in start + "\n"
    assert [call.split(" | ")[0].split()[-1] for call in calls if call.startswith("rsync")] == [
        f"{tmp_path}/open/app/", f"{tmp_path}/open/vendor/"]


def test_the_code_is_copied_while_the_line_is_down(server):
    _, calls = server("open", "deepseek", **LIMITS)
    order = [next(n for n, call in enumerate(calls) if part in call) for part in (" down ", "rsync ", " up -d")]
    assert order == sorted(order)


def test_your_own_line_keeps_your_interview_and_leaves_the_other_line_alone(server):
    done, calls = server("up", "deepseek")
    assert done.returncode == 0 and "interview=/private/interview.json" in starts(calls)[0]
    assert not any("trainer-open" in call for call in calls)


def test_nobody_is_let_in_when_the_model_has_no_credit(server):
    done, calls = server("open", "deepseek", model='{"error":{"message":"Insufficient Balance"}}', **LIMITS)
    assert done.returncode == 1 and "no credit" in done.stdout and starts(calls) == []


def test_closing_ends_only_the_line_for_others(server):
    done, calls = server("close")
    assert done.returncode == 0 and len(calls) == 1 and " down " in calls[0] and "line=trainer-open" in calls[0]
