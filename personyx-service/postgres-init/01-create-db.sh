#!/usr/bin/env bash
set -Eeuo pipefail

: "${APP_DB_PASSWORD:?APP_DB_PASSWORD is required}"

psql \
    --username "$POSTGRES_USER" \
    --dbname "$POSTGRES_DB" \
    --set=ON_ERROR_STOP=1 \
    --set=app_db_password="$APP_DB_PASSWORD" << 'SQL'

CREATE ROLE personyx LOGIN PASSWORD :'app_db_password';
CREATE DATABASE personyx_pg12 OWNER personyx;
GRANT ALL PRIVILEGES ON DATABASE personyx_pg12 TO personyx;
SQL
