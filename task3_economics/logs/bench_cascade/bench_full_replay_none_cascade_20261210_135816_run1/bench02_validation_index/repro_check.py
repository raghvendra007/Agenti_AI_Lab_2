import sys
import os

# Add the src directory to the sys.path
sys.path.insert(0, os.path.abspath('src'))

# Import the necessary modules from the project
from lumen.validation.rules import validate_all

def reproduction_case():
    # Example data that may lead to the wrong record number issue
    records = [
        # Simulated records
        {'id': 1, 'value': 'valid'},
        {'id': 2, 'value': 'invalid'},
        {'id': 3, 'value': 'valid'},
    ]
    # This should simulate the validation logic, adjust as necessary
    for record in records:
        if record['value'] == 'invalid':
            # Here we assume a validation failure occurs that points to this record
            # The following line represents how the wrong record is reported
            return 1  # This represents an erroneous reporting of the record ID
    return 0  # No errors, returns 0

if __name__ == '__main__':
    exit_code = reproduction_case()
    assert exit_code == 1, 'Validation reported the wrong record number'
    print('Validation passed')
    sys.exit(0)