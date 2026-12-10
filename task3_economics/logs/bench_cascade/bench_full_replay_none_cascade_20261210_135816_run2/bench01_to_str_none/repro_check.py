import sys

# Add the src directory to the system path
sys.path.append('src')

from lumen.util.text import to_str

# Check the behavior of to_str with None
assert to_str(None) == '', "to_str(None) did not return an empty string."