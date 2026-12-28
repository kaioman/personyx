#!/usr/bin/env bash
set -Eeuo pipefail

additional_env_file=""
if [[ "${1:-}" == "--env-file" ]]; then
    if [[ $# -lt 2 || -z "$2" ]]; then
        echo "Usage: $0 [--env-file FILE] [COMPOSE_UP_ARGS...]" >&2
        exit 2
    fi
    additional_env_file="$2"
    shift 2
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
service_dir="$(cd -- "$script_dir/.." && pwd)"
cd "$service_dir"

if [[ ! -f .env ]]; then
    echo ".env is required in $service_dir" >&2
    exit 1
fi

compose=(docker compose --env-file .env)
if [[ -n "$additional_env_file" ]]; then
    if [[ ! -f "$additional_env_file" ]]; then
        echo "Enviroment file not found: $additional_env_file" >&2
        exit 1
    fi
    compose+=(--env-file "$additional_env_file")
fi

"${compose[@]}" run --build --rm --no-deps personyx_bot python bootstrap_personyx_db_secrets.py
"${compose[@]}" up -d "$@"
