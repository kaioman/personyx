#!/usr/bin/env bash
set -Eeuo pipefail

: "${APP_DB_PASSWORD_FILE:?APP_DB_PASSWORD_FILE is required}"

if [[ ! -r "$APP_DB_PASSWORD_FILE" ]]; then
    echo "APP_DB_PASSWORD_FILE is not readable" >&2
    exit 1
fi
APP_DB_PASSWORD="$(<"$APP_DB_PASSWORD_FILE")"
: "${APP_DB_PASSWORD:?APP_DB_PASSWORD file is empty}"

APP_DB_PASSWORD="$APP_DB_PASSWORD" psql \
    --username "$POSTGRES_USER" \
    --dbname "$POSTGRES_DB" \
    --set=ON_ERROR_STOP=1 \
    << 'SQL'
\getenv app_db_password APP_DB_PASSWORD

CREATE ROLE personyx LOGIN PASSWORD :'app_db_password';
CREATE DATABASE personyx_pg12 OWNER personyx;
GRANT ALL PRIVILEGES ON DATABASE personyx_pg12 TO personyx;
SQL
