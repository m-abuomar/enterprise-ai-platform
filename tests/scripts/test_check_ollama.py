import urllib.error
import urllib.request

import pytest

from eai.scripts import check_ollama


@pytest.fixture(autouse=True)
def no_env_file(tmp_path, monkeypatch):
    """The settings read .env from the current folder; run where there is none."""
    monkeypatch.chdir(tmp_path)


class FakeResponse:
    def __init__(self, status):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def urlopen(monkeypatch):
    seen = []

    def install(result):
        def fake(url, timeout):
            seen.append((url, timeout))
            if isinstance(result, Exception):
                raise result
            return result

        monkeypatch.setattr(urllib.request, "urlopen", fake)
        return seen

    return install


def test_a_200_response_returns_0(urlopen, monkeypatch, capsys):
    seen = urlopen(FakeResponse(200))
    monkeypatch.delenv("OLLAMA_HOST", raising=False)

    assert check_ollama.main() == 0

    assert "reachable at http://localhost:11434" in capsys.readouterr().out
    assert seen == [("http://localhost:11434/api/tags", 5)]


def test_the_host_is_read_from_the_environment_at_call_time(urlopen, monkeypatch):
    seen = urlopen(FakeResponse(200))

    monkeypatch.setenv("OLLAMA_HOST", "http://one:1")
    check_ollama.main()
    monkeypatch.setenv("OLLAMA_HOST", "http://two:2")
    check_ollama.main()

    assert [url for url, _ in seen] == ["http://one:1/api/tags", "http://two:2/api/tags"]


def test_an_unexpected_status_returns_1(urlopen, capsys):
    urlopen(FakeResponse(204))

    assert check_ollama.main() == 1

    assert "unexpected status 204" in capsys.readouterr().out


@pytest.mark.parametrize("error", [urllib.error.URLError("refused"), TimeoutError("timed out")])
def test_connection_errors_and_timeouts_return_1(urlopen, capsys, error):
    urlopen(error)

    assert check_ollama.main() == 1

    assert "not reachable" in capsys.readouterr().out


def test_a_multi_line_error_is_printed_on_one_line(urlopen, capsys):
    urlopen(TimeoutError("first\n  second"))

    assert check_ollama.main() == 1

    assert "first second\n" in capsys.readouterr().out
