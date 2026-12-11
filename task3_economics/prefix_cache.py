"""Prefix caching lever (Task 3): two context policies that control how cache-friendly the request is.

    python -m mini_agent.runner bench --policy prefix_stable  --extra-modules task3_economics/prefix_cache.py
    python -m mini_agent.runner bench --policy prefix_breaker --extra-modules task3_economics/prefix_cache.py

The gateway's prompt cache reuses the longest prefix a request shares with an earlier one (as tokens; the
logs show the previous request minus 3 tokens being reused from step 3 on, and nothing for prompts under ~1k
tokens). So a request is cache-friendly when everything that is stable comes first and new content is only
appended. The order the agent builds is:

    tool schemas           stable within a task and across tasks
    system prompt          stable within a task and across tasks
    memory block           stable within a task (written once by start_task), differs between tasks
    task prompt            stable within a task, differs between tasks
    step 1: assistant, tool results, step 2: ...    append-only under full replay

What breaks the prefix: anything that changes in front of older content. A timestamp, step counter or
budget line in the system prompt; memory that is re-ranked every step; notes injected at the top; a
reordered or re-generated tool list; editing or dropping old observations (P2 shaping, sliding windows and
compaction rewrite the middle, so everything after the first change is a miss again).

prefix_stable   the cache-friendly order: full replay in the canonical order above, appended only. It also
                checks every request against the previous one and counts prefix breaks (policy_stats in
                result.json), so a run shows that the order really was append-only. With the default agent
                the requests are byte-identical to full_replay: the default is already optimal.
prefix_breaker  deliberately cache-unfriendly: the same messages, but the system prompt starts with a line that
                changes every step ("Request <step>."). Everything after the first token differs from the
                previous request, so the prompt cache can never reuse anything. Option: breaker_text.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

from mini_agent.policies import POLICIES, ContextPolicy, Message

ORDER = {"system": 0, "memory": 1, "task": 2}  # everything else keeps its (step) order after these


def fingerprint(message: Message) -> str:
    return json.dumps([message.role, message.content, message.tool_calls, message.tool_call_id], sort_keys=True)


class PrefixStable(ContextPolicy):
    """Full replay in the cache-friendly order, with a prefix check per request."""

    name = "prefix_stable"

    def __init__(self, ctx, **options: Any) -> None:
        super().__init__(ctx, **options)
        self.previous: list[str] = []
        self.requests = 0
        self.prefix_breaks = 0
        self.first_break_at: list[int] = []  # message index of the first difference, per break

    def order(self, messages: list[Message], step: int) -> list[Message]:
        head = sorted((m for m in messages if m.kind in ORDER), key=lambda m: ORDER[m.kind])  # stable sort
        rest = [m for m in messages if m.kind not in ORDER]
        return head + rest

    def check(self, request: list[Message]) -> None:
        current = [fingerprint(m) for m in request]
        if self.previous:
            if current[: len(self.previous)] != self.previous:
                self.prefix_breaks += 1
                self.first_break_at.append(next(i for i, (a, b) in enumerate(zip(self.previous, current)) if a != b))
        self.previous = current
        self.requests += 1

    def prepare(self, messages: list[Message], step: int) -> list[Message]:
        request = self.order(messages, step)
        self.check(request)
        return request

    def stats(self) -> dict:
        return {"policy": self.name, "requests": self.requests, "prefix_breaks": self.prefix_breaks,
                "first_break_at": self.first_break_at[:5]}


class PrefixBreaker(PrefixStable):
    """Cache-unfriendly on purpose: a per-step line at the very start of the system prompt."""

    name = "prefix_breaker"

    def prepare(self, messages: list[Message], step: int) -> list[Message]:
        request = self.order(messages, step)
        text = self.options.get("breaker_text", "Request {step}.")
        request[0] = dataclasses.replace(request[0], content=text.format(step=step) + "\n\n" + (request[0].content or ""))
        self.check(request)
        return request


POLICIES[PrefixStable.name] = PrefixStable
POLICIES[PrefixBreaker.name] = PrefixBreaker
