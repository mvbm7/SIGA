import asyncio
import json
from types import SimpleNamespace

from siga.intelligence import Fact
from siga.intelligence_provider import Config, SYNTHETIC, gemini_selection, numeric_context, provider_highlights


def test_context_is_fixed_and_excludes_user_text():
    context = numeric_context([
        Fact("total", "Etiqueta institucional privada", 7),
        Fact("total", "Não enviar esta senha", "segredo"),
        Fact("inventado", "Inválido", 12),
        Fact("valor_aquisicao", "Valor autorizado como métrica", "180.50", "BRL"),
    ])
    assert context == [{"id": 0, "tipo": "total", "unidade": "bens", "valor": 7},
                       {"id": 3, "tipo": "valor_aquisicao", "unidade": "BRL", "valor": "180.50"}]


def test_gemini_sdk_stream_manual_tools_and_prohibition(monkeypatch):
    from siga import intelligence_provider as provider

    requests = []
    usage = SimpleNamespace(prompt_token_count=10, candidates_token_count=3)

    class FakeAsync:
        def __init__(self):
            self.models = self
        async def __aenter__(self):
            return self
        async def __aexit__(self, *exception):
            pass
        async def generate_content(self, **kwargs):
            requests.append(kwargs)
            return SimpleNamespace(usage_metadata=usage, function_calls=[
                SimpleNamespace(name="executar_sql", args={"comando": "SELECT *"}),
                SimpleNamespace(name="selecionar_indicadores", args={"ids": [0]}),
            ])
        async def generate_content_stream(self, **kwargs):
            requests.append(kwargs)
            async def fragments():
                yield SimpleNamespace(text='{"destaques":', usage_metadata=None)
                yield SimpleNamespace(text='[0]}', usage_metadata=usage)
            return fragments()

    monkeypatch.setattr(provider.genai, "Client", lambda **settings: SimpleNamespace(aio=FakeAsync()))
    monkeypatch.setenv("GEMINI_API_KEY", "chave-de-teste-ficticia")
    monkeypatch.setenv("SIGEP_AI_PROVIDER", "gemini")
    monkeypatch.setenv("SIGEP_AI_BILLING_DISABLED", "true")
    config = Config("gemini", "gemini-3.8-flash", 15, 4, 0)
    events = []
    assert asyncio.run(gemini_selection(config, SYNTHETIC, lambda *values, **options: events.append(values))) == [0]
    assert len(events) == 2
    assert requests[0]["config"].automatic_function_calling.disable
    assert requests[1]["config"].response_mime_type == "application/json"
    content = requests[1]["contents"][0].parts[0].text
    assert json.loads(content)["consultas_validadas"][0] == {"erro": "Ferramenta indisponível"}
    assert "SELECT" not in content
    assert asyncio.run(provider_highlights(1, None, [Fact("total", "Dados internos", 7)])) == ([], None, None)
    assert len(requests) == 2
