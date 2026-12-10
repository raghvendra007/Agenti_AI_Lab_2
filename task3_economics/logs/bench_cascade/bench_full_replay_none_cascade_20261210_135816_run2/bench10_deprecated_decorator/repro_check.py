import sys
import os

sys.path.insert(0, os.path.abspath('src'))

# Example using the clip_max_amount transform to test the bug
from lumen.transforms.clip_max_amount import ClipMaxAmount

# Function instantiation
transform = ClipMaxAmount(maximum=50)  # Adjust maximum as needed

# Example input that should trigger the bug
input_data = [{'amount': 60}, {'amount': 30}, {'amount': 20}]  # Replace with appropriate data

# Call the transform function
result = transform.apply(input_data)

# Assert behavior: Expecting a non-None result
assert result is not None, "Transform returned None, indicating a failure in the function."
