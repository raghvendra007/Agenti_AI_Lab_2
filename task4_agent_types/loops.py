"""Task 4 (optional): control loops on the same tool layer.

  thought_react  A: ReAct with an explicit, required `thought` argument on every tool call
                 (the provided loop is closer to act-only: that provided loop IS your act-only ablation, see GUIDE)
  reflexion      B: up to n attempts splitting the step budget; after a failed attempt the model writes a
                 self-critique that is kept for the next attempt. Evaluator = GROUNDED and VISIBLE: the project's own
                 checks (./run_checks.sh or scripts/verify.py) run by the loop. On issue-only tasks these pass before and
                 after the fix, so Reflexion has nothing to react to there: say so in your analysis.

  python -m mini_agent.runner bench --loop thought_react --extra-modules task4_agent_types/loops.py
  python -m mini_agent.runner bench --loop reflexion --loop-options '{"attempts": 3}' --extra-modules task4_agent_types/loops.py
"""
from __future__ import annotations

import copy
import json

from mini_agent import checks
from mini_agent.agent import LOOPS, Agent


class ThoughtReact(Agent):
    name = "thought_react"

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        base_schemas, base_execute = self.tools.schemas, self.tools.execute
        self.thoughts: list[str] = []

        def schemas():
            out = copy.deepcopy(base_schemas())
            for t in out:
                p = t["function"]["parameters"]
                p["properties"] = {"thought": {"type": "string", "description": "Why you take this action: what you "
                                               "know, what you expect to learn."}, **p["properties"]}
                p["required"] = ["thought"] + p["required"]
            return out

        def execute(name, arguments):
            try:
                args = json.loads(arguments) if arguments else {}
                self.thoughts.append(str(args.pop("thought", "")))
                arguments = json.dumps(args)
            except (json.JSONDecodeError, AttributeError):
                pass
            return base_execute(name, arguments)

        self.tools.schemas, self.tools.execute = schemas, execute

    def run(self, task):
        result = super().run(task)
        result.policy_stats = {**result.policy_stats, "thoughts": len(self.thoughts),
                               "thought_chars": sum(map(len, self.thoughts))}
        return result


class Reflexion(Agent):
    name = "reflexion"

    CRITIQUE = ("Write a short critique of the failed attempt below (what you assumed, why the checks failed, what to "
                "do differently). Be concrete.\n\nCHECK OUTPUT:\n{out}\n\nATTEMPT:\n{attempt}")

    def run(self, task):
        n = int(self.options.get("attempts", 3))
        per = max(1, self.max_steps // n)         # the budget is split, not multiplied
        snap = checks.snapshot_workspace(self.tools.root)
        reflections, trail, total, result = [], [], 0, None
        base = task["prompt"]
        for k in range(1, n + 1):
            if k > 1:
                checks.restore_workspace(self.tools.root, snap)
            self.max_steps = per
            t = {**task, "prompt": base + ("\n\nLESSONS FROM YOUR EARLIER ATTEMPTS:\n" + "\n".join(
                f"- {r}" for r in reflections) if reflections else "")}
            result = super().run(t)
            total += result.steps
            code, out = self.run_project_checks()
            trail.append({"attempt": k, "steps": result.steps, "visible_checks_ok": code == 0})
            if code == 0:
                break
            attempt = "\n".join(f"{c['function']['name']} {c['function']['arguments'][:200]}"
                                for m in self.messages for c in m.tool_calls)[:3000]
            reflections.append((self.llm.chat([{"role": "user", "content": self.CRITIQUE.format(out=out[-1500:],
                                attempt=attempt)}], tag=f"a{k}/critique").content or "").strip()[:600])
        result.steps = total
        result.policy_stats = {**result.policy_stats, "reflexion": {"attempts_run": len(trail), "trail": trail,
                                                                    "reflections": reflections}}
        return result

    def run_project_checks(self):
        root = self.tools.root
        cmd = "python scripts/verify.py" if (root / "scripts" / "verify.py").exists() else "./run_checks.sh"
        r = self.tools.execute("run_command", json.dumps({"command": cmd}))
        out = r.output if isinstance(r.output, dict) else {}
        return out.get("exit_code", 1), str(out.get("output", r.error or ""))


for cls in (ThoughtReact, Reflexion):
    LOOPS[cls.name] = cls
