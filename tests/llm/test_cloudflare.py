"""Cloudflare Workers AI provider (Story 1.8.4). The HTTP layer is faked: no network, no token."""

import io
import json
import urllib.error

import pytest

import eai.llm.providers.cloudflare as cf
from eai.llm.base import get_llm_provider, get_llm_provider_from_config
from eai.settings import AppConfig

ACCOUNT = "acct123"
TOKEN = "secret-token-value"
MODEL = "@cf/meta/llama-3.2-3b-instruct"


class FakeResponse:
    def __init__(self, payload):
        self._body = json.dumps(payload).encode()

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def ok_payload(text="an answer"):
    return {
        "result": {
            "choices": [{"message": {"role": "assistant", "content": text}}],
            "response": text,
        },
        "success": True,
        "errors": [],
        "messages": [],
    }


@pytest.fixture
def calls(monkeypatch):
    """Capture each request urlopen receives and answer with a good payload."""
    seen = []

    def fake_urlopen(request, timeout=None):
        seen.append({"request": request, "timeout": timeout})
        return FakeResponse(ok_payload())

    monkeypatch.setattr(cf.urllib.request, "urlopen", fake_urlopen)
    return seen


def respond_with(monkeypatch, payload):
    monkeypatch.setattr(
        cf.urllib.request, "urlopen", lambda request, timeout=None: FakeResponse(payload)
    )


def fail_with_http(monkeypatch, status, body):
    def fake_urlopen(request, timeout=None):
        raise urllib.error.HTTPError(
            request.full_url, status, "error", {}, io.BytesIO(json.dumps(body).encode())
        )

    monkeypatch.setattr(cf.urllib.request, "urlopen", fake_urlopen)


def make(**kwargs):
    return get_llm_provider(
        "cloudflare", model=MODEL, account_id=ACCOUNT, api_token=TOKEN, **kwargs
    )


def test_generate_returns_the_message_content(calls):
    assert make().generate("hi") == "an answer"
    assert len(calls) == 1


def test_request_url_headers_and_body(calls):
    make(temperature=0.0).generate("hello")

    request = calls[0]["request"]
    assert request.full_url == (
        f"https://api.cloudflare.com/client/v4/accounts/{ACCOUNT}/ai/run/{MODEL}"
    )
    assert request.get_method() == "POST"
    assert request.get_header("Authorization") == f"Bearer {TOKEN}"
    assert request.get_header("Content-type") == "application/json"
    body = json.loads(request.data)
    assert body["messages"] == [{"role": "user", "content": "hello"}]
    assert body["temperature"] == 0.0
    assert body["max_tokens"] == 512


def test_timeout_and_max_tokens_are_configurable(calls):
    make(timeout=30, max_tokens=64).generate("p")

    assert calls[0]["timeout"] == 30
    assert json.loads(calls[0]["request"].data)["max_tokens"] == 64


def test_keep_alive_is_accepted_and_ignored(calls):
    make(keep_alive="10m").generate("p")

    assert "keep_alive" not in json.loads(calls[0]["request"].data)


def test_falls_back_to_the_response_field_when_choices_are_absent(monkeypatch):
    respond_with(monkeypatch, {"result": {"response": "older shape"}, "success": True})

    assert make().generate("p") == "older shape"


def test_a_cut_off_answer_raises(monkeypatch):
    payload = ok_payload("Half an")
    payload["result"]["choices"][0]["finish_reason"] = "length"
    respond_with(monkeypatch, payload)

    with pytest.raises(
        cf.CloudflareError, match=r"cut off at the output limit of 512 tokens \(llm.max_tokens\)"
    ):
        make().generate("p")


def test_unexpected_response_shape_raises(monkeypatch):
    respond_with(monkeypatch, {"result": {"something": "else"}, "success": True})

    with pytest.raises(cf.CloudflareError, match="unexpected response"):
        make().generate("p")


def test_http_429_explains_the_daily_allocation(monkeypatch):
    body = {"success": False, "errors": [{"code": 3036, "message": "used up"}]}
    fail_with_http(monkeypatch, 429, body)

    with pytest.raises(cf.CloudflareError) as excinfo:
        make().generate("p")

    assert "429" in str(excinfo.value)
    assert "daily" in str(excinfo.value)


def test_other_http_errors_carry_status_and_message(monkeypatch):
    fail_with_http(monkeypatch, 500, {"success": False, "errors": [{"code": 1, "message": "boom"}]})

    with pytest.raises(cf.CloudflareError) as excinfo:
        make().generate("p")

    assert "500" in str(excinfo.value)
    assert "boom" in str(excinfo.value)


def test_errors_never_contain_the_token(monkeypatch):
    fail_with_http(monkeypatch, 401, {"success": False, "errors": [{"message": "bad token"}]})

    with pytest.raises(cf.CloudflareError) as excinfo:
        make().generate("p")

    assert TOKEN not in str(excinfo.value)


def test_success_false_on_http_200_raises(monkeypatch):
    respond_with(
        monkeypatch, {"success": False, "errors": [{"code": 5007, "message": "No such model"}]}
    )

    with pytest.raises(cf.CloudflareError, match="No such model"):
        make().generate("p")


def test_network_failure_raises_a_readable_error(monkeypatch):
    def fake_urlopen(request, timeout=None):
        raise urllib.error.URLError("name resolution failed")

    monkeypatch.setattr(cf.urllib.request, "urlopen", fake_urlopen)

    with pytest.raises(cf.CloudflareError, match="could not reach"):
        make().generate("p")


def test_missing_credentials_fail_fast_and_name_both_variables(monkeypatch, tmp_path):
    monkeypatch.delenv("CLOUDFLARE_ACCOUNT_ID", raising=False)
    monkeypatch.delenv("CLOUDFLARE_API_TOKEN", raising=False)
    monkeypatch.chdir(tmp_path)  # no .env file in the working directory

    with pytest.raises(ValueError) as excinfo:
        get_llm_provider("cloudflare", model=MODEL)

    assert "CLOUDFLARE_ACCOUNT_ID" in str(excinfo.value)
    assert "CLOUDFLARE_API_TOKEN" in str(excinfo.value)


def test_credentials_come_from_the_environment(calls, monkeypatch, tmp_path):
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "env-account")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "env-token")
    monkeypatch.chdir(tmp_path)

    get_llm_provider("cloudflare", model=MODEL).generate("p")

    request = calls[0]["request"]
    assert "/accounts/env-account/" in request.full_url
    assert request.get_header("Authorization") == "Bearer env-token"


def test_answer_from_context_sends_the_grounded_prompt(calls):
    answer = make().answer_from_context("What?", ["some text"], [{"source": "a.md"}])

    assert answer == "an answer"
    sent = json.loads(calls[0]["request"].data)["messages"][0]["content"]
    assert "[Source: a.md]\nsome text" in sent
    assert sent.endswith("Question: What?\nAnswer:")


def test_built_from_config_with_the_standard_keyword_arguments(calls, monkeypatch, tmp_path):
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "env-account")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "env-token")
    monkeypatch.chdir(tmp_path)
    config = AppConfig()
    config.llm.provider = "cloudflare"
    config.llm.model_name = MODEL

    provider = get_llm_provider_from_config(config)

    assert provider.generate("p") == "an answer"


def test_llm_config_max_tokens_reaches_the_cloudflare_provider(monkeypatch):
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "account")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "token")
    config = AppConfig.model_validate({"llm": {"provider": "cloudflare", "max_tokens": 64}})

    assert get_llm_provider_from_config(config).max_tokens == 64


def test_llm_config_timeout_reaches_the_cloudflare_provider(monkeypatch):
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "account")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "token")
    config = AppConfig.load()
    config.llm.provider = "cloudflare"
    config.llm.timeout = 33

    provider = get_llm_provider_from_config(config)

    assert provider.timeout == 33


def test_cloudflare_provider_has_the_default_timeout(calls):
    make().generate("p")

    assert calls[0]["timeout"] == 120


def test_an_http_error_without_json_still_reports_the_status(monkeypatch):
    def fake_urlopen(request, timeout=None):
        body = io.BytesIO(b"<html>Bad gateway</html>")
        raise urllib.error.HTTPError(request.full_url, 502, "Bad Gateway", {}, body)

    monkeypatch.setattr(cf.urllib.request, "urlopen", fake_urlopen)

    with pytest.raises(cf.CloudflareError, match="^Workers AI returned HTTP 502: $"):
        make().generate("p")
