# Backup e restauração

**Documento:** SIGA-10 · **Classificação:** acesso técnico autorizado.

O [guia Docker](DOCKER.md#backup-e-recuperacao) descreve o dump do PostgreSQL, checksum e restauração em outro projeto Compose. O banco inclui registros e arquivos persistentes usados pelo sistema. Guarde manifests, versão das imagens, chaves e configuração de proxy em inventário separado, com segredos protegidos e acesso auditável.

1. No Linux, rode `bash deploy/backup.sh` na raiz da instalação. Confira o arquivo gerado e seu checksum. No Windows, o wrapper local é `deploy/Backup.ps1`.
2. Transfira uma cópia cifrada para armazenamento separado do servidor físico. Registre versão, horário, tamanho, checksum e operador.
3. Teste a restauração em projeto e volume separados. Siga o guia para listar o dump e restaurar com `pg_restore` em transação única.
4. Após restaurar, verifique prontidão, login, contagens esperadas, vínculo de fichas, histórico, anexos e disponibilidade.
5. Em perda da VM ou do host, reconstrua o ambiente a partir da versão inventariada, restaure os segredos e o dump e valide a rede antes de reabrir o serviço.

RPO, RTO, frequência, retenção e calendário de exercícios dependem de homologação. Instrumente o primeiro exercício para medir tempo de recuperação e idade do ponto restaurado.
