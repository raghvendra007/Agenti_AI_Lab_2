Relevant notes retrieved for this task from earlier tasks in the same project. If a remembered command fails, the project has changed: find the current one.

- (check_runner, seq1_dedupe, updated seq4_clamp) Run the default checks with `python scripts/verify.py`; it runs pytest excluding tests marked `slow`, then runs the custom linter on `src`.
- (config, seq1_dedupe) `docs/conventions.md` is an intentionally incomplete contributor guide, and additional project conventions are documented in code and `project.toml`.
- (config, seq3_config_key) Project configuration lives in `project.toml`, and settings read by lumen belong under the `[lumen]` section, including pipeline settings under `[lumen.pipeline]`.
- (registration, seq1_dedupe) Stages register themselves with `@register("<name>")`, and the registered name—not the module name—is used by configuration and the CLI.