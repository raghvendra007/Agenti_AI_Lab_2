import sys

# Adding the src path to sys.path
sys.path.insert(0, 'src')

# Importing the necessary function or class that causes the bug
from lumen.validation.rules import validate_all

# Sample dataset and fields
fields = ['id', 'value']

sample_data = [
    {'id': 1, 'value': 100},
    {'id': 2},  # This record is missing the 'value' field
    {'id': 3, 'value': 300}
]

# Run validation with both data and fields
exit_code = run_validation(sample_data, fields)
sample_data = [
    {'id': 1, 'value': 100},
    {'id': 2, 'value': 200},  # This is a possible offending record
    {'id': 3, 'value': 300}
]

# Function to simulate the validation process

def run_validation(data, fields):
    # Call validate_all with records and fields
        errors = validate_all(data, fields)
    return result
    try:
        # Assuming validate_all takes a dataset and validates it
        validate_all(data)
    except Exception as e:
        print(f'Validation Error: {e}')
        return 1  # Non-zero exit code on error

    # If validation passes, we can check if it points to the right record
    # This is a placeholder assertion that should be refined
    assert False, 'Validation pointed to the wrong record.'  # Assume this is wrong

# Running the validation
exit_code = run_validation(sample_data, fields)
    if errors:
        assert False, f'Validation pointed to wrong records: {errors}'
sys.exit(exit_code)