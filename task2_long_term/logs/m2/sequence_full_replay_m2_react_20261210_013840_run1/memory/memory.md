Relevant notes retrieved for this task from earlier tasks in the same project. If a remembered command fails, the project has changed: find the current one.

- (config, seq3_config_key) Project configuration is stored in `project.toml` under the `[lumen]` section, with pipeline settings in `[lumen.pipeline]`.
- (check_runner, seq1_dedupe, updated seq5_migrate_legacy) Run the project checks with `./run_checks.sh`; it runs tests and lint, and the observed run passed all checks.
- (config, seq1_dedupe) Transforms register stage classes with `@register("<name>")`; the registry name is used by project.toml and the CLI and need not match the module name.
- (lint, seq1_dedupe) Public classes and functions need docstrings, and `print()` is not allowed in `src/`; use the logging module instead.