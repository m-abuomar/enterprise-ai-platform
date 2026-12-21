"""The Ollama stub used by the MCP `ask` test (2.3.4): no Chroma, no models, no subprocess."""

from eai.llm.providers.ollama import OllamaProvider
from tests.mcp.support.mcp_test_helpers import port_is_open
from tests.mcp.support.ollama_stub import STUB_ANSWER, ollama_stub


def test_the_stub_answers_the_real_ollama_provider_and_records_the_request():
    with ollama_stub() as (url, requests):
        provider = OllamaProvider(model="llama3.2", host=url)
        answer = provider.generate("hello")

    assert answer == STUB_ANSWER
    assert len(requests) == 1
    path, body = requests[0]
    assert path == "/api/chat"
    assert body["model"] == "llama3.2"
    assert body["stream"] is False
    assert body["messages"] == [{"role": "user", "content": "hello"}]


def test_the_stub_port_is_closed_after_the_block():
    with ollama_stub() as (url, _requests):
        port = int(url.rsplit(":", 1)[1])
        assert port_is_open(port)

    assert not port_is_open(port)


def test_a_delay_holds_the_answer_back_but_the_request_is_recorded_first():
    import json
    import threading
    import time
    import urllib.request

    answered = []

    with ollama_stub(delay=1.0) as (url, requests):

        def call():
            request = urllib.request.Request(
                url + "/api/chat",
                data=json.dumps({"model": "m"}).encode(),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=10) as response:
                response.read()
            answered.append(time.monotonic())

        began = time.monotonic()
        thread = threading.Thread(target=call)
        thread.start()
        while not requests and time.monotonic() < began + 5:
            time.sleep(0.01)
        answered_before_recorded = bool(answered)
        thread.join(10)

    assert len(requests) == 1
    assert answered_before_recorded is False
    assert answered[0] - began >= 1.0
