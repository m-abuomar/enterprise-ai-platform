"""Repository paths shared by the tests that start processes or load source files.

Kept apart from the MCP helpers because the paths are not MCP specific. Tests that check
the `eai` modules' own path constants (tests/repo/test_path_constants.py) define their own copy on
purpose, as an independent oracle, and must not import from here.
"""

from pathlib import Path


def _find_repo_root() -> Path:
    """Walk up from this file to the first folder that contains src/eai."""
    for folder in Path(__file__).resolve().parents:
        if (folder / "src" / "eai").is_dir():
            return folder
    raise RuntimeError(f"no parent folder of {__file__} contains src/eai")


REPO_ROOT = _find_repo_root()
SRC = REPO_ROOT / "src"
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures"
