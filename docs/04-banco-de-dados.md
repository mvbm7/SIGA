# Banco de dados

**Documento:** SIGA-04 · **Público:** desenvolvimento e TI.

- **Conceitual:** os bens têm identificação, descrição, categoria e localização. Usuários operam fichas, auditorias e estoque. A autoria permanece associada aos registros históricos.
- **Lógico:** prédio e setor compõem a localização. Sala e categoria podem aparecer como referências da ficha conforme a operação. Histórico, sessão de auditoria, itens conferidos, depósitos e reservas têm ciclos próprios.
- **Físico:** consulte o [dicionário por tabela](assets/dicionario.md) e o [SQL das migrations](assets/schema.sql). O primeiro deriva dos modelos ORM. O segundo registra também restrições, índices e gatilhos criados exclusivamente pelas migrations.
- **Migrações:** a cadeia começa em 0001 e termina na 0018, com o marcador de inicialização de produção. A validação documental gera SQL offline. Em implantação, o serviço `migrate` executa as revisões no banco de produção autorizado.
- **Histórico:** as migrations incluem proteção contra alterações diretas do histórico patrimonial e do estoque. A correção de estoque gera evento compensatório.
- **Dados iniciais:** a produção recebe as estruturas criadas pelas migrations e o titular real pelo bootstrap. `siga.demo` é reservado ao ambiente separado de demonstração.
- **Persistência:** `postgres_data` guarda o cluster. Mantenha as credenciais fora de dumps, scripts e exemplos compartilhados. Siga [backup e restauração](10-backup-e-restauracao.md).

O [DER resumido](diagramas/index.md#entidades-principais) ajuda a navegar no modelo. A referência de cardinalidade e campos é o SQL gerado.
