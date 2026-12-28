#!/bin/sh
# Runs once in a new database: the app's own login, and no connection without TLS from outside the container.
set -eu
psql -v ON_ERROR_STOP=1 -v role="$APP_ROLE" -v pass="$APP_PASSWORD" -U "$POSTGRES_USER" -d "$POSTGRES_DB" <<'SQL'
CREATE ROLE :"role" LOGIN PASSWORD :'pass' NOSUPERUSER NOCREATEDB NOCREATEROLE CONNECTION LIMIT 40;
SQL
sed -i 's/^host all all all /hostssl all all all /' "$PGDATA/pg_hba.conf"
