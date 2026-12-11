import sys
import os

# Add src to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), 'src')))

from lumen.util.text import to_str

# Bug reproduction code

# This should fail (asserting if it does not equal the expected empty string)
assert to_str(None) == "", "to_str(None) did not return an empty string!"