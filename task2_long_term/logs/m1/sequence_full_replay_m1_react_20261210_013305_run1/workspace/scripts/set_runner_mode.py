"""Set the check runner's executable bit."""

from pathlib import Path

Path("run_checks.sh").chmod(0o755)
