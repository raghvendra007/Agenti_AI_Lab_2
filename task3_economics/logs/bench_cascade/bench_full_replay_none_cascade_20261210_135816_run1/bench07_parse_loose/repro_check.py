import sys
sys.path.insert(0, 'src')
from lumen.util.dates import parse_loose

def test_parse_loose():
    # This should cause a failure with the German format
    # Expected: 2026-12-25; Actual: should be different if the bug is present
    try:
        result = parse_loose('25.12.2026')
        assert result == (2026, 12, 25), f'Unexpected date: {result}'
    except Exception as e:
        print(f'Test failed: {e}')
        return 1
    return 0

exit(test_parse_loose())