import sys
import json

sys.path.append('src')
from lumen.core.pipeline import Pipeline

# Sample records to test the pipeline
records = [{'amount': 10, 'price': 20}, {'amount': 5, 'price': 15}]

# Create a pipeline instance with default stages
pipeline = Pipeline()

# Run the pipeline
output = pipeline.run(records)

# Check if the output is the same as the input records
assert output != records, "The pipeline output should not match the input records."
