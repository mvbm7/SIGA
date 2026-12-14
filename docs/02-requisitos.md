# Requisitos e permissões

**Documento:** SIGA-02 · **Público:** Patrimônio e TI.

| ID | Comportamento | Critério de aceitação |
| --- | --- | --- |
| RF-001 | Ambos os perfis consultam, cadastram e editam bens | Estagiário consegue concluir alteração cadastral comum diretamente |
| RF-002 | Histórico cadastral preserva autoria, data, hora e alteração | Ações de cadastro e edição aparecem no histórico |
| RF-003 | Titular opera auditoria oficial | Estagiário é bloqueado e o titular que abriu pode reabrir sessão incompleta |
| RF-004 | Ambos operam integralmente o estoque | Os mesmos controles e rotas de estoque aceitam os dois perfis válidos |
| RF-005 | Ambos consultam e exportam relatórios | Exportação reflete o recorte e segue o formato oferecido pela tela |
| RNF-001 | A autorização é validada na API | Ocultar um botão não substitui o bloqueio no backend |
| RNF-002 | Produção inicia com banco funcional e sem registros de demonstração | Instalador cria o titular real uma única vez em sessão interativa |
| RNF-003 | Acesso restrito à intranet | TI comprova restrições de rede e HTTPS antes de liberar usuários |

| Operação | Titular | Estagiário |
| --- | --- | --- |
| Patrimônios, relatórios e histórico cadastral | Sim | Sim |
| Estoque, inclusive depósitos, grupos, aprovação de reservas e compensações | Sim | Sim |
| Consultar suspeitas de duplicidade | Sim | Sim |
| Decidir revisão de duplicidade | Sim | Bloqueado |
| Auditoria oficial e aprovação da inspeção | Sim, respeitando o estado da sessão | Bloqueado |
| Cadastro de contas pela interface administrativa | Sim | Bloqueado |
| Administração de desafios e revisão de contribuições | Sim, quando habilitada | Bloqueado |

- **RN-001:** mudanças cadastrais comuns de estagiários são diretas e rastreáveis.
- **RN-002:** o histórico na tela abrange ontem e hoje. O download mensal do mês anterior está disponível aos dois perfis nos três primeiros dias do mês.
- **RN-003:** a reserva bloqueia o bem na aprovação. A correção de operação confirmada ocorre mediante compensação.
- **RN-004:** uma importação não sobrescreve automaticamente fichas existentes.
- **UC-001:** abrir um setor, cadastrar ou importar, revisar o resultado e completar fichas pendentes.
- **UC-002:** abrir a sessão oficial, conferir, encerrar e revisar o resultado conforme o papel e o estado.
- **UC-003:** registrar operação no estoque, confirmar, conferir a disponibilidade e consultar o histórico.

As permissões dependentes de estado, propriedade, flags e configuração do ambiente devem ser verificadas no fluxo correspondente. Política de rede, RPO, RTO e parâmetros institucionais de retenção de backup aguardam definição de TI.
