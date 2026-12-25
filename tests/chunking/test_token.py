"""Tests for src/eai/chunking/strategies/token.py."""

import pytest

from eai.chunking.base import (
    get_chunking_strategy,
)
from eai.chunking.strategies.token import TokenChunking


def test_token_chunking_raises_via_base_init():
    with pytest.raises(ValueError, match="must be smaller than"):
        TokenChunking(chunk_size=100, chunk_overlap=150)


def test_get_chunking_strategy_returns_token():
    strategy = get_chunking_strategy("token", chunk_size=200, chunk_overlap=20)
    assert isinstance(strategy, TokenChunking)
    assert strategy.name == "token"
