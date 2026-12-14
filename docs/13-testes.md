# Testes

**Documento:** SIGA-13 · **Público:** desenvolvimento e TI.

| Camada | Comando a partir da raiz |
| --- | --- |
| Backend | `PYTHONPATH=backend .venv/bin/python -m pytest backend/tests` |
| Frontend | `npm --prefix frontend test` |
| Tipagem e build do frontend | `npm --prefix frontend run build` |
| Portal | `./scripts/docs validar` |
| PDF e DOCX | `./scripts/docs exportar` |

Use base descartável para testes de integração e ambiente de demonstração isolado para homologação. Os testes que exigem PostgreSQL precisam da configuração específica indicada no código de teste. Nunca aponte testes de integração à produção.

A validação documental usa MkDocs estrito, verifica links internos e âncoras, carrega Mermaid em Chromium sem rede, valida operações e referências do OpenAPI e gera SQL sem conexão. O workflow CI usa permissões de leitura e executa a geração local no runner.

As evidências anteriores de implantação constam no [guia Docker](DOCKER.md#evidencias-e-limites-da-homologacao). Para cada entrega, anexe resultados atuais, versão, ambiente e itens não exercitados.
