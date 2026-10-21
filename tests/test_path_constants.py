"""Path-constant audit: every file path a module computes from its own location must still
resolve after the module was relocated (Story 1.7.5, step 6).

Background: modules moved from the repo root into src/eai/, so paths written as
`Path(__file__).parent.parent...` silently point somewhere else when a module moves again.
Nothing fails until the file is first needed. These tests run in the repo checkout and
inside the app container (where the repo root is /app) and fail at once on a wrong depth.

The repo root is taken from this file's location (tests/ sits directly under it), so the
expected value does not depend on the working directory.
"""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]

# (module, attribute, kind)
#   root         must equal the repo root
#   file         must be an existing file inside the repo
#   output_path  written by a script and may not exist yet: its parent folder must exist
PATH_CONSTANTS = [
    ("eai.settings", "DEFAULT_CONFIG_PATH", "file"),
    ("eai.evaluation.golden_set", "REPO_ROOT", "root"),
    ("eai.evaluation.golden_set", "DEFAULT_GOLDEN_SET", "file"),
    ("eai.evaluation.results", "RESULTS_DIR", "output_path"),
    ("eai.scripts.check_env_sync", "REPO_ROOT", "root"),
    ("eai.scripts.check_env_sync", "COMPOSE_FILE", "file"),
    ("eai.scripts.check_env_sync", "ENV_EXAMPLE", "file"),
    ("eai.scripts.vector_db_comparison", "RESULTS_PATH", "output_path"),
]


@pytest.mark.parametrize(
    ("module_name", "attribute", "kind"),
    PATH_CONSTANTS,
    ids=[f"{module}.{attr}" for module, attr, _ in PATH_CONSTANTS],
)
def test_path_constant_resolves(module_name, attribute, kind):
    path = Path(getattr(importlib.import_module(module_name), attribute)).resolve()

    if kind == "root":
        assert path == REPO_ROOT
        return

    assert REPO_ROOT in path.parents, f"{path} is outside the repo root {REPO_ROOT}"
    if kind == "file":
        assert path.is_file(), f"{path} does not exist"
    else:
        assert path.parent.is_dir(), f"folder {path.parent} does not exist"


# The two notes folders below are built inside functions (not module constants), so these
# tests repeat the module's own expression. Change the test whenever the module's changes.


def test_rag_pipeline_demo_notes_folder_resolves():
    module = importlib.import_module("eai.rag_pipeline")

    notes = Path(module.__file__).parent.parent.parent / "notes"

    assert notes.resolve() == REPO_ROOT / "notes"
    assert any(notes.glob("*.md")), f"no markdown notes in {notes}"


def test_vector_db_comparison_notes_folder_resolves():
    module = importlib.import_module("eai.scripts.vector_db_comparison")

    notes = Path(module.__file__).parent.parent.parent.parent / "notes"

    assert notes.resolve() == REPO_ROOT / "notes"
    assert any(notes.glob("*.md")), f"no markdown notes in {notes}"


def test_configured_golden_set_path_resolves_from_the_repo_root():
    from eai.settings import AppConfig

    dataset = AppConfig.load().evaluation.dataset

    assert (REPO_ROOT / dataset).is_file(), f"{dataset!r} (evaluation.dataset) not found"
