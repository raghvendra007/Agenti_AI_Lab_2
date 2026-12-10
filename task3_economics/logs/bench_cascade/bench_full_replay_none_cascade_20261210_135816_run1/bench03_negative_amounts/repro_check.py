import sys
import os

# Add the 'src' directory to the sys.path
sys.path.insert(0, os.path.abspath('src'))

# Import the necessary project modules
from lumen.util.money import calculate_monthly_totals, handle_refund

# Function to reproduce the bug

def reproduce_bug():
    # Simulate transactions including a refund 
    transactions = [
        {'amount': 100, 'type': 'sale'},
        {'amount': -50, 'type': 'refund'},
        {'amount': 200, 'type': 'sale'},
    ]
    
    # Calculate monthly totals (this is where we assume the bug exists)
    monthly_total = calculate_monthly_totals(transactions)

    # Check if the refund handling is incorrect
    expected_total = 250  # 100 + 200 - 50
    assert monthly_total == expected_total, f'Expected {expected_total}, but got {monthly_total}'

if __name__ == '__main__':
    try:
        reproduce_bug()
        print("Test passed, no bug detected.")
        exit(0)
    except AssertionError as e:
        print(e)
        print("Bug detected!")
        exit(1)