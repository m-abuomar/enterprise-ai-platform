"""Tests for src/eai/loaders/doc_type.py."""

import pytest

from eai.loaders.doc_type import infer_doc_type


@pytest.mark.parametrize(
    "filename,expected_doc_type",
    [
        ("oci-compute.md", "primary"),
        ("dev-environment.md", "primary"),
        ("vector-databases-overview.md", "meta"),
        ("rag-v1-ingestion-overview.md", "meta"),
        ("rag-v1-retrieval-generation-overview.md", "meta"),
        ("capstone-progress-log.md", "meta"),
        (
            "some-new-file-nobody-has-written-yet.md",
            "primary",
        ),  # confirms the default branch, not just special cases
    ],
)
def test_infer_doc_type(filename, expected_doc_type):
    assert infer_doc_type(filename) == expected_doc_type
