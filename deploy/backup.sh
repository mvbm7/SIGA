#!/usr/bin/env bash
set -euo pipefail
umask 077

cd "$(dirname "$0")/.."
env_file=${1:-.env.production}
out=${2:-backups}
mkdir -p "$out"
compose=(docker compose --env-file "$env_file")
archive=$(mktemp "$out/siga-$(date +%Y%m%d-%H%M%S)-XXXXXX.dump")
temporary=''
complete=false
cleanup() {
    if [[ -n "$temporary" ]]; then "${compose[@]}" exec -T db rm -f -- "$temporary" >/dev/null 2>&1 || true; fi
    if [[ "$complete" == false ]]; then rm -f -- "$archive"; fi
}
trap cleanup EXIT

temporary=$("${compose[@]}" exec -T db mktemp /tmp/siga-backup.XXXXXX)
"${compose[@]}" exec -T db sh -ec '
    export PGPASSWORD="$SIGA_DB_PASSWORD"
    pg_dump -h 127.0.0.1 -U siga_app -d siga_producao -Fc --no-owner --no-privileges -f "$1"
    pg_restore --list "$1" >/dev/null
' sh "$temporary"
"${compose[@]}" cp "db:$temporary" "$archive"
chmod 600 "$archive"
(cd "$out" && sha256sum "$(basename "$archive")" > "$(basename "$archive").sha256")
complete=true
printf 'Backup e checksum gravados em %s\n' "$archive"
