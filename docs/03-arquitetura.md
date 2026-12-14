# Arquitetura

**Documento:** SIGA-03 · **Público:** desenvolvimento e TI.

O navegador usa a SPA Vue 3, TypeScript, Vue Router, Pinia e ECharts. O Vite recompila o frontend em desenvolvimento. Em produção, Nginx serve os arquivos estáticos e encaminha `/api` ao FastAPI/Uvicorn. O backend usa Python 3.12, Pydantic, SQLAlchemy, psycopg e Alembic com PostgreSQL 16.16. Consulte `frontend/package-lock.json`, `backend/requirements.txt` e os Dockerfiles para versões exatas.

| Caminho | Responsabilidade |
| --- | --- |
| `frontend/src/pages`, `router.ts`, `App.vue` | Telas, navegação e shell autenticado |
| `backend/siga/main.py` | Montagem dos roteadores, CORS, validação e sondas |
| `backend/siga/{assets,history,audit,stock}.py` | Operações patrimoniais, histórico, auditoria e estoque |
| `backend/siga/{auth,users,profile_security}.py` | Sessão, credenciais e segurança da conta |
| `backend/siga/intelligence*.py` | Contexto, provedores, conversas e ações confirmáveis |
| `backend/migrations/versions` | Evolução do schema |
| `deploy/`, `compose*.yaml` | Proxy, inicialização do banco e operação em contêineres |

## Decisões observadas

- **ADR-01 — Origem única:** navegador acessa a SPA e a API pelo proxy. O backend valida o Origin nas mutações protegidas.
- **ADR-02 — PostgreSQL como armazenamento persistente:** fichas, sessões, planilhas e artefatos associados persistem no banco. Backups devem abranger o volume lógico e os arquivos de configuração em separado.
- **ADR-03 — Migração e bootstrap separados:** Alembic altera o schema. A criação do titular inicial exige terminal interativo e a instalação sinaliza a conclusão para a sonda de prontidão.
- **ADR-04 — IA limitada:** a aplicação fornece contexto permitido e ferramentas controladas. Ações de escrita têm confirmação e validação na API. A integração configurável não concede acesso a SQL livre.

Erros de validação são devolvidos com código HTTP 422 e, quando aplicável, nomes dos campos. Tratadores de negócio retornam mensagens específicas e devem ser preservados em mudanças de API.

Veja [diagramas](diagramas/index.md), [modelo físico](04-banco-de-dados.md) e [contrato HTTP](12-documentacao-da-api.md).
