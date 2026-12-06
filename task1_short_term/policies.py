"""Task 1: Short-term memory context policies (P1, P2, P3).

Usage:
    python3 -m mini_agent.runner explore --policy sliding_window --extra-modules task1_short_term/policies.py
    python3 -m mini_agent.runner explore --policy observation_shaping --extra-modules task1_short_term/policies.py
    python3 -m mini_agent.runner explore --policy compaction --extra-modules task1_short_term/policies.py
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import replace
from typing import Any

from common.llm_client import count_tokens
from mini_agent.policies import POLICIES, ContextPolicy, Message, PolicyContext


def _split_prefix_and_steps(messages: list[Message]) -> tuple[list[Message], list[tuple[int, list[Message]]]]:
    """Separate fixed prefix messages (system, memory, task) from per-step messages."""
    prefix: list[Message] = []
    by_step: dict[int, list[Message]] = {}
    for msg in messages:
        if msg.kind in ("system", "memory", "task") and msg.step == 0:
            prefix.append(msg)
        else:
            by_step.setdefault(msg.step, []).append(msg)
    steps = sorted(by_step.items(), key=lambda item: item[0])
    return prefix, steps


class SlidingWindowPolicy(ContextPolicy):
    """P1: Keep system prompt, memory, task, and the last k steps."""

    name = "sliding_window"

    def __init__(self, ctx: PolicyContext, **options: Any) -> None:
        super().__init__(ctx, **options)
        self.keep_last = int(options.get("keep_last", 4))
        self.dropped_steps = 0
        self.dropped_messages = 0

    def prepare(self, messages: list[Message], step: int) -> list[Message]:
        prefix, steps = _split_prefix_and_steps(messages)
        if len(steps) <= self.keep_last:
            return list(messages)

        dropped = steps[: -self.keep_last]
        kept = steps[-self.keep_last :]
        self.dropped_steps = len(dropped)
        self.dropped_messages = sum(len(msgs) for _, msgs in dropped)

        dropped_range = f"{dropped[0][0]}..{dropped[-1][0]}"
        notice = Message(
            role="user",
            kind="summary",
            step=0,
            content=(
                f"[SlidingWindow: dropped steps {dropped_range} "
                f"({self.dropped_steps} steps, {self.dropped_messages} messages). "
                f"Showing last {self.keep_last} steps.]"
            ),
        )
        result = list(prefix) + [notice]
        for _, msgs in kept:
            result.extend(msgs)
        return result

    def stats(self) -> dict:
        return {
            "policy": self.name,
            "keep_last": self.keep_last,
            "dropped_steps": self.dropped_steps,
            "dropped_messages": self.dropped_messages,
        }


class ObservationShapingPolicy(ContextPolicy):
    """P2: Keep every step, but shrink tool observations (dedup + cap)."""

    name = "observation_shaping"

    def __init__(self, ctx: PolicyContext, **options: Any) -> None:
        super().__init__(ctx, **options)
        self.max_obs_chars = int(options.get("max_obs_chars", 600))
        self.max_obs_lines = int(options.get("max_obs_lines", 18))
        self.chars_saved = 0
        self.dedup_hits = 0

    def _compact_text(self, text: str) -> str:
        # Collapse runs of blank lines
        lines = [line.rstrip() for line in text.splitlines()]
        cleaned: list[str] = []
        blank = False
        for line in lines:
            if not line.strip():
                if not blank:
                    cleaned.append("")
                blank = True
            else:
                cleaned.append(line)
                blank = False

        if len(cleaned) > self.max_obs_lines:
            head = self.max_obs_lines // 2
            tail = self.max_obs_lines - head
            omitted = len(cleaned) - self.max_obs_lines
            cleaned = cleaned[:head] + [f"... [{omitted} lines omitted] ..."] + cleaned[-tail:]

        out = "\n".join(cleaned)
        if len(out) > self.max_obs_chars:
            half = (self.max_obs_chars - 40) // 2
            omitted_chars = len(out) - (2 * half)
            out = out[:half] + f"\n... [{omitted_chars} chars truncated] ...\n" + out[-half:]
        return out

    def prepare(self, messages: list[Message], step: int) -> list[Message]:
        seen_hashes: dict[str, int] = {}
        shaped: list[Message] = []
        total_saved = 0
        dedups = 0

        for msg in messages:
            if msg.kind != "observation" or not msg.content:
                shaped.append(msg)
                continue

            content = msg.content
            digest = hashlib.sha256(content.encode("utf-8")).hexdigest()[:12]
            if len(content) > 200 and digest in seen_hashes:
                first_step = seen_hashes[digest]
                new_content = f"[Duplicate observation from step {first_step} ({len(content)} chars) omitted]"
                dedups += 1
            else:
                if len(content) > 200:
                    seen_hashes[digest] = msg.step
                new_content = self._compact_text(content)

            total_saved += max(0, len(content) - len(new_content))
            shaped.append(replace(msg, content=new_content))

        self.chars_saved = total_saved
        self.dedup_hits = dedups
        return shaped

    def stats(self) -> dict:
        return {
            "policy": self.name,
            "max_obs_chars": self.max_obs_chars,
            "max_obs_lines": self.max_obs_lines,
            "chars_saved_last_call": self.chars_saved,
            "dedup_hits_last_call": self.dedup_hits,
        }


class CompactionPolicy(ContextPolicy):
    """P3: Summarize and drop old history above a token threshold, paired with a scratchpad."""

    name = "compaction"

    def __init__(self, ctx: PolicyContext, **options: Any) -> None:
        super().__init__(ctx, **options)
        self.threshold = int(options.get("threshold", 5500))
        self.keep_recent_steps = int(options.get("keep_recent_steps", 2))
        self.compactions = 0
        self.tokens_before_last = 0
        self.tokens_after_last = 0

    def _estimate_tokens(self, messages: list[Message]) -> int:
        return sum(m.tokens for m in messages)

    def _format_transcript_for_summary(self, steps: list[tuple[int, list[Message]]]) -> str:
        parts: list[str] = []
        for s_num, msgs in steps:
            parts.append(f"--- Step {s_num} ---")
            for m in msgs:
                if m.role == "assistant":
                    calls = ", ".join(c["function"]["name"] for c in m.tool_calls)
                    text = (m.content or "").strip()
                    parts.append(f"assistant: {text} [tools: {calls}]")
                elif m.kind == "summary":
                    parts.append(f"previous_summary:\n{m.content or ''}")
                else:
                    obs = (m.content or "")[:600]
                    parts.append(f"{m.role}: {obs}")
        return "\n".join(parts)

    def prepare(self, messages: list[Message], step: int) -> list[Message]:
        current_tokens = self._estimate_tokens(messages)
        if current_tokens < self.threshold:
            return list(messages)

        prefix, steps = _split_prefix_and_steps(messages)
        if len(steps) <= self.keep_recent_steps:
            return list(messages)

        to_compact = steps[: -self.keep_recent_steps]
        to_keep = steps[-self.keep_recent_steps :]

        notes_content = self.ctx.notes_read().strip()
        transcript_text = self._format_transcript_for_summary(to_compact)

        prompt = (
            "Summarize the agent's progress so far so it can continue without the old transcript.\n"
            "You MUST include these three sections:\n"
            "STATE: What files/symbols were inspected and what facts are confirmed.\n"
            "NEXT STEPS: What still needs to be checked or done before calling submit.\n"
            "LEARNINGS: Key conventions, dead ends, or findings.\n\n"
            f"Current scratchpad (notes.md):\n{notes_content or '(empty)'}\n\n"
            f"Transcript to compact:\n{transcript_text}"
        )

        # Side call without tools; fake_model matches "NEXT STEPS:" and "LEARNINGS:"
        response = self.ctx.llm.chat(
            [{"role": "user", "content": prompt}],
            tools=None,
            tag=f"compact_step{step}",
        )
        summary_text = (response.content or "").strip()

        # Persist a concise checkpoint into notes.md if the agent hasn't written notes yet
        if not notes_content and summary_text:
            self.ctx.notes_write(f"# Auto-checkpoint at step {step}\n{summary_text}\n")
            notes_content = self.ctx.notes_read().strip()

        scratchpad_block = f"\n\n[Scratchpad notes.md]:\n{notes_content}" if notes_content else ""
        summary_msg = Message(
            role="user",
            kind="summary",
            step=0,
            content=f"[Compacted steps {to_compact[0][0]}..{to_compact[-1][0]}]\n{summary_text}{scratchpad_block}",
        )

        new_messages = list(prefix) + [summary_msg]
        for _, msgs in to_keep:
            new_messages.extend(msgs)

        self.tokens_before_last = current_tokens
        self.tokens_after_last = self._estimate_tokens(new_messages)
        self.compactions += 1

        self.ctx.log(
            {
                "type": "compaction",
                "step": step,
                "compaction_num": self.compactions,
                "compacted_steps": [s for s, _ in to_compact],
                "tokens_before": self.tokens_before_last,
                "tokens_after": self.tokens_after_last,
            }
        )

        # Modify in place so old messages are permanently dropped
        messages[:] = new_messages
        return list(messages)

    def stats(self) -> dict:
        return {
            "policy": self.name,
            "threshold": self.threshold,
            "keep_recent_steps": self.keep_recent_steps,
            "compactions": self.compactions,
            "tokens_before_last": self.tokens_before_last,
            "tokens_after_last": self.tokens_after_last,
        }


POLICIES[SlidingWindowPolicy.name] = SlidingWindowPolicy
POLICIES[ObservationShapingPolicy.name] = ObservationShapingPolicy
POLICIES[CompactionPolicy.name] = CompactionPolicy

