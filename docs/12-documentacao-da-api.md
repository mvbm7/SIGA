# Documentação da API

**Documento:** SIGA-12 · **Classificação:** acesso técnico autorizado.

Consulte o [catálogo de operações](assets/operacoes.md) para localizar uma rota por módulo.
Baixe o [OpenAPI JSON](assets/openapi.json) gerado de `FastAPI.app.openapi()` no build documental. O arquivo reúne rotas, métodos, parâmetros, modelos de entrada e respostas declaradas pelo código. `x-siga-dependencias` lista dependências FastAPI detectadas. Regras internas de perfil, propriedade, estado, disponibilidade e mensagens condicionais também devem ser conferidas nos handlers do backend.

| Área | Verificação adicional |
| --- | --- |
| Login e segundo fator | Origem correta. Credenciais inválidas e bloqueios por tentativa têm tratamento próprio |
| Fichas, histórico e relatórios | Sessão, referências e parâmetros válidos. Conflitos e ausência de registros dependem da operação |
| Estoque | Ambos os perfis. Estado, disponibilidade, justificativa e idempotência podem ser exigidos |
| Auditoria e duplicidades | Titular para operações de auditoria e decisão de duplicidade. Confira autoria e estado para ações de auditoria |
| Perfil, sessões e conversas | Preferências e recursos da própria conta |
| Administração de usuários e desafios | Titular e condição de habilitação aplicável |

`GET /api/saude` pode ser usado para diagnóstico local, por exemplo `curl --fail http://127.0.0.1:8080/api/saude`. Na mesma origem, o cliente trata HTTP 401 como necessidade de autenticação, 403 como acesso negado e 422 como validação de dados. `GET /api/prontidao` é uma sonda operacional excluída do contrato pelo próprio backend. A aplicação mantém as rotas de documentação interativa desligadas.

## Exemplo de integração

Em um ambiente local de teste, `GET /api/saude` responde HTTP 200 com
`{"status":"ok","versao":"0.1.0"}` quando o banco está disponível. Para um
exemplo de rota autenticada sem escrita, consulte `GET /api/estoque` com uma
sessão de teste estabelecida na mesma origem. O OpenAPI documenta os parâmetros
e modelos aceitos. Evite inserir cookies ou credenciais em trechos de exemplo.
