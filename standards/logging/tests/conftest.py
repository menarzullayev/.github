"""The template modules sit one directory up; a project that copies them imports its own package
instead.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
