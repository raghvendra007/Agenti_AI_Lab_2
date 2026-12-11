Relevant notes retrieved for this task from earlier tasks in the same project. If a remembered command fails, the project has changed: find the current one.

- (check_runner, seq1_dedupe, updated seq4_clamp) Run the project checks with `./run_checks.sh` or `python scripts/verify.py`; the verifier runs pytest with `-q -m 'not slow'` and then runs `tools/lint.py src`.
- (config, seq1_dedupe) The contributor notes are intentionally incomplete, so some project conventions are documented in code and `project.toml`.
- (config, seq2_empty_input, updated seq3_config_key) Project configuration is stored in project.toml, and everything Lumen reads belongs under the [lumen] section.
- (registration, seq1_dedupe) Stages register themselves with `@register("<name>")`; the registered name is used by configuration and the CLI and need not match the module name.