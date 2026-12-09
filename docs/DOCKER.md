# Implantação do SIGA com Docker

## Arquitetura

No desenvolvimento, o Vue 3 usa Vite e o proxy local para a API FastAPI. A API usa Python 3.12, FastAPI 0.165.2, SQLAlchemy 2.1.10, psycopg 3.3.9 e Alembic 1.20.1. O PostgreSQL local analisado é 16.16. O Docker mantém a mesma arquitetura modular, as rotas `/api` e a origem única. O frontend é compilado com Node.js 24 e o lockfile npm. O runtime web usa Nginx 1.28 Alpine e o banco usa a imagem oficial PostgreSQL 16.16 Bookworm.

```mermaid
flowchart LR
    browser[Navegador] -->|HTTP local 8080| web[Nginx e Vue]
    web -->|/api| api[FastAPI e Uvicorn]
    api -->|Rede interna| db[(PostgreSQL 16.16)]
    migrate[Alembic e titular inicial] --> db
    db --> volume[(Volume postgres_data)]
```

- `compose.yaml` contém a configuração de execução. `compose.build.yaml` acrescenta os contextos de build.
- `backend/Dockerfile` e `frontend/Dockerfile` constroem as imagens em estágios. A API e o Nginx executam como usuários não root.
- `deploy/nginx.conf` encaminha uploads de até 500 MB e respostas em fluxo e resolve as rotas do Vue diretamente. `deploy/postgres-init.sh` cria a identidade SQL da aplicação sem privilégios de superusuário.
- O volume nomeado guarda fichas, histórico, sessões, planilhas e suas partes, fotos, anexos da Inteligência e demais registros de PostgreSQL. Arquivos temporários de upload e relatórios gerados sob demanda são transitórios.
- O PostgreSQL e a API ficam sem publicação de portas no host. O Nginx é o único serviço publicado e usa loopback por padrão. Os serviços permanentes usam `unless-stopped`, com healthchecks, rotação de logs e encerramento gracioso.
- A imagem guarda apenas dependências e código. O contexto exclui arquivos de ambiente, backups, dados locais e Vault. Mantenha o arquivo de produção privado, com permissões do sistema, e restrinja o acesso administrativo ao Docker.

## Pré-requisitos

No Linux Mint, confira `docker version`, `docker compose version` e `docker info --format '{{.OSType}}/{{.Architecture}}'`. O usuário precisa ter acesso autorizado ao daemon. Para desenvolvimento, continue usando `./scripts/siga preparar` e `./scripts/siga isolado` com o ambiente local. O projeto Compose de produção usa `siga-production` e `siga_producao`, sem reutilizar o banco original `siga`.

No Windows 11, confirme virtualização ativa, WSL 2 quando esse for o backend escolhido, espaço para imagens, dados e backups e permissão para instalar o Docker Desktop. Abra o Docker Desktop no modo de contêineres Linux e confirme com o mesmo comando `docker info`. Escolha um artefato com a arquitetura do motor de destino, por exemplo `linux/amd64` em Windows x86-64. [Instalação oficial no Windows](https://docs.docker.com/desktop/setup/install/windows-install/).

A documentação do Docker inclui uso educacional entre as hipóteses gratuitas e lista condições para organizações maiores e entidades governamentais. A instituição deve verificar sua categoria de uso e aceitar os termos aplicáveis antes da instalação. [Licença do Docker Desktop](https://docs.docker.com/subscription-billing/desktop-license/).

## Configuração de produção

Crie `.env.production` a partir de `.env.production.example` e preencha em um editor local. Em Linux, use `umask 077` antes de copiar. Em Windows, mantenha a pasta em um diretório com ACL restrita. Use duas senhas distintas geradas em um gerenciador. Valores com caracteres interpretados pelo Compose devem ficar entre aspas simples no arquivo de ambiente. Evite imprimir `docker compose config` completo, pois ele inclui valores resolvidos.

| Variável | Uso |
| --- | --- |
| `SIGA_POSTGRES_PASSWORD` | Conta administrativa do PostgreSQL, usada na instalação. |
| `SIGA_DB_PASSWORD` | Conta SQL `siga_app`, usada pela aplicação e migrations. |
| `SIGA_IMAGE_TAG` | Tag igual nas imagens do frontend e backend. Use uma tag nova a cada entrega. |
| `SIGA_BIND_HOST`, `SIGA_WEB_PORT` | Interface e porta do host, padrão `127.0.0.1:8080`. |
| `SIGA_ORIGIN` | URL inteira que o navegador usa, com esquema e porta quando aplicável, sem barra final. |
| `SIGA_TOTP_KEY` | Chave Fernet opcional que habilita 2FA. Guarde cópia protegida junto com o plano de recuperação. |
| `SIGA_OLLAMA_URL`, `SIGA_OLLAMA_MODELO`, `SIGA_OLLAMA_TOKEN` | Provedor externo opcional. Use endereço alcançável pela API e HTTPS para servidor remoto. |
| `SIGEP_AI_PROVIDER`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `SIGEP_AI_BILLING_DISABLED` | Configuração opcional do provedor. A política de dados do SIGA permanece em vigor. |
| `SIGA_CONQUISTAS_MODO`, `SIGA_CONQUISTAS_INICIO` | Deixe vazias até a data institucional ser aprovada. |

As credenciais do PostgreSQL são aplicadas na primeira inicialização do volume. Para trocar uma senha depois, faça rotação explícita no PostgreSQL e depois atualize o arquivo privado e recrie os serviços que usam a credencial.

## Construção e primeira inicialização no Linux Mint

```bash
umask 077
cp -n .env.production.example .env.production
# Preencha o arquivo local antes de executar os próximos comandos.
docker compose --env-file .env.production config --quiet
docker compose --env-file .env.production pull db
docker compose --env-file .env.production -f compose.yaml -f compose.build.yaml build api web
docker compose --env-file .env.production up -d --wait db
docker compose --env-file .env.production run --rm --no-deps migrate
docker compose --env-file .env.production run --rm --no-deps migrate python -m siga.bootstrap_production
docker compose --env-file .env.production up -d --wait --no-build --pull never
curl -fsS http://127.0.0.1:8080/api/prontidao
```

A inicialização solicita nome, e-mail e senha em terminal interativo. A senha usa entrada oculta e é convertida pelo mesmo scrypt do login. O comando cria somente um titular e registra a conclusão na mesma transação. A partir daí pode ser repetido sem alterar contas, senhas ou dados. Um banco já populado sem marca de inicialização exige análise pelo responsável. A criação posterior de usuários continua na tela autorizada do titular.

As migrations preservam tabelas, funções, gatilhos, índices e permissões de aplicação. Os dois perfis são definidos no sistema. Categorias, salas, setores e prédios institucionais entram pelo cadastro legítimo da instalação. O provisionamento começa com volume novo e não transfere dados do desenvolvimento. Seeds e testes existentes exigem ambiente fictício e nomes de banco próprios.

## Implantação offline no Windows 11

O pacote atualizado `siga-0.1.0-docker.2-windows-x64` inclui o arquivo `siga-0.1.0-docker.2-linux-amd64.tar` e o roteiro exato `INSTALAR-WINDOWS.md`. Os comandos abaixo usam a tag padrão como exemplo para construir novas entregas.

No Linux, após a compilação e os testes, confirme as três referências com `docker compose --env-file .env.production config --images`. Para a tag padrão:

```bash
mkdir -p release
docker image inspect siga-backend:0.1.0 siga-frontend:0.1.0 postgres:16.16-bookworm --format '{{index .RepoTags 0}} {{.Os}}/{{.Architecture}} {{.Id}}'
docker image save -o release/siga-0.1.0.tar siga-backend:0.1.0 siga-frontend:0.1.0 postgres:16.16-bookworm
(cd release && sha256sum siga-0.1.0.tar > siga-0.1.0.tar.sha256)
```

Transfira pelo meio aprovado o TAR, o checksum, `compose.yaml`, `.env.production.example`, `deploy/postgres-init.sh`, `deploy/Backup.ps1` e este guia. Preserve a estrutura de diretórios e o formato LF dos scripts Linux. Transfira configurações e eventuais backups por canal separado e protegido. Guarde a imagem anterior para recuperação. [Backup de imagens Docker](https://docs.docker.com/desktop/settings-and-maintenance/backup-and-restore/).

No PowerShell, na pasta que contém o Compose:

```powershell
Copy-Item .env.production.example .env.production -NoClobber
# Preencha o arquivo em um editor, depois verifique e carregue o TAR.
$expected = ((Get-Content .\siga-0.1.0.tar.sha256 -Raw) -split '\s+')[0]
if ((Get-FileHash .\siga-0.1.0.tar -Algorithm SHA256).Hash -ine $expected) { throw "Checksum divergente." }
docker image load -i .\siga-0.1.0.tar
docker compose --env-file .env.production config --quiet
docker compose --env-file .env.production up -d --wait --no-build --pull never db
docker compose --env-file .env.production run --rm --no-deps --pull never migrate
docker compose --env-file .env.production run --rm --no-deps --pull never migrate python -m siga.bootstrap_production
docker compose --env-file .env.production up -d --wait --no-build --pull never
Invoke-RestMethod http://127.0.0.1:8080/api/prontidao
```

Com acesso permitido à rede de imagens e ao código-fonte, o Windows pode executar os mesmos comandos Docker de `pull db` e `build api web` mostrados para o Linux. O provedor de IA remoto pode ficar indisponível offline. Consultas e indicadores locais continuam disponíveis conforme as regras do sistema.

No Docker Desktop, ative **Settings → General → Start Docker Desktop when you sign in to your computer**. Depois da primeira instalação, deixe os contêineres permanentes em execução ao desligar. O Docker retoma os serviços configurados após sua inicialização no login. Após um `stop` manual ou `down`, execute novamente `up -d --wait --no-build --pull never`. [Configurações oficiais do Docker Desktop](https://docs.docker.com/desktop/settings-and-maintenance/settings/).

## Rede e homologação

Abra `http://127.0.0.1:8080`, entre com o titular inicial, confirme o perfil e faça um backup inicial antes de registrar dados reais. Valide a criação de usuários e demais operações em uma instalação descartável com outro projeto e outro arquivo de ambiente, por exemplo `-p siga-homologacao` e portas diferentes.

Para LAN, obtenha autorização do TI para hostname, endereço, regras de firewall e certificado confiável. Use TLS no proxy institucional ou outro terminador aprovado, com `SIGA_ORIGIN` igual à URL HTTPS apresentada ao navegador. O aplicativo usa cookies Secure quando a origem é HTTPS. Preserve `Origin`, mantenha o upstream restrito ao proxy e configure limites de upload compatíveis no terminador. Publique somente a entrada autorizada e restrinja o firewall do Windows às sub-redes aprovadas. O exemplo local mantém o tráfego fora da LAN.

Para verificar status, consumo e armazenamento:

```text
docker compose --env-file .env.production ps -a
docker compose --env-file .env.production logs --tail 100 db migrate api web
docker stats --no-stream
docker system df
docker compose --env-file .env.production stop
```

Em caso de falha de origem, confira o esquema e a porta em `SIGA_ORIGIN`. Se `/api/prontidao` sinalizar banco ou migração, confira os logs de `db` e `migrate`. Se sinalizar titular inicial pendente, conclua a criação interativa. Se a porta estiver ocupada, ajuste porta e origem em conjunto.

## Backup e recuperação

Faça backup ao terminar um dia com alterações e antes de atualizar. Mantenha uma cópia em armazenamento protegido fora da máquina. Como ponto de partida para aprovação institucional, retenha sete cópias de dias úteis e quatro semanais. Teste restauração periodicamente. Com a máquina desligada, agende a rotina para uma janela em que ela esteja ligada ou execute ao encerrar o trabalho.

```bash
bash deploy/backup.sh
```

```powershell
.\deploy\Backup.ps1
```

Os scripts criam um dump lógico PostgreSQL em formato custom, verificam o catálogo do arquivo, copiam em modo binário e geram SHA-256. Esse dump inclui arquivos persistidos no banco. Guarde as chaves opcionais e o arquivo de configuração separadamente. No Linux, confira `sha256sum -c NOME.dump.sha256` no diretório correspondente. No Windows, use `Get-FileHash -Algorithm SHA256` e compare com o arquivo fornecido.

Restaure primeiro em um projeto **novo**, com volume vazio, senhas próprias e porta alternativa (por exemplo, `SIGA_WEB_PORT=8081` e origem correspondente) no arquivo `.env.restore`. Em Linux ou PowerShell:

```text
docker compose -p siga-restore --env-file .env.restore up -d --wait --no-build --pull never db
docker compose -p siga-restore --env-file .env.restore cp ./backups/NOME.dump db:/tmp/siga-restore.dump
docker compose -p siga-restore --env-file .env.restore exec db pg_restore --list /tmp/siga-restore.dump
docker compose -p siga-restore --env-file .env.restore exec db pg_restore -W -h 127.0.0.1 -U siga_app -d siga_producao --single-transaction --exit-on-error --no-owner --no-privileges /tmp/siga-restore.dump
docker compose -p siga-restore --env-file .env.restore up -d --wait --no-build --pull never
docker compose -p siga-restore --env-file .env.restore exec -T db rm -f /tmp/siga-restore.dump
```

Use a senha SQL da instalação de restauração no prompt do PostgreSQL. A cópia restaurada inclui a marca de implantação original. Valide contagens, integridade, login, histórico e arquivos no projeto novo antes de autorizar a troca de destino. Preserve o volume anterior e informe a equipe sobre o ponto de recuperação. Evite `down -v`, `volume rm`, `volume prune` e `pg_restore --clean` em ambientes com dados reais.

## Atualização e rollback

1. Faça e verifique um backup. Preserve o Compose, o arquivo privado e as imagens anteriores.
2. Prepare uma tag nova pela sobreposição de build ou carregue o TAR verificado. Use a tag nova em `.env.production`.
3. Em janela de manutenção, pare API e web, mantenha o banco e execute a migração com a imagem nova. Use `docker compose --env-file .env.production run --rm --no-deps --pull never migrate`.
4. Inicie com `docker compose --env-file .env.production up -d --wait --no-build --pull never`. Confira prontidão, login, dados e um upload.
5. Para rollback, retorne à tag anterior somente se a versão for compatível com o esquema atual. Em outro caso, valide em volume novo a restauração do backup pré-atualização com as imagens anteriores. Mudanças realizadas após o backup exigem tratamento antes da troca.

## Evidências e limites da homologação

A revisão `0.1.0-docker.2` foi reconstruída após a integração da `main` com `cryptography 50.0.0`. A exportação offline passou na validação SHA-256 e foi reimportada no Docker. As medições de recursos abaixo são da homologação da revisão anterior.

| Etapa | Situação verificada |
| --- | --- |
| Docker no Linux Mint | Engine 29.10.1, Compose 5.8.1, Linux x86-64. O acesso ao daemon foi exercitado fora do sandbox, com autorização. |
| Build e inicialização | Os dois Dockerfiles compilaram e o PostgreSQL oficial 16.16 foi executado. O frontend, a API e o PostgreSQL ficaram saudáveis. A migração terminou com código zero. |
| Contexto e segredos | O primeiro build web transmitia cerca de 236 MB do contexto local. O Dockerfile passou a copiar somente entradas de build e o filtro exclui dependências do host, caches, arquivos de ambiente e dumps. As imagens executaram como UID 10001 e 101, respectivamente. Senhas sintéticas da homologação não foram encontradas no terminal, logs ou metadados das imagens. Arquivos de credenciais e dumps estão fora dos arquivos versionados. |
| Banco inicial | As migrations chegaram à revisão 0018. Fichas, sessões, histórico, planilhas e setores estavam vazios. O instalador em TTY criou um titular temporário somente no ambiente de homologação e recebeu as duas entradas de senha sem eco. A coluna armazenou o hash scrypt. |
| Conta e persistência | O login, o perfil de titular e a criação de uma ficha foram verificados pelo Nginx. A conta, sessão e ficha sobreviveram ao reinício e à recriação forçada dos contêineres. Reexecutar o instalador manteve a conta. |
| Backup e restauração | O wrapper Bash gerou o dump e o checksum. A restauração inicializou serviços saudáveis em um segundo projeto e volume e preservou as contagens de contas e fichas. O wrapper PowerShell depende de homologação no Windows. |
| Rede | No Linux, apenas o Nginx publicou uma porta, vinculada ao loopback. A porta recusou conexão pelo endereço IPv4 de rede do host. API e PostgreSQL ficaram sem publicação. O acesso por intranet depende de hostname, configuração de TLS e firewall definidos pelo TI. |
| Offline | As três imagens Linux amd64 foram exportadas, verificadas por SHA-256 e reimportadas. O segundo projeto subiu sem build e com `--pull never`. |
| Testes | 51 testes de backend executados na imagem, `alembic check` sem divergência, 30 testes de frontend e build aprovados. O projeto não possui comando de lint. |
| Recursos | Amostra durante homologação, com testes ativos. PostgreSQL 69 MiB e 6,55% de CPU, API 125 MiB e 0,25%, Nginx 16 MiB e 0%. TAR com aproximadamente 259 MiB. |
| Windows e estado final | O pacote inclui `INSTALAR-WINDOWS.md` e não leva volumes, backups, credenciais ou conta de teste. O Windows 11 de destino, a política de firewall, TLS e o retorno após login ainda precisam ser verificados na máquina dedicada. O titular real será criado no terminal interativo dessa instalação. |
