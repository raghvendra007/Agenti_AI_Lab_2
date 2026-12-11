Relevant notes retrieved for this task from earlier tasks in the same project. If a remembered command fails, the project has changed: find the current one.

- (check_runner, seq1_dedupe, updated seq4_clamp) Run the project checks before every commit with `python scripts/verify.py`, which runs pytest quietly while excluding tests marked `slow`, then runs the source linter.
- (config, seq1_dedupe) Stage classes register with the `@register("<name>")` decorator, and the registered name is used by `project.toml` and the CLI rather than needing to match the module name.
- (config, seq3_config_key) Project configuration lives in `project.toml` under the `[lumen]` section, with pipeline settings in `[lumen.pipeline]`.
- (lint, seq4_clamp) The lint check is invoked as `tools/lint.py src`; no specific lint rules are established by the available evidence.