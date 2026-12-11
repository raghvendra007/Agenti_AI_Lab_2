import sys
import os

# Add src to sys.path
sys.path.insert(0, os.path.abspath('src'))

from lumen.validation.rules import validate_all
from lumen.core.errors import ConfigError

# Sample data to trigger ConfigError
sample_records = []
required_fields = []

try:
    validate_all(sample_records, required_fields)
except ConfigError:
    exit(1)  # Exit with non-zero code if ConfigError is raised

exit(0)  # Exit with zero code if no error is raised