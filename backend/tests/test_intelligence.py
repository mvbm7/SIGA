import json

import httpx
import pytest

from siga.intelligence import Fact, model_highlights, model_settings


def test_ollama_receives_only_aggregate_values(monkeypatch):
    captured = {}
    client_type = httpx.Client

    def handler(request):
        captured.update(json.loads(request.content))
        return httpx.Response(200, json={"message": {"content": '{"destaques":[0]}'}})

    def client(**options):
        return client_type(transport=httpx.MockTransport(handler), **options)

    monkeypatch.setattr("siga.intelligence.httpx.Client", client)
    fact = Fact("setores", "Rótulo interno que fica no SIGA", 42)
    assert model_highlights(("http://127.0.0.1:11434", "llama3.2:latest"), [fact]) == [fact.rendered()]
    assert json.loads(captured["messages"][1]["content"]) == [
        {"id": 0, "tipo": "setores", "valor": 42, "unidade": "bens"}
    ]
    assert fact.rotulo not in json.dumps(captured)
    assert captured["format"]["type"] == "object"


@pytest.mark.parametrize("url", ["http://servidor.remoto", "https://user:senha@ollama.example", "https://[", "file:///tmp/modelo"])
def test_ollama_rejects_unsafe_configuration(monkeypatch, url):
    monkeypatch.setenv("SIGA_OLLAMA_URL", url)
    assert model_settings() is None
