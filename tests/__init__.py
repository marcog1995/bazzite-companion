"""Let `python3 -m unittest tests.test_name` find the shared test helpers."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
