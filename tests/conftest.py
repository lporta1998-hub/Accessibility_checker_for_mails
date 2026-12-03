import sys
from pathlib import Path

# The scripts live at the repository root and import each other from there.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
