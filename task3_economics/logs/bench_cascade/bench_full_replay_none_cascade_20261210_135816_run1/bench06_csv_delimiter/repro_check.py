import sys
from pathlib import Path

# Add src to sys.path
src_path = Path(__file__).resolve().parent / 'src'
if src_path not in sys.path:
    sys.path.append(str(src_path))

from lumen.io_.csv_source import CsvSource

# Test the CsvSource behavior with the delimiter argument

# Create a dummy CSV file for testing
csv_content = 'name;age\nAlice;30\nBob;25'  # using ';' as delimiter
csv_file_path = 'test.csv'
with open(csv_file_path, 'w') as f:
    f.write(csv_content)

# Instantiate CsvSource with a specified delimiter
csv_source = CsvSource(csv_file_path, delimiter=',')  

# Attempt to read the file and assert that it fails due to incorrect delimiter
records = csv_source.read()  # Should read based on ';' but we provided ','
assert len(records) == 0, 'CsvSource should not read any records with incorrect delimiter!'
