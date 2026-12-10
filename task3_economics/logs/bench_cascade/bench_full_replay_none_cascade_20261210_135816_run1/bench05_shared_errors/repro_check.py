import sys
import os

# Add the src directory to the system path
sys.path.insert(0, os.path.abspath('src'))

# Import necessary components from the project
from lumen.core.pipeline import Pipeline

# Define a function to set up and execute the pipeline

def run_pipeline_with_errors():
    # Simulate creating a pipeline with fail_fast=False
    pipeline = Pipeline(fail_fast=False)  # This should be how you instantiate your pipeline
    # Artificially add errors from other pipelines
    # This assumes there is a method to add errors directly; adjust as necessary
    # e.g., pipeline.add_error('Some error from a different run')

    # Run the pipeline
    result = pipeline.run()  # Replace with the actual method to run the pipeline
    
    # Check errors - if errors are present, this will fail
    assert not pipeline.errors, 'Pipeline reported errors from other runs!'


if __name__ == '__main__':
    try:
        run_pipeline_with_errors()
        print('Pipeline ran successfully with no reported errors')
        sys.exit(0)
    except AssertionError as e:
        print(e)
        sys.exit(1)