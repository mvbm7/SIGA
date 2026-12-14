# Diagramas

**Público:** Patrimônio, desenvolvimento e TI.

## Contexto e casos de uso

```mermaid
flowchart LR
  T[Titular] --> C[Consultar e registrar bens]
  E[Estagiário] --> C
  E --> S[Operar estoque]
  T --> S
  T --> A[Auditar e revisar inspeções]
  TI[TI autorizado] --> O[Implantar e recuperar]
  C --> SIGA[SIGA]
  S --> SIGA
  A --> SIGA
  O --> SIGA
```

## Contêineres e rede

```mermaid
flowchart LR
  B[Navegador da intranet] --> P[Proxy HTTPS institucional a homologar]
  P --> N[Nginx e SPA Vue]
  subgraph Compose
    N -->|Rede application| A[FastAPI]
    A -->|Rede database interna| D[(PostgreSQL)]
    M[Alembic e bootstrap] --> D
    D --> V[(Volume postgres_data)]
  end
```

## Componentes da aplicação

```mermaid
flowchart LR
  V[Vue Router e páginas] --> H[Roteadores FastAPI]
  H --> S[Sessão, origem e regras de negócio]
  S --> M[SQLAlchemy e psycopg]
  M --> P[(PostgreSQL)]
  S --> I[Camada de inteligência]
  I -. Provedor condicionado à configuração .-> O[Serviço de modelo]
```

## Entidades principais

```mermaid
erDiagram
  PREDIO |o--o{ SETOR : abriga
  PREDIO |o--o{ BEM : localiza
  SETOR |o--o{ BEM : localiza
  CATEGORIA |o--o{ BEM : classifica
  BEM ||--o{ HISTORICO_BEM : possui
  USUARIO ||--o{ HISTORICO_BEM : registra
  USUARIO ||--o{ SESSAO : autentica
```

DER resumido. Para nulabilidade e chaves consultáveis, use o [dicionário físico](../04-banco-de-dados.md).

## Autenticação

```mermaid
sequenceDiagram
  actor U as Usuário
  participant A as API
  participant P as PostgreSQL
  U->>A: E-mail e senha
  A->>P: Consulta conta e tentativas
  alt Segundo fator cadastrado
    A-->>U: Desafio temporário
    U->>A: Código
  end
  A->>P: Registra sessão
  A-->>U: Cookie HttpOnly
```

## Backup e recuperação

```mermaid
flowchart LR
  P[(Banco de produção)] --> D[Dump e checksum]
  D --> A[Armazenamento externo restrito]
  A --> R[Restauração em projeto isolado]
  R --> V[Verificar prontidão, acesso e integridade]
  V --> H[Homologar retomada com TI]
```
