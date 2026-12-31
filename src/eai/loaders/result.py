"""The report of one folder ingestion run."""

from pathlib import Path


class IngestionResult:
    """Per-run report from load_documents(): what loaded, what was skipped
    as unsupported, and what errored — so a batch run's outcome is fully
    visible rather than silently swallowed or aborting on the first bad file."""

    def __init__(self):
        self.loaded: list[tuple[Path, int]] = []  # (path, document count)
        self.skipped_unsupported: list[Path] = []
        self.errored: list[tuple[Path, Exception]] = []

    def summary(self) -> str:
        lines = [
            f"Ingestion summary: {len(self.loaded)} file(s) loaded, "
            f"{len(self.skipped_unsupported)} skipped (unsupported), "
            f"{len(self.errored)} errored"
        ]
        for path, exc in self.errored:
            lines.append(f"  ERROR  {path}: {exc}")
        for path in self.skipped_unsupported:
            lines.append(f"  SKIP   {path} (unsupported extension)")
        return "\n".join(lines)
