"""The rules that give a source file its doc_type."""

from pathlib import Path

DOC_TYPES = ("primary", "meta")


def doc_type_problem(value: str) -> str | None:
    """Why `value` is not a doc_type, or None when it is one."""
    if value in DOC_TYPES:
        return None
    return f"unknown doc_type {value!r}; use 'primary' or 'meta'"


def infer_doc_type(source_filename: str) -> str:
    """Classify a source file as 'meta' (process/progress documentation
    that discusses the RAG pipeline's own findings and limitations) or
    'primary' (actual project knowledge). Path-based, not content-based —
    simple and deterministic. Used to exclude meta docs from the default
    generation query (see notes/rag-v1-retrieval-generation-overview.md,
    1.4.4 Decisions) without removing them from the index — they remain
    fully searchable when explicitly queried.
    """
    # Callers may provide either a bare filename or a path, and source names
    # should be classified consistently regardless of case.
    filename = Path(source_filename).name.lower()
    meta_filenames = {"capstone-progress-log.md"}
    return "meta" if filename.endswith("-overview.md") or filename in meta_filenames else "primary"
