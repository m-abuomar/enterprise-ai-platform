"""Tests for the first LLM interaction script."""

from unittest.mock import patch

from src.llm_first_call import get_completion


def test_get_completion_calls_ollama():
    """Verify get_completion sends a prompt and returns the response text."""
    mock_response = {"message": {"content": "Test response"}}

    with patch("src.llm_first_call.ollama.chat", return_value=mock_response) as mock_chat:
        result = get_completion("test prompt")

        assert result == "Test response"
        mock_chat.assert_called_once_with(
            model="llama3.1",
            messages=[{"role": "user", "content": "test prompt"}],
        )
