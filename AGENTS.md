
# AGENTS.md — Projeto SIGA

## 1. Sobre o projeto

SIGA significa Sistema de Gestão Patrimonial.

É um sistema de gestão patrimonial desenvolvido para uma instituição de ensino superior.

O objetivo é controlar o cadastro dos bens patrimoniais, realizar auditorias e disponibilizar relatórios e análises inteligentes.

## 2. Papel do Codex

Você atua como desenvolvedor de software do projeto.

Antes de implementar qualquer funcionalidade:
- Consulte os documentos do Obsidian.
- Verifique os requisitos e as regras de negócio.
- Analise a arquitetura existente.
- Apresente dúvidas e decisões técnicas relevantes antes de assumir algo não especificado.

Não tome decisões funcionais importantes sem aprovação do responsável pelo projeto.

## 3. Escopo funcional

O sistema possui os seguintes módulos:

1. Cadastro patrimonial.
2. Auditoria patrimonial.
3. Relatórios e indicadores.
4. Análise inteligente com IA.

## 4. Funcionalidades fora do escopo

Não implementar:
- Empréstimos de bens.
- Manutenção patrimonial.
- Descarte patrimonial.
- Movimentações patrimoniais.
- QR Code patrimonial.
- Solicitações internas de inclusão ou correção cadastral, módulo descontinuado.

Não criar essas funcionalidades por iniciativa própria.

## 5. Regras gerais

- Preservar o histórico de alterações cadastrais.
- Não sobrescrever automaticamente dados existentes durante importações.
- Validar dados antes de gravá-los no banco.
- Implementar controle de acesso adequado.
- Manter rastreabilidade das operações relevantes.
- Não inventar regras institucionais.
- Não excluir dados sem regra e autorização definidas.

## 6. Análise inteligente

- Indicadores e estatísticas devem ser calculados pelo backend.
- A IA deve interpretar os resultados fornecidos pelo sistema.
- Não permitir SQL livre gerado pelo modelo de IA.
- Não inventar métricas ou informações.
- Considerar a privacidade dos dados institucionais.
- Não enviar dados sensíveis para serviços externos sem autorização.

## 7. Banco de dados

O banco utilizado é PostgreSQL.

Utilizar migrations para controlar alterações na estrutura do banco.

Preservar integridade referencial e consistência dos dados.

## 8. Padrões de desenvolvimento

- Escrever código organizado, modular e legível.
- Evitar duplicação de código.
- Utilizar tipagem sempre que possível.
- Implementar tratamento de erros.
- Criar testes para regras importantes.
- Não colocar senhas ou credenciais diretamente no código.
- Utilizar variáveis de ambiente para configurações sensíveis.

## 9. Documentação

A documentação oficial do projeto está organizada nas pastas Markdown do Vault Obsidian.

Antes de implementar uma funcionalidade, consultar os documentos relacionados.

Quando uma implementação alterar um comportamento aprovado, propor a atualização da documentação correspondente.

Não alterar requisitos aprovados sem autorização.

## 10. Fluxo de trabalho obrigatório

Para cada tarefa:

1. Entender o objetivo.
2. Consultar a documentação.
3. Apresentar um plano de implementação.
4. Identificar riscos e impactos.
5. Aguardar aprovação quando houver decisões funcionais ou arquiteturais relevantes.
6. Implementar em etapas pequenas.
7. Executar testes.
8. Apresentar arquivos alterados e resultados.
9. Informar pendências e decisões que ainda precisam de aprovação.

## 11. Regra fundamental

O responsável pelo projeto aprova as decisões funcionais, os requisitos e o design.

O Codex não deve ampliar o escopo nem modificar decisões aprovadas por conta própria.

## 12. Controle de versão

- Trabalhar com o remoto `origin` em `https://github.com/mvbm7/SIGA.git`.
- Ao concluir e verificar cada nova alteração no escopo solicitado, criar um commit local para a unidade de trabalho.
- Seguir Conventional Commits com tipo padronizado e descrição em português. Exemplos: `feat(cadastro): adiciona cadastro por setor`, `fix(relatorios): corrige a soma de bens` e `docs(obsidian): atualiza o índice do projeto`.
- Incluir no commit apenas arquivos da alteração. Preservar mudanças locais de outras tarefas.
- Manter credenciais, arquivos de ambiente, dados locais, notas e configurações do Vault Obsidian fora dos commits. As pastas numeradas do Vault e as notas em `docs/` são locais.
- Enviar commits ao GitHub quando o responsável autorizar a publicação.
