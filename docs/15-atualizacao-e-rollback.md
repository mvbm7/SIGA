# Atualização e rollback

**Documento:** SIGA-15 · **Classificação:** acesso técnico autorizado.

1. Inventarie versões atuais, imagens, revisões e dependências. Faça backup e confirme que o dump pode ser restaurado.
2. Verifique o checksum do pacote novo e carregue as imagens. Ajuste a tag em arquivo privado.
3. Planeje janela de manutenção e a compatibilidade entre versão antiga e schema novo. Pare API e web antes da migração.
4. Execute o serviço `migrate` com a imagem nova e suba os serviços com `--pull never`, conforme o [guia Docker](DOCKER.md#atualizacao-e-rollback).
5. Teste prontidão, autenticação, fichas e upload. Registre a versão implantada e a revisão do banco.
6. Se o schema permanecer compatível, selecione a tag anterior mediante validação. Se for incompatível, use o plano de restauração do backup anterior em ambiente separado. Considere o impacto das mudanças ocorridas desde o backup e valide a recuperação antes do corte.

O portal acompanha a versão do código. Gere, valide e substitua a cópia restrita do portal após cada entrega aprovada.
