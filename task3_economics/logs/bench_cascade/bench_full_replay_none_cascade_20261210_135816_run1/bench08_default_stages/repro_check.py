import sys
import json
import os

# Add src to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), 'src')))

from lumen.core.pipeline import Pipeline

# Create a pipeline without stages (should use default stages from configuration)
pipeline = Pipeline()

# Sample input records for testing the pipeline
input_records = [
    {'score': 10},
    {'score': -5},
    {'score': 15}
]

# Run the pipeline
output_records = pipeline.run(input_records)

# Check if the output is as expected; it should reflect the default stages processing
expected_records = [
    {'score': 10},  # Assuming clip_min_score sets the score to min value if below minimum
    {'score': 0},   # Clip to 0 (min score)
    {'score': 15}
]

# Check if the actual output matches the expectation
assert output_records == expected_records, f'Output did not match expected. Got: {output_records}, Expected: {expected_records}'
