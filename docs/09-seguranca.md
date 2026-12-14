# Segurança

**Documento:** SIGA-09 · **Classificação:** acesso técnico autorizado.

O backend autentica por e-mail e senha, armazena hashes scrypt e mantém sessões em cookies HttpOnly e SameSite Strict. Em HTTPS, configure a origem corretamente para o cookie Secure. Mutações usam validação de origem segundo as dependências da rota. Controle de perfil e propriedade ocorre no backend. Segundo fator TOTP, códigos de recuperação, revogação de sessões e registro de eventos fazem parte da central de segurança.

Em produção, mantenha a API e o PostgreSQL sem portas publicadas. Restrinja o Nginx e o proxy às origens e redes aprovadas. Proteja variáveis, chaves e backups com ACL. Limite acesso ao daemon Docker. A validação documental do GitHub Actions verifica o portal. A habilitação e os resultados de Code Scanning no remoto precisam ser confirmados pelo mantenedor.

## Acesso ao portal

O portal completo é conteúdo estático e seus documentos e índice de busca compartilham o mesmo perímetro. Sirva por padrão em `127.0.0.1`. Para intranet, entregue o diretório `site/` ao TI. Configure autenticação institucional com autorização de grupo para **todas as rotas**, arquivos diretos e pesquisa, com TLS interno e firewall restrito. Antes de liberar, teste uma conta autorizada, uma não autorizada, uma sessão anônima e as URLs diretas dos arquivos de referência. Guarde PDF e DOCX nos mesmos espaços restritos.

Use esta documentação como descrição dos controles técnicos. A instituição define base legal, finalidades, pessoas autorizadas, retenção e descarte aplicáveis aos dados pessoais e incidentes. Se houver suspeita de exposição, preserve evidências, revogue sessões ou rotacione segredos pertinentes e notifique o canal institucional. A estratégia de revisão e prazos de incidentes dependem do responsável.

### Hospedagem estática na intranet

O TI pode usar o servidor web institucional já autenticado. Copie apenas o conteúdo de `site/` para uma raiz dedicada com leitura para o processo do servidor, mantendo o código-fonte e o diretório de trabalho fora dessa raiz. O script usa permissões locais privadas durante a geração.

Se a instituição autorizar autenticação HTTP básica em vez de SSO, a configuração abaixo pode ser aplicada no bloco HTTPS de um Nginx dedicado. Defina o nome DNS, certificado, firewall e arquivo de credenciais na configuração administrada por TI. O arquivo de senhas fica fora da raiz publicada e usa contas individuais.

```nginx
root /srv/siga-documentacao;
index index.html;

location / {
    auth_basic "Documentação institucional do SIGA";
    auth_basic_user_file /etc/nginx/siga-documentacao.htpasswd;
    try_files $uri $uri/ =404;
}
```

Antes de recarregar, teste o Nginx com `nginx -t`. Depois, pelo endereço HTTPS interno, confirme que a raiz, o OpenAPI e o índice de pesquisa retornam 401 sem autenticação e 200 para a conta autorizada. Vincule o servidor à rede interna autorizada e restrinja a porta no firewall. O portal não precisa de um contêiner junto ao SIGA.
