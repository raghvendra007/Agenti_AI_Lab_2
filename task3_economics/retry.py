"""Retry strategies (Task 3): sequential retries in one context vs. independent fresh attempts.

    python -m mini_agent.runner bench --loop retry_sequential  --extra-modules task3_economics/retry.py \
        --model openai.gpt-4o-mini --cache-mode off --tasks bench03_negative_amounts,... --runs 3
    python -m mini_agent.runner bench --loop retry_independent --extra-modules task3_economics/retry.py ...
    --loop-options '{"attempts": 3, "feedback": "..."}'

Oracle: after every attempt the loop runs the suite's success check, checks.check_bench (the hidden test of the
task + the project's own tests, i.e. exactly what the runner counts as success). The agent never sees the check
or its output: the hidden test is copied into the workspace only while it runs and removed afterwards, pytest
runs without its cache, and the only thing the agent learns is the fixed rejection message below.

An attempt ends when the agent submits or its budget runs out; the oracle checks the workspace either way.
Both variants stop at the first attempt that passes.

retry_sequential   up to `attempts` attempts in the SAME context: after a failed attempt the agent gets
                   `feedback` as a user message and continues the same conversation (it keeps its earlier
                   reasoning, observations and its own changes to the repository).
retry_independent  up to `attempts` fresh attempts: the repository is restored to its original state
                   (checks.restore_workspace, keeps file modes) and the agent starts with a new context.

Budget per attempt, the same in both: max_steps model calls (--max-steps, default 30) and max_prompt_tokens
prompt tokens (--max-prompt-tokens, default 400k) counted from the start of the attempt.

result.json gets "retry": per attempt its stop reason, steps, tokens, peak context, wall-clock time, whether it
was submitted, and the oracle's verdict, plus the attempt that succeeded.
"""

from __future__ import annotations

import time
from typing import Any

from common.llm_client import tools_tokens
from mini_agent import checks
from mini_agent.agent import LOOPS, Agent, RunResult
from mini_agent.policies import Message

FEEDBACK = "Your fix was rejected. Try again."


class RetryBase(Agent):
    variant = ""

    def __init__(self, *args: Any, attempts: int = 3, feedback: str = FEEDBACK, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.attempts = attempts
        self.feedback = feedback
        self.per_attempt_tokens = self.max_prompt_tokens

    def oracle(self, task: dict) -> dict:
        return checks.check_bench(task, self.tools.root)

    def record(self, index: int, result: RunResult, usage_before: dict, started: float, verdict: dict,
               peak: int) -> dict:
        usage = self.llm.usage
        return {"attempt": index, "stop_reason": result.stop_reason, "steps": result.steps,
                "submitted": self.tools.submitted is not None,
                "prompt_tokens": usage.prompt_tokens - usage_before["prompt_tokens"],
                "cached_prompt_tokens": usage.cached_prompt_tokens - usage_before["cached_prompt_tokens"],
                "completion_tokens": usage.completion_tokens - usage_before["completion_tokens"],
                "calls": usage.calls - usage_before["calls"], "peak_context_tokens": peak,
                "wall_clock_s": round(time.time() - started, 2),
                "oracle_success": bool(verdict.get("success")), "hidden_ok": verdict.get("hidden_ok"),
                "project_tests_ok": verdict.get("project_tests_ok")}

    def usage_now(self) -> dict:
        u = self.llm.usage
        return {"prompt_tokens": u.prompt_tokens, "cached_prompt_tokens": u.cached_prompt_tokens,
                "completion_tokens": u.completion_tokens, "calls": u.calls}

    def finish(self, result: RunResult, log: list[dict], started: float) -> RunResult:
        success_at = next((a["attempt"] for a in log if a["oracle_success"]), None)
        result.steps = sum(a["steps"] for a in log)
        result.peak_context_tokens = max(a["peak_context_tokens"] for a in log)
        result.wall_clock_s = round(time.time() - started, 2)
        result.prompt_tokens = self.llm.usage.prompt_tokens
        result.completion_tokens = self.llm.usage.completion_tokens
        result.cached_prompt_tokens = self.llm.usage.cached_prompt_tokens
        result.calls = self.llm.usage.calls
        result.cache_hits = self.llm.usage.cache_hits
        result.retry = {"variant": self.variant, "max_attempts": self.attempts, "attempts_used": len(log),
                        "success_attempt": success_at, "submitted_attempts": sum(a["submitted"] for a in log),
                        "per_attempt": log}
        return result


class RetryIndependent(RetryBase):
    name = "retry_independent"
    variant = "independent"

    def run(self, task: dict) -> RunResult:
        started = time.time()
        snapshot = checks.snapshot_workspace(self.tools.root)
        log, result = [], None
        for index in range(1, self.attempts + 1):
            if index > 1:
                checks.restore_workspace(self.tools.root, snapshot)
            before, t0 = self.usage_now(), time.time()
            self.max_prompt_tokens = before["prompt_tokens"] + self.per_attempt_tokens  # budget per attempt
            result = super().run(task)  # fresh context
            verdict = self.oracle(task)
            log.append(self.record(index, result, before, t0, verdict, result.peak_context_tokens))
            if verdict.get("success"):
                break
        return self.finish(result, log, started)


class RetrySequential(RetryBase):
    name = "retry_sequential"
    variant = "sequential"

    def run(self, task: dict) -> RunResult:
        """Agent.run's loop, but the conversation continues across attempts. One attempt = up to max_steps
        steps; after a failed attempt the fixed feedback message is appended and the next attempt starts."""
        started = time.time()
        result = RunResult(task_id=task["id"])
        self.tools.submitted = None
        self.messages = [Message(role="system", content=self.system_prompt, kind="system")]
        remembered = self.memory.start_task(task)
        if remembered:
            self.messages.append(Message(role="user", content=f"What you know from earlier tasks:\n{remembered}",
                                         kind="memory"))
        self.messages.append(Message(role="user", content=self.task_prompt(task), kind="task"))
        schemas = self.tools.schemas()

        log: list[dict] = []
        step = 0  # step number across attempts (for the policy); log tags restart at step1 per attempt
        for index in range(1, self.attempts + 1):
            before, t0 = self.usage_now(), time.time()
            budget = before["prompt_tokens"] + self.per_attempt_tokens
            attempt = RunResult(task_id=task["id"])
            peak, nudges, first_context = 0, 0, None
            self.tools.submitted = None
            for local in range(1, self.max_steps + 1):
                step += 1
                attempt.steps = local
                self.prepare_step(step)
                if self.llm.usage.prompt_tokens > budget:
                    attempt.stop_reason = "token_budget"
                    break
                to_send = self.policy.prepare(self.messages, step)
                context = sum(m.tokens for m in to_send) + tools_tokens(schemas)
                peak = max(peak, context)
                first_context = context if first_context is None else first_context
                if self.context_limit and context > self.context_limit:
                    attempt.stop_reason = "context_limit"
                    self.llm.log({"type": "refused", "reason": "context_limit", "tag": f"step{step}",
                                  "context_tokens": context, "context_limit": self.context_limit,
                                  "message_tokens": [{"role": m.role, "kind": m.kind, "tokens": m.tokens}
                                                     for m in to_send], "tools_tokens": tools_tokens(schemas)})
                    break
                answer = self.llm.chat([m.to_api() for m in to_send], tools=schemas,
                                       tag=f"step{local}")
                self.messages.append(Message(role="assistant", content=answer.content, kind="assistant",
                                             tool_calls=answer.tool_calls, step=step))
                if not answer.tool_calls:
                    nudges += 1
                    if nudges > 2:
                        attempt.stop_reason = "no_tool_call"
                        break
                    self.messages.append(Message(role="user", kind="observation", step=step,
                                                 content="You did not call a tool. Call a tool, or call `submit` "
                                                         "if you are done."))
                    continue
                for call in answer.tool_calls:
                    name, arguments = call["function"]["name"], call["function"]["arguments"]
                    outcome = self.tools.execute(name, arguments)
                    result.tool_calls += 1
                    result.tool_errors += 0 if outcome.ok else 1
                    self.messages.append(Message(role="tool", content=outcome.to_content(), kind="observation",
                                                 tool_call_id=call["id"], step=step))
                    self.memory.observe({"step": step, "tool": name, "arguments": arguments, "ok": outcome.ok,
                                         "observation": outcome.to_content()})
                if self.tools.submitted is not None:
                    attempt.stop_reason = "submitted"
                    break
            else:
                attempt.stop_reason = "max_steps"

            submitted = self.tools.submitted
            verdict = self.oracle(task)
            log.append(self.record(index, attempt, before, t0, verdict, peak))
            log[-1]["context_at_start"] = first_context or 0  # local token count of the attempt's first request
            result.stop_reason, result.submitted = attempt.stop_reason, submitted
            if verdict.get("success") or index == self.attempts:
                break
            # the only thing the agent learns: a fixed rejection message, no test output
            self.messages.append(Message(role="user", content=self.feedback, kind="task", step=step))
            self.tools.submitted = None

        self.tools.submitted = result.submitted
        result.policy_stats = self.policy.stats()
        result.memory_stats = self.memory.stats()
        self.memory.finish_task(task, [m.to_api() for m in self.messages], result.as_dict())
        return self.finish(result, log, started)


LOOPS[RetrySequential.name] = RetrySequential
LOOPS[RetryIndependent.name] = RetryIndependent
