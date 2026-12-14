# Manutenção

**Documento:** SIGA-11 · **Classificação:** acesso técnico autorizado.

```bash
docker compose --env-file .env.production ps -a
docker compose --env-file .env.production logs --tail 100 api web db
docker stats --no-stream
```

Monitore prontidão, saúde do PostgreSQL, espaço do volume, crescimento dos backups, tempo de resposta, retenção de logs e falhas de upload. `/api/saude` consulta o banco. `/api/prontidao` verifica acesso às tabelas necessárias e o marcador de primeira instalação quando exigido.

Use `docker compose --env-file .env.production stop` para interromper o serviço e `docker compose --env-file .env.production up -d --wait --no-build --pull never` para voltar à operação com as imagens locais. Confira rede, ambiente, volume e versão antes de qualquer mudança. Consulte [atualização e rollback](15-atualizacao-e-rollback.md) para procedimento em janela autorizada.

Em desenvolvimento, faça mudanças pequenas, mantenha regras de autorização no backend e acrescente testes conforme o risco. Ajuste código, migration e documentação correspondente juntos. Registre evidências em ambiente isolado.
