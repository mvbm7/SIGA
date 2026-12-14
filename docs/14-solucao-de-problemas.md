# Solução de problemas

**Documento:** SIGA-14 · **Público:** Patrimônio e TI.

| Sintoma | O que verificar |
| --- | --- |
| Login falha | E-mail, senha, segundo fator e horário do dispositivo. TI confere origem HTTPS configurada e prontidão |
| Acesso negado | Perfil da conta, operação, proprietário da sessão e estado do registro |
| Cadastro ou importação incompletos | Referências e cabeçalhos da planilha, mensagens de linha, duplicidade e tamanho |
| Página responde mas API falha | Logs do proxy e API, imagem em execução, migrations e configuração de proxy |
| Banco indisponível | Compose, healthcheck, credenciais efetivas, permissões do volume e espaço em disco |
| Portal carrega sem pesquisa | Sirva por HTTP local, confira `site/search/search_index.json` e as regras do proxy |
| Portal deixa de refletir edição | Execute novamente o comando de geração ou reinicie `./scripts/docs servir` |
| Porta do portal ocupada | O portal usa a porta 8001 por padrão. Para trocar, use `./scripts/docs servir 8002` e acesse `http://127.0.0.1:8002/` |
| PDF não foi criado | Verifique Pandoc, XeLaTeX, pacotes LaTeX e fonte DejaVu Sans |

Ao escalar, informe data e horário, versão, tela, operação e mensagem relevante. Use exemplos fictícios ou remova dados pessoais, tokens e credenciais dos registros enviados.
