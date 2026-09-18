"""
Sub 0.4.1 — Hello-world check that LangChain, LlamaIndex, and
sentence-transformers are installed and importable, with one
trivial call from each.
"""

from langchain_core.prompts import PromptTemplate
from llama_index.core import Document
from sentence_transformers import SentenceTransformer


def check_langchain() -> str:
    """Fill a LangChain PromptTemplate and return the rendered prompt."""
    template = PromptTemplate.from_template("Summarize the following text in one sentence: {text}")
    rendered = template.format(text="LangChain lets you build LLM pipelines.")
    return rendered


def check_llama_index() -> Document:
    """Create a LlamaIndex Document object."""
    return Document(text="This is a sample document for LlamaIndex.")


def check_sentence_transformers() -> tuple[int, int]:
    """Encode one sentence and return the embedding shape."""
    model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
    embedding = model.encode(["Hello from the RAG stack."])
    return embedding.shape


if __name__ == "__main__":
    print("LangChain check:")
    print(" ", check_langchain())

    print("\nLlamaIndex check:")
    doc = check_llama_index()
    print(" ", doc)

    print("\nsentence-transformers check:")
    shape = check_sentence_transformers()
    print(f"  Embedding shape: {shape}")
