#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
compose=(docker compose --env-file "$root/.env.aws" -f "$root/compose.aws.yml")
mkdir -p "$root/.backups"
exec 9>"$root/.backups/.lock"
flock -n 9 || { echo 'Já existe um backup em execução.' >&2; exit 1; }
snapshot=$(mktemp -d "$root/.backups/$(date -u +%Y%m%dT%H%M%SZ).XXXXXXXX")
"${compose[@]}" exec -T db pg_dump -U bkcapta -d bkcapta --format=custom > "$snapshot/database.dump"
"${compose[@]}" exec -T db pg_restore --list < "$snapshot/database.dump" > /dev/null
"${compose[@]}" exec -T web tar -czf - -C /var/lib/bkcapta/media . > "$snapshot/media.tar.gz"
tar -tzf "$snapshot/media.tar.gz" > /dev/null
(cd "$snapshot" && sha256sum database.dump media.tar.gz > SHA256SUMS)
printf '%s\n' 'Backup criado e arquivos verificados. O teste de restauração é uma etapa separada.'
printf 'Diretório privado: %s\n' "$snapshot"
# No deletion/rotation is performed. Keep a separate encrypted off-server copy.
