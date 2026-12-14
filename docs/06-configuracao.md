# Configuração

**Documento:** SIGA-06 · **Público:** desenvolvimento e TI.

| Ambiente | Arquivo | Finalidade |
| --- | --- | --- |
| Desenvolvimento | `.env` | Conexão local, origem do Vite e opções locais |
| Produção | `.env.production` | Valores lidos a partir do modelo `.env.production.example` |
| Documentação | `mkdocs.yml` | Navegação, Material, pesquisa, temas e validação |

Em produção, mantenha `SIGA_ORIGIN` igual à origem de navegação HTTPS, `SIGA_IMAGE_TAG` coerente nas duas imagens e `SIGA_BIND_HOST` no loopback quando houver proxy no mesmo host. `SIGA_WEB_PORT` define a porta publicada do Nginx. Defina as senhas do PostgreSQL e da aplicação separadamente e guarde as chaves de criptografia em armazenamento aprovado. Use `docker compose --env-file .env.production config --quiet` para validar sem imprimir valores.

Conquistas e análise inteligente dependem de configuração do ambiente. Use `SIGEP_AI_PROVIDER=local` no arquivo de ambiente correspondente para operar com o processamento do próprio SIGA. Consulte as variáveis do modelo e os módulos `conquests_config.py` e `intelligence_provider.py`. Mantenha dados institucionais no SIGA e valide a política de rede antes de habilitar conexões com provedores.

O portal é gerado sem ler credenciais da aplicação. A configuração `DOCS_CHROMIUM` pode apontar para um Chromium local aprovado. `DOCS_BACKEND_PYTHON` pode apontar para um ambiente Python com as dependências do backend para gerar o contrato e o SQL offline.
