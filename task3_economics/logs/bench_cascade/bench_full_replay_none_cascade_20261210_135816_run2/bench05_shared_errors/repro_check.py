import sys
import os

# Add the src directory to the Python path
sys.path.insert(0, os.path.abspath('src'))

from lumen.core.pipeline import Pipeline
from lumen.core.errors import LumenError  # Assuming errors are related to the Pipeline

def repro_check():
    # Create a pipeline instance with fail_fast=False
    pipeline = Pipeline(fail_fast=False)
    
    # Simulate adding stages that will succeed but have prior errors
    # Assuming a method 'add_stage' exists in Pipeline class to add stages
    # and a method 'run' to execute the pipeline
    pipeline.add_stage('scale_value')
    pipeline.add_stage('stage_2', successful=True)
    pipeline.add_stage('stage_3', successful=False)
    
    # Run the pipeline
    try:
        pipeline.run()  # This should execute and collect errors
    except PipelineError:
        return 1  # An error occurred, return non-zero

    # Check if the errors are being reported incorrectly
    errors = pipeline.get_errors()  # Assuming this exists, to fetch error state
    if errors:
        return 1  # Reports errors incorrectly, return non-zero

    return 0  # No issues found, return zero

if __name__ == '__main__':
    exit(repro_check())