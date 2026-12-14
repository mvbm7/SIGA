# SIGA

Sistema de Gestão Patrimonial.

## Demonstração local

Com Python, Node.js, npm e PostgreSQL disponíveis, execute:

```bash
./scripts/siga preparar
./scripts/siga isolado
```

O script solicita as senhas das contas fictícias e inicia a interface em http://127.0.0.1:5173/.

## Análise inteligente com Ollama

Com o serviço Ollama ativo e `llama3.2:latest` instalado, inicie uma nova demonstração:

```bash
SIGA_OLLAMA_URL=http://127.0.0.1:11434 \
SIGA_OLLAMA_MODELO=llama3.2:latest \
./scripts/siga isolado
```

Abra **Análise inteligente** após entrar. O SIGA calcula os indicadores e o modelo seleciona destaques entre os resultados. A pergunta e os rótulos internos permanecem no SIGA.

Para outra instalação, configure `SIGA_OLLAMA_URL` e `SIGA_OLLAMA_MODELO` no ambiente do backend. O acesso remoto usa HTTPS. Caso o proxy exija autenticação Bearer, defina `SIGA_OLLAMA_TOKEN` no ambiente local. Com o Ollama indisponível, os indicadores calculados continuam disponíveis.

## Login por e-mail

Na demonstração, use `titular.demo@siga.example` ou `estagiario.demo@siga.example` e a senha escolhida ao iniciar. Em um banco de demonstração já existente, execute a migração e rode novamente `./scripts/siga demo` para vincular os endereços fictícios às contas de demonstração.

Para atualizar um ambiente existente, aplique a migração `0008` com `./scripts/siga migrar`. Antes de disponibilizar a nova tela de login, vincule um e-mail confirmado a cada conta anterior, incluindo pelo menos uma conta de titular. Execute no diretório do projeto:

```bash
cd backend
../.venv/bin/python -m siga.account_email usuario_anterior pessoa@instituicao.example
```

Use a configuração de banco do ambiente de destino. As contas novas já recebem o e-mail no cadastro. A vinculação preserva a senha, o perfil e o histórico.

## Conquistas em demonstração

Aplique a revisão `0012` com `./scripts/siga migrar` em ambientes existentes. Em banco descartável, inicie com os seguintes parâmetros e a data de início desejada:

```bash
SIGA_CONQUISTAS_MODO=demonstracao \
SIGA_CONQUISTAS_INICIO=2026-01-01 \
./scripts/siga isolado
```

Entre como estagiário e ative a participação em **Meu perfil → Meu desempenho**. A exibição do nome no ranking é opcional. Titulares acessam **Gerenciar desafios** nos destaques da Visão geral. Para ambiente institucional, configure `SIGA_CONQUISTAS_MODO=institucional` e a data acordada. Nesse modo, um titular precisa validar a contribuição antes que ela pontue.

## Central Meu Perfil

Em ambientes existentes, atualize as dependências, aplique a revisão `0014` com `./scripts/siga migrar` e reinicie a API. O avatar no cabeçalho abre as abas de perfil. A adesão ao segundo fator é voluntária. Para disponibilizar o recurso, gere uma chave Fernet e salve-a como `SIGA_TOTP_KEY` na configuração protegida da instalação.

```bash
.venv/bin/python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
```

Proteja a chave e preserve uma cópia segura separada do backup do banco. As réplicas da mesma instalação devem usar a mesma chave. Sem ela, o segundo fator de contas já protegidas fica indisponível. Execute `./scripts/siga limpar-eventos-de-seguranca` diariamente no ambiente para aplicar a retenção de 90 dias também nos dias sem acessos.

## SIGA Inteligência

Atualize as dependências com `./scripts/siga preparar`, aplique a migração aditiva `0015` com `./scripts/siga migrar` e reinicie a API. A aba **Análise inteligente** inclui conversas privadas, consultas e processamento local de anexos.

Para homologar o Gemini gratuito, configure no ambiente do backend `SIGEP_AI_PROVIDER=gemini`, `GEMINI_MODEL=gemini-3.8-flash` e `GEMINI_API_KEY`. Use um projeto Google sem faturamento habilitado e confirme isso com `SIGEP_AI_BILLING_DISABLED=true` antes de executar `./scripts/siga testar-gemini --operador email-da-conta-local`. O teste envia somente uma entrada fictícia fixa. O chatbot mantém os dados institucionais no SIGA. O Ollama permanece selecionável pela configuração documentada acima. A busca de anexos usa PostgreSQL textual e funciona sem pgvector.

## Implantação com Docker

A implantação usa contêineres Linux com Vue/Nginx, FastAPI e PostgreSQL 16.
Copie `.env.production.example` para `.env.production`, preencha as senhas com valores próprios e siga o
[guia de implantação Docker](docs/DOCKER.md) para criar o titular inicial, iniciar os serviços,
transferir imagens offline ou restaurar backups.

## Portal de documentação

Os manuais de uso, desenvolvimento e implantação estão reunidos no portal
MkDocs Material. Execute os comandos a partir da raiz do repositório.

```bash
./scripts/docs preparar
./scripts/docs validar
./scripts/docs servir
```

Abra `http://127.0.0.1:8000/`. Depois de editar os arquivos Markdown autorizados
em `docs/`, reinicie a visualização para reconstruir as fontes e os diagramas.
O build usa Python 3.12, venv, Node.js 24, npm e Chromium. Para usar um Chromium
local, defina `DOCS_CHROMIUM` com o caminho do executável antes de rodar os scripts.

```bash
./scripts/docs gerar      # portal estático em site/
./scripts/docs exportar   # PDF e DOCX em release/documentacao/
```

A exportação requer Pandoc, XeLaTeX, fonte DejaVu Sans e pacotes LaTeX para
português. O navegador usa apenas recursos locais durante a leitura do portal.
A preparação inicial pode precisar baixar dependências aprovadas.
O portal completo deve permanecer restrito ao TI autorizado. Para disponibilizar
na intranet, siga as instruções de acesso no capítulo de segurança. O workflow
do GitHub Actions executa validações e dispensa configuração de publicação.
