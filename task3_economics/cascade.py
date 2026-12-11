"""Model cascade (Task 3): a cheap model first, the strong model only when the cheap attempt shows a failure
signal the agent itself can see.

    python -m mini_agent.runner bench --loop cascade --extra-modules task3_economics/cascade.py --cache-mode off
    --loop-options '{"cheap": "openai.gpt-4o-mini", "strong": "openai.gpt-6-luna"}'     (the defaults)

Stage 1 runs the normal agent loop with the cheap model. Its task prompt asks for one extra artefact: a
reproduction script (repro_check.py in the repository root) that exits non-zero while the bug is present and
0 once it is fixed. After stage 1 the cascade decides from agent-visible evidence only, never from the hidden
check and not from the project's own tests (those pass on issue-only tasks before any fix):

    no_submit       stage 1 ended without submit (max_steps, token_budget, no_tool_call, context_limit)
    no_src_change   no file under src/ differs from the starting state: a bug fix that changes no code
    tests_changed   a file under tests/ was added, changed or removed (the task forbids changing tests)
    repro_missing   there is no repro_check.py: no evidence that the reported behaviour is fixed
    repro_not_red   the script passes on the ORIGINAL code (run in a scratch copy of the starting state): it
                    does not reproduce the bug, so its passing later proves nothing
    repro_red       the script still fails on the fixed code (exit code != 0 or timeout)

Any signal escalates: the workspace is restored to the starting state (checks.restore_workspace keeps file
modes) and the strong model gets a fresh attempt with the plain task prompt. Without a signal the cheap result
is final. Either way repro_check.py is moved out of the repository into the task's log folder.

Weakness on issue-only tasks: the signal is only as good as the cheap model's reading of the bug report. The
red/green check proves that the script's expectation flipped, not that the expectation is right: a script that
encodes a misreading of the report (e.g. the wrong day/month order) goes red -> green with a wrong fix, and
edge cases the report does not mention (bench has several) are never in the script. Those failures are not
escalated (false negatives). The reverse also happens: a correct fix with a sloppy script (missing, or one that
does not fail on the original code) is escalated although it was not needed (false positives, extra cost).

For measuring afterwards (never used by the cascade): when it escalates, a copy of the stage-1 workspace is
kept as <run>/workspace_stage1_<task>/, so measure_cascade.py can run the hidden check on it.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from mini_agent import checks
from mini_agent.agent import LOOPS, Agent

REPRO_INSTRUCTION = """

Before you change any code, write a reproduction script `{file}` in the repository root: plain Python that
imports the project code (add `src` to sys.path), exercises the behaviour from the bug report, and exits with a
non-zero code (e.g. a failing `assert`) while the bug is present and with 0 once it is fixed. Run it with
`python {file}` and check that it fails. After your fix, run it again and check that it passes, then submit.
Do not put the script into tests/."""


def changed_files(root: Path, snapshot: dict) -> set[str]:
    now = checks.snapshot_workspace(root)
    return {p for p in set(now) | set(snapshot) if now.get(p, (None,))[0] != snapshot.get(p, (None,))[0]
            and not p.startswith(".pytest_cache/")}


class Cascade(Agent):
    name = "cascade"

    def __init__(self, *args: Any, cheap: str = "openai.gpt-4o-mini", strong: str = "openai.gpt-6-luna",
                 repro_file: str = "repro_check.py", repro_timeout: float = 60.0, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.cheap, self.strong = cheap, strong
        self.repro_file, self.repro_timeout = repro_file, repro_timeout
        self.stage = "cheap"

    def task_prompt(self, task: dict) -> str:  # called as self.task_prompt(task) by Agent.run
        text = Agent.task_prompt(task)
        return text + REPRO_INSTRUCTION.format(file=self.repro_file) if self.stage == "cheap" else text

    # ------------------------------------------------------------------ signal

    def run_script(self, cwd: Path, script: Path) -> tuple[int | None, str]:
        env = {"PATH": f"{Path(sys.executable).parent}{os.pathsep}/usr/local/bin:/usr/bin:/bin",
               "PYTHONDONTWRITEBYTECODE": "1", "LANG": "C.UTF-8", "PYTHONIOENCODING": "utf-8", "HOME": "/tmp"}
        try:
            done = subprocess.run([sys.executable, script.name], cwd=cwd, env=env, capture_output=True, text=True,
                                  errors="replace", timeout=self.repro_timeout, stdin=subprocess.DEVNULL)
            return done.returncode, (done.stdout + done.stderr)[-400:]
        except subprocess.TimeoutExpired:
            return None, "timeout"

    def signals(self, task: dict, snapshot: dict, result) -> tuple[list[str], dict]:
        root = self.tools.root
        found: list[str] = []
        detail: dict[str, Any] = {"stage1_stop_reason": result.stop_reason}
        if result.stop_reason != "submitted":
            found.append("no_submit")
        changed = changed_files(root, snapshot)
        changed.discard(self.repro_file)
        detail["changed_files"] = sorted(changed)[:20]
        if not any(p.startswith("src/") for p in changed):
            found.append("no_src_change")
        if any(p.startswith("tests/") for p in changed):
            found.append("tests_changed")

        script = root / self.repro_file
        if not script.is_file():
            found.append("repro_missing")
            return found, detail
        # red: the script must fail on the original code (a scratch copy of the starting state)
        original = root.parent / f"workspace_original_{task['id']}"
        try:
            original.mkdir(parents=True, exist_ok=True)
            checks.restore_workspace(original, snapshot)
            shutil.copy2(script, original / self.repro_file)
            code_before, out_before = self.run_script(original, script)
        finally:
            shutil.rmtree(original, ignore_errors=True)
        code_after, out_after = self.run_script(root, script)
        detail.update({"repro_exit_original": code_before, "repro_exit_fixed": code_after,
                       "repro_output_fixed": out_after[-200:]})
        if code_before == 0:
            found.append("repro_not_red")
        if code_after != 0:
            found.append("repro_red")
        return found, detail

    def stash_repro(self) -> None:
        """Moves the reproduction script out of the repository into the task's log folder."""
        script = self.tools.root / self.repro_file
        if script.is_file():
            shutil.move(str(script), str(self.tools.notes_path.parent / self.repro_file))

    # --------------------------------------------------------------------- run

    def run(self, task: dict):
        started = time.time()
        snapshot = checks.snapshot_workspace(self.tools.root)

        self.stage, self.llm.model = "cheap", self.cheap
        first = super().run(task)
        found, detail = self.signals(task, snapshot, first)
        info = {"cheap": self.cheap, "strong": self.strong, "escalated": bool(found), "signals": found,
                "stage1_steps": first.steps, **detail}

        if not found:
            self.stash_repro()
            first.wall_clock_s = round(time.time() - started, 2)
            first.cascade = info
            return first

        # escalate: keep the stage-1 state for measuring afterwards, then start the strong model from scratch
        keep = self.tools.root.parent / f"workspace_stage1_{task['id']}"
        shutil.rmtree(keep, ignore_errors=True)
        shutil.copytree(self.tools.root, keep, symlinks=True)
        self.stash_repro()
        checks.restore_workspace(self.tools.root, snapshot)

        self.stage, self.llm.model = "strong", self.strong
        second = super().run(task)
        info["stage2_steps"] = second.steps
        second.steps += first.steps
        second.tool_calls += first.tool_calls
        second.tool_errors += first.tool_errors
        second.peak_context_tokens = max(first.peak_context_tokens, second.peak_context_tokens)
        second.wall_clock_s = round(time.time() - started, 2)
        second.cascade = info
        return second


LOOPS[Cascade.name] = Cascade
