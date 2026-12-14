# Instalação

**Documento:** SIGA-05 · **Público:** TI.

## Desenvolvimento

No Linux Mint, confira Python 3.12, Node.js 24, npm e PostgreSQL. Configure `.env` localmente e siga os pré-requisitos do README do repositório. `./scripts/siga preparar` instala dependências. Use `./scripts/siga isolado` para exercício isolado ou execute `./scripts/siga api` e `./scripts/siga web` em terminais separados para trabalhar com o seu banco local.

## Produção com Compose

O [guia Docker](DOCKER.md) contém construção, transferência, verificação SHA-256, carga das imagens offline, migrations, bootstrap do titular e primeira inicialização. Tenha à mão o pacote com a arquitetura Linux esperada, as imagens, os manifests, o modelo de ambiente e uma área restrita para backup. Dimensione disco para o banco, crescimento de planilhas, imagens e política de backup. CPU, RAM e disco mínimos institucionais dependem de teste de carga.

## Cenário Windows Server com Hyper-V

A implantação comprovada no repositório usa Docker Engine no Linux. O pacote Windows 11 foi preparado para Docker Desktop. Para Windows Server 2019, o cenário a homologar consiste em executar o motor de contêineres Linux dentro de uma VM Ubuntu Server em Hyper-V.

1. O TI habilita Hyper-V, cria a VM, dimensiona CPU, RAM e disco, e configura o switch virtual e rede da intranet conforme sua política.
2. Instale Ubuntu Server e configure acesso SSH pela rede administrativa. Instale Docker Engine e o plugin Compose seguindo as instruções da versão de Ubuntu escolhida pelo TI.
3. No convidado, confirme `docker info` e `docker compose version`. Transfira o pacote autorizado, valide os checksums e importe as imagens com `docker load -i ARQUIVO.tar` usando o nome da entrega.
4. Siga a sequência Linux do [guia Docker](DOCKER.md#construcao-e-primeira-inicializacao-no-linux-mint), usando as imagens já carregadas e a opção `--pull never` nos comandos de execução. A senha do titular real é digitada no terminal convidado com entrada oculta.
5. Gere o certificado institucional, configure o proxy HTTPS e restrinja o firewall. Teste o acesso da rede permitida e o bloqueio de redes externas, depois valide o retorno após reboot do host e da VM.

Para retirar de operação, pare os serviços, mantenha volumes e backups de acordo com a retenção aprovada e peça ao TI a remoção de DNS, proxy e acesso. A eliminação do volume requer autorização e verificação de restauração.
