#!/usr/bin/env bash
(
set -euo pipefail
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
\getenv app_password SIGA_DB_PASSWORD
CREATE ROLE siga_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'app_password';
ALTER DATABASE siga_producao OWNER TO siga_app;
SQL
)
