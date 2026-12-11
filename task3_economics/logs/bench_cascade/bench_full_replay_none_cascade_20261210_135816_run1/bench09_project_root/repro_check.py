import sys
import os
from pathlib import Path

# Add src to the system path
sys.path.insert(0, str(Path(__file__).resolve().parent / 'src'))

from lumen.core.config import get_config, ConfigError

# Set the current working directory to the repository root
os.chdir(Path(__file__).resolve().parent)

try:
    # This should successfully load the config now
    get_config()
except ConfigError:
    # If an error occurs, exit with failure
    exit(1)
exit(0)
