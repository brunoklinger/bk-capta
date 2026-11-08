#!/usr/bin/env bash
# Enable only after approving a private bucket and its instance access in AWS.
set -Eeuo pipefail
umask 077
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
test -f "$root/.env.backup"
# This root-managed file contains the bucket and region, never an access key.
set -a
source "$root/.env.backup"
set +a
: "${BKCAPTA_BACKUP_BUCKET:?Configure the approved private backup bucket}"
: "${AWS_DEFAULT_REGION:?Configure the bucket region}"
[[ "$BKCAPTA_BACKUP_BUCKET" =~ ^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$ ]]
command -v aws >/dev/null
snapshot=$(realpath -- "${1:?Provide a completed local backup directory}")
[[ "$snapshot" == "$root/.backups/"* && -d "$snapshot" ]]
for file in database.dump media.tar.gz configuration.tar.gz SHA256SUMS; do
  test -s "$snapshot/$file"
done
(cd "$snapshot" && sha256sum --check SHA256SUMS)

# Leave headroom in the approved 5 GB plan. Stop instead of accumulating overage.
used=$(aws s3api list-objects-v2 --bucket "$BKCAPTA_BACKUP_BUCKET" --query 'Contents[].Size' --output json | python3 -c 'import json,sys; print(sum(json.load(sys.stdin) or []))')
pending=$(du -cb "$snapshot/database.dump" "$snapshot/media.tar.gz" "$snapshot/configuration.tar.gz" "$snapshot/SHA256SUMS" | tail -n 1 | cut -f 1)
if (( used + pending + 1024 > 4500000000 )); then
  echo 'Backup externo interrompido: revisar ocupação e retenção antes de ultrapassar o plano.' >&2
  exit 1
fi
destination="s3://$BKCAPTA_BACKUP_BUCKET/bkcapta/$(basename -- "$snapshot")"
verification=$(mktemp -d "$root/.backups/.offsite-check.XXXXXXXX")
cleanup() {
  for file in database.dump media.tar.gz configuration.tar.gz SHA256SUMS; do
    rm -f -- "$verification/$file"
  done
  rmdir -- "$verification"
}
trap cleanup EXIT

for file in database.dump media.tar.gz configuration.tar.gz SHA256SUMS; do
  aws s3 cp "$snapshot/$file" "$destination/$file" --sse AES256 --only-show-errors
  aws s3 cp "$destination/$file" "$verification/$file" --only-show-errors
done
# Compare with the LOCAL manifest, not with a potentially inconsistent remote one.
cmp -- "$snapshot/SHA256SUMS" "$verification/SHA256SUMS"
(cd "$verification" && sha256sum --check "$snapshot/SHA256SUMS")
printf 'OFFSITE_BACKUP_VERIFIED\n' > "$snapshot/OFFSITE_VERIFIED"
aws s3 cp "$snapshot/OFFSITE_VERIFIED" "$destination/OFFSITE_VERIFIED" --sse AES256 --only-show-errors
printf '%s\n' 'Cópia externa enviada, baixada novamente e conferida por SHA256.'
