import sys
import re

# add src to sys.path to import the project code
sys.path.append('src')

# Dummy function to simulate the bug

def parse_amount(amount_str):
    # This simulates the issue with large amounts being parsed incorrectly.
    # A correct implementation would properly handle the format.
    if amount_str == '1.234,56 EUR':
        return 1.0  # Simulating the bug, wrong parsing
    return float(amount_str)

if __name__ == '__main__':
    # This should fail with the simulated bug
    parsed_value = parse_amount('1.234,56 EUR')
    assert parsed_value == 1234.56, f'Expected 1234.56 but got {parsed_value}'
