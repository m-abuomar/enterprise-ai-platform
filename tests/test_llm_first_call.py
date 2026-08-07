"""Tests for the first LLM interaction script."""

from unittest.mock import patch

from src.llm_first_call import (
    compare_temperatures,
    get_completion,
    get_completion_with_temperature,
)


def test_get_completion_calls_ollama():
    """Verify get_completion sends a prompt and returns the response text."""
    mock_response = {"message": {"content": "Test response"}}

    with patch("src.llm_first_call._client.chat", return_value=mock_response) as mock_chat:
        result = get_completion("test prompt")

        assert result == "Test response"
        mock_chat.assert_called_once_with(
            model="llama3.1",
            messages=[{"role": "user", "content": "test prompt"}],
        )


def test_get_completion_with_temperature():
    """Verify temperature is passed through to the Ollama call."""
    mock_response = {"message": {"content": "Temperature response"}}

    with patch("src.llm_first_call._client.chat", return_value=mock_response) as mock_chat:
        result = get_completion_with_temperature("test prompt", temperature=0.7)

        assert result == "Temperature response"
        mock_chat.assert_called_once_with(
            model="llama3.1",
            messages=[{"role": "user", "content": "test prompt"}],
            options={"temperature": 0.7},
        )


def test_compare_temperatures():
    """Verify compare_temperatures calls the model once per temperature and returns all results."""
    mock_response = {"message": {"content": "Some response"}}

    with patch("src.llm_first_call._client.chat", return_value=mock_response) as mock_chat:
        results = compare_temperatures("test prompt")

        assert mock_chat.call_count == 3
        assert set(results.keys()) == {0.0, 0.7, 1.5}
        assert all(v == "Some response" for v in results.values())
