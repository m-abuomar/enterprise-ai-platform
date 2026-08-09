"""
Sub 0.4.3 — Document loading + chunking, the first real stage of the
RAG pipeline (load -> split -> embed -> store -> retrieve -> generate).

Uses LangChain's DirectoryLoader + RecursiveCharacterTextSplitter rather
than LlamaIndex's SimpleDirectoryReader/SentenceSplitter equivalents —
langchain-text-splitters is already a dependency (see 0.4.1/0.4.2), and
RecursiveCharacterTextSplitter is the more established default for
general markdown/text chunking. LlamaIndex remains available for later
sub-tasks if a side-by-side comparison is wanted.

Note: langchain_community.document_loaders is deprecated (sunset warning
as of langchain-community 0.4.2) in favor of standalone integration
packages, but still functional — not migrating yet, see
notes/rag-stack-overview.md.
"""

from pathlib import Path

from langchain_community.document_loaders import DirectoryLoader, TextLoader
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sentence_transformers import SentenceTransformer

_embedding_model: SentenceTransformer | None = None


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


def chunk_documents(
    docs: list[Document],
    chunk_size: int = 800,
    chunk_overlap: int = 100,
) -> list[Document]:
    """Split documents into overlapping chunks."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    return splitter.split_documents(docs)


def get_embedding_model() -> SentenceTransformer:
    """Lazily load the embedding model — avoids the download/load cost
    at import time, only pay it when actually embedding."""
    global _embedding_model
    if _embedding_model is None:
        _embedding_model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
    return _embedding_model


def embed_chunks(chunks: list[Document]) -> tuple[int, tuple[int, ...]]:
    """Embed chunks and return (count, shape) as a sanity check.
    Does not persist to the vector DB — that's a later sub-task."""
    model = get_embedding_model()
    texts = [c.page_content for c in chunks]
    embeddings = model.encode(texts)
    return len(embeddings), embeddings.shape


if __name__ == "__main__":
    notes_dir = Path(__file__).parent.parent / "notes"

    documents = load_documents(str(notes_dir))
    print(f"Loaded {len(documents)} document(s) from {notes_dir}")

    chunks = chunk_documents(documents)
    print(f"Split into {len(chunks)} chunk(s)")

    for i, chunk in enumerate(chunks[:3]):
        print(f"\n--- Chunk {i} ({len(chunk.page_content)} chars) ---")
        print(chunk.page_content[:200])

    count, shape = embed_chunks(chunks)
    print(f"\nEmbedded {count} chunk(s), shape {shape}")
