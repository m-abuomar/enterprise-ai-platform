"""Tests for eai/retrieval/keyword.py."""

import pytest

from eai.chunking.chunk import Chunk
from eai.retrieval.keyword import KeywordSearchIndex, tokenize


def make_chunk(text, cid="c1"):
    return Chunk(id=cid, text=text, source_id="x.md", chunk_index=0, metadata={})


def test_tokenize_splits_plain_words():
    assert tokenize("Hello World") == ["hello", "world"]


def test_tokenize_emits_bare_shape_code_from_compound_token():
    """Regression test for the 1.5.2 bug: a query for the bare shape
    code must match text using the fully-qualified VM.Standard.* form."""
    tokens = tokenize("VM.Standard.E2.1.Micro")
    assert "vm.standard.e2.1.micro" in tokens
    assert "e2.1.micro" in tokens


def test_keyword_index_empty_chunks_raises_value_error():
    """Regression test: rank_bm25's BM25Okapi divides by corpus_size,
    which raises an unhelpful ZeroDivisionError on an empty corpus."""
    with pytest.raises(ValueError, match="at least one chunk"):
        KeywordSearchIndex([])


def test_keyword_index_ranks_exact_match_first():
    chunks = [
        make_chunk("The E2.1.Micro shape is used.", cid="a"),
        make_chunk("Unrelated text about networking.", cid="b"),
    ]
    index = KeywordSearchIndex(chunks)
    ranked = index.rank("E2.1.Micro", n=2)
    assert ranked[0] == "a"


def test_keyword_index_respects_n():
    chunks = [make_chunk(f"chunk {i}", cid=str(i)) for i in range(5)]
    index = KeywordSearchIndex(chunks)
    assert len(index.rank("chunk", n=2)) == 2
