"""Unit test per il client STS quando il server non risponde.

Usa solo il loopback: una porta chiusa (rifiuto) e un server muto (nessuna risposta).
"""
import socket
from types import SimpleNamespace

import pytest
import requests

from app.sts import client as sts


@pytest.fixture
def send(monkeypatch):
    """Invia una fattura finta all'URL dato, contando le richieste."""
    monkeypatch.setenv("STS_USERNAME", "u")
    monkeypatch.setenv("STS_DEBUG", "false")
    monkeypatch.setattr(sts, "REQUEST_TIMEOUT", (0.3, 0.3))
    monkeypatch.setattr(sts, "build_inserimento_payload", lambda *a: "<x/>")
    monkeypatch.setattr(sts, "build_cancellazione_payload", lambda *a: "<x/>")

    def _send(url=None, exc=None, method="send_inserimento"):
        client = sts.STSClient()
        client.calls = 0
        real_post = client._session.post

        def post(*args, **kwargs):
            client.calls += 1
            if exc:
                raise exc
            return real_post(*args, **kwargs)

        monkeypatch.setattr(client._session, "post", post)
        client.endpoint = url or "http://127.0.0.1:1/"
        result = getattr(client, method)(SimpleNamespace(protocollo_sts="P1"), None)
        assert client.calls == 1, "nessun nuovo tentativo automatico"
        assert result["success"] is False
        return result

    return _send


def test_timeout_total_is_below_gunicorn_worker_timeout():
    assert sum(sts.REQUEST_TIMEOUT) < 30


def test_connection_refused_is_unreachable(send):
    result = send("http://127.0.0.1:1/")
    assert result["connection"] == "unreachable"
    assert "non è stata inviata" in result["message"]


def test_connect_timeout_is_unreachable(send):
    result = send(exc=requests.exceptions.ConnectTimeout("lento"))
    assert result["connection"] == "unreachable"


def test_silent_server_has_unknown_outcome(send):
    with socket.create_server(("127.0.0.1", 0)) as server:
        result = send(f"http://127.0.0.1:{server.getsockname()[1]}/")
    assert result["connection"] == "no_answer"
    assert "potrebbe essere già arrivata" in result["message"]


def test_dropped_connection_has_unknown_outcome(send):
    result = send(exc=requests.exceptions.ConnectionError("Connection aborted."))
    assert result["connection"] == "no_answer"


def test_cancel_has_its_own_message(send):
    result = send("http://127.0.0.1:1/", method="send_cancellazione")
    assert "non è stato annullato" in result["message"]
