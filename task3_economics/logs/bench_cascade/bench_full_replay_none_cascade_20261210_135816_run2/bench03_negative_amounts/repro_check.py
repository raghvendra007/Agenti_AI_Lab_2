import sys
import os

# Add the src directory to sys.path
sys.path.insert(0, os.path.abspath('src'))

# Assuming there is a function to calculate monthly totals and process refunds
from lumen.util.money import calculate_monthly_totals

# Example dummy data including refunds
transactions = [
    {'amount': 100, 'type': 'sale'},
    {'amount': -30, 'type': 'refund'},
    {'amount': 50, 'type': 'sale'},
    {'amount': -20, 'type': 'refund'},
]

# Function to run the test
def test_refund_handling():
    total = calculate_monthly_totals(transactions)
    # This is the expected total we'd expect if the refunds were handled correctly.
    expected_total = 100 + 50 - 30 - 20  # correct calculation
    assert total == expected_total, f"Expected {expected_total}, but got {total}"

# Run the test
if __name__ == '__main__':
    test_refund_handling()