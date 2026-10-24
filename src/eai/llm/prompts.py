# eai/llm/prompts.py
def build_grounded_prompt(question: str, documents: list[str], metadatas: list[dict]) -> str:
    context = "\n\n".join(
        f"[Source: {meta['source']}]\n{doc}" for doc, meta in zip(documents, metadatas)
    )
    return f"""You are answering questions using only the provided context.
Cite the source filename for any claim you make. If the context doesn't
contain the answer, say so — do not guess.

Context:
{context}

Question: {question}
Answer:"""
