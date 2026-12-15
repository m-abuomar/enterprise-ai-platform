"""Repository paths shared by the eai modules, and the finder that computes them.

Several modules need the repo root (config.yml, notes/, docker-compose.yml). Counting
`.parent` calls by hand breaks silently when a module moves, so the root is found once
here, by walking up to the folder that contains src/eai, and the modules import REPO_ROOT
and NOTES_DIR from this file. Standard library only, so the pre-commit hook can import it
without the project dependencies.

tests/support/paths.py does the same job for the tests. The tests that check the modules'
own path constants (tests/repo/test_path_constants.py) define their own root on purpose and
must not import from either file.
"""

from __future__ import annotations

from pathlib import Path


def find_repo_root(start: Path) -> Path:
    """Return the first folder at or above `start` that contains src/eai.

    `start` is usually a module's `__file__`; it is resolved first, so a relative path or a
    symlink gives the same answer as the real location. Raises RuntimeError when no folder
    above `start` contains src/eai (for example in an installed package, which has no
    src/eai next to it).
    """
    resolved = Path(start).resolve()
    for folder in (resolved, *resolved.parents):
        if (folder / "src" / "eai").is_dir():
            return folder
    raise RuntimeError(f"no folder at or above {start} contains src/eai")


REPO_ROOT = find_repo_root(Path(__file__))
NOTES_DIR = REPO_ROOT / "notes"
