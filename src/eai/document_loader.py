"""
Sub 0.4.3 — Document loading, the first stage of the RAG pipeline
(load -> split -> embed -> store -> retrieve -> generate).

As of 1.2.3: chunking and embedding moved out to src/chunking.py and
src/embeddings.py. This module now only loads raw documents from disk —
see notes/embeddings-chunking-overview.md for the design rationale.

Uses LangChain's DirectoryLoader rather than LlamaIndex's
SimpleDirectoryReader equivalent — langchain-text-splitters was already
a dependency at the time this module was first written (0.4.1/0.4.2).

Note: langchain_community.document_loaders is deprecated (sunset warning
as of langchain-community 0.4.2) in favor of standalone integration
packages, but still functional — not migrating yet, see
notes/rag-stack-overview.md.
"""

from langchain_community.document_loaders import DirectoryLoader, TextLoader
from langchain_core.documents import Document


def load_documents(source_dir: str, glob: str = "**/*.md") -> list[Document]:
    """
    Load documents from a directory.

    Skips files that fail to load (e.g. binary files matching the glob,
    empty files) rather than raising, and prints a warning per skip —
    keeps a mixed-content directory from blocking the whole pipeline.
    """
    loader = DirectoryLoader(
        source_dir,
        glob=glob,
        loader_cls=TextLoader,
        loader_kwargs={"autodetect_encoding": True},
        silent_errors=True,  # skip unreadable files instead of raising
    )
    docs = loader.load()

    # DirectoryLoader with silent_errors still returns empty Documents for
    # zero-byte files — filter those out explicitly.
    docs = [d for d in docs if d.page_content.strip()]

    if not docs:
        print(f"Warning: no loadable documents found in {source_dir!r} matching {glob!r}")

    return docs


if __name__ == "__main__":
    from pathlib import Path

    notes_dir = Path(__file__).parent.parent / "notes"

    documents = load_documents(str(notes_dir))
    print(f"Loaded {len(documents)} document(s) from {notes_dir}")

    for doc in documents[:3]:
        source = doc.metadata.get("source", "unknown")
        print(f"\n--- {source} ({len(doc.page_content)} chars) ---")
        print(doc.page_content[:200])
