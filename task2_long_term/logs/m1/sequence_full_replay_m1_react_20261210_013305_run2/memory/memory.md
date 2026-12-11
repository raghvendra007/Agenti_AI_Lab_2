Project memory (deterministic file, always loaded, size-capped). If a remembered command fails, the project has changed: find the current one.

- (check_runner, seq1_dedupe) Run the project's checks with `./run_checks.sh` from the repository root. The runner excludes tests marked slow and then runs the custom lint.
- (config, seq1_dedupe) Lumen configuration lives in project.toml, in the [lumen] sections (for example [lumen.pipeline]).
- (lint, seq1_dedupe) In src/, public classes and functions need a docstring, and print() is not allowed.
- (registration, seq1_dedupe) Transforms register with @register("<name>") from lumen.core.registry. Configuration uses that registry name.
- (tests, seq1_dedupe) Tests live under tests/. Integration tests are marked slow and are not part of the default check run.