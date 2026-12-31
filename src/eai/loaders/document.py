"""The document shape that every loader returns."""


class LoadedDocument:
    """Common shape every loader plugin returns — mirrors langchain's Document
    (page_content + metadata) so downstream chunking code doesn't care which
    loader produced it."""

    def __init__(self, content: str, metadata: dict):
        self.content = content
        self.metadata = metadata
