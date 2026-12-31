"""Tests for src/eai/loaders/result.py."""

from pathlib import Path

from eai.loaders.result import IngestionResult


def test_summary_counts_and_lists_errors_and_skipped_files():
    result = IngestionResult()
    result.loaded.append((Path("a.md"), 1))
    result.errored.append((Path("b.pdf"), ValueError("broken")))
    result.skipped_unsupported.append(Path("c.zip"))

    assert result.summary().splitlines() == [
        "Ingestion summary: 1 file(s) loaded, 1 skipped (unsupported), 1 errored",
        "  ERROR  b.pdf: broken",
        "  SKIP   c.zip (unsupported extension)",
    ]
