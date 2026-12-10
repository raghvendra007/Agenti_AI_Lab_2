import sys
import re

# Add the src directory to the system path
sys.path.append('src')

from lumen.util import to_cents

# Define a function to test the bug

def test_large_amount():
    amount_str = '1.234,56 EUR'
    # Here we assume to_cents should convert the string to a number
    amount = to_cents(amount_str)  
    assert amount == 123456, f'Expected 123456 but got {amount}'  # Output in cents

if __name__ == '__main__':
    try:
        test_large_amount()
        print('Test passed!')
        exit(0)
    except AssertionError:
        print('Test failed!')
        exit(1)