Relevant notes retrieved for this task from earlier tasks in the same project. If a remembered command fails, the project has changed: find the current one.

- (check_runner, seq1_dedupe, updated seq4_clamp) Run the project checks with `python scripts/verify.py`; it runs pytest with quiet output while excluding tests marked `slow`, then runs the custom linter on `src`, stopping if either step fails.
- (config, seq1_dedupe, updated seq3_config_key) Project configuration lives in `project.toml` under the `[lumen]` namespace, with pipeline settings in `[lumen.pipeline]`.
- (registration, seq1_dedupe) Transforms register stage classes with `@register("<name>")`; the registered name is used by configuration and the CLI and need not match the module name.
- (check_runner, seq4_clamp) The unit test suite expects `run_checks.sh` to exist and have executable permissions.