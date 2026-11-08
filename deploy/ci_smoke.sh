#!/usr/bin/env bash
# Only run on a disposable GitHub Actions runner, never on a customer server.
set -Eeuo pipefail
[[ "${GITHUB_ACTIONS:-}" == true ]] || { echo 'Exclusivo do runner descartável de CI.' >&2; exit 1; }
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
compose=(docker compose --env-file "$root/.env.aws" -f "$root/compose.aws.yml")
"${compose[@]}" exec -T web python deploy/healthcheck.py
"${compose[@]}" exec -T web python manage.py shell -c 'from django.contrib.auth.models import User; from core.models import CompanyProfile; user=User.objects.create_user("ci_restore_probe"); CompanyProfile.objects.create(user=user, trade_name="CI restore probe")'
bash "$root/deploy/backup.sh"
mapfile -t dumps < <(find "$root/.backups" -mindepth 2 -maxdepth 2 -name database.dump)
[[ "${#dumps[@]}" == 1 ]] || { echo 'Quantidade inesperada de dumps.' >&2; exit 1; }
"${compose[@]}" exec -T db createdb -U bkcapta bkcapta_restore_ci
"${compose[@]}" exec -T db pg_restore -U bkcapta -d bkcapta_restore_ci --no-owner --no-privileges --exit-on-error < "${dumps[0]}"
restored=$("${compose[@]}" exec -T db psql -U bkcapta -d bkcapta_restore_ci -Atc "SELECT count(*) FROM core_companyprofile WHERE trade_name = 'CI restore probe'")
[[ "$restored" == 1 ]]
"${compose[@]}" exec -T db dropdb -U bkcapta bkcapta_restore_ci
printf '%s\n' 'AWS_PACKAGE_HEALTH_AND_DATABASE_RESTORE_OK'
