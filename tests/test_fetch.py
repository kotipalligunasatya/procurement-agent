import httpx
import pytest

from app.tools import procurement_tools as tools


def fake_server(monkeypatch, statuses):
    calls = []

    def fake_get(url, timeout):
        calls.append(url)
        status = statuses[len(calls) - 1]
        return httpx.Response(status, json={"ok": True}, request=httpx.Request("GET", url))

    monkeypatch.setattr(tools.httpx, "get", fake_get)
    monkeypatch.setattr(tools.time, "sleep", lambda seconds: None)
    return calls


def test_recovers_after_server_errors(monkeypatch):
    calls = fake_server(monkeypatch, [500, 503, 200])
    assert tools.fetch("/x") == {"ok": True}
    assert len(calls) == 3


@pytest.mark.parametrize("statuses, attempts", [([404], 1), ([500, 500, 500], 3)])
def test_gives_up(monkeypatch, statuses, attempts):
    calls = fake_server(monkeypatch, statuses)
    with pytest.raises(httpx.HTTPStatusError):
        tools.fetch("/x")
    assert len(calls) == attempts