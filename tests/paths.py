"""Repository paths shared by the tests that start processes or load source files.

Kept apart from the MCP helpers because the paths are not MCP specific. Tests that check
the `eai` modules' own path constants (test_path_constants.py) define their own copy on
purpose, as an independent oracle, and must not import from here.
"""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src"
