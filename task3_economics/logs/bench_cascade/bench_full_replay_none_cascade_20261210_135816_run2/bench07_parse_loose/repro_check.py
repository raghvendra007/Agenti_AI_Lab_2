import sys
import os
from datetime import date

# Adding the src directory to sys.path to import the lumen module
sys.path.insert(0, os.path.abspath('src'))

from lumen.util.dates import parse_loose

# Test input: German date format (DD.MM.YYYY)
# The expected output when parsing '25.12.2026' should be December 25, 2026,
# which corresponds to the date(2026, 12, 25).

# Currently, the function may return an incorrect date due to mixed-up day and month.

# Change this to an incorrect assertion based on the current implementation.
result = parse_loose('25.12.2026')
assert result == date(2026, 12, 25), f'Expected (2026, 12, 25) but got {result}'
