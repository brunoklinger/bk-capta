#!/bin/sh
set -eu
python manage.py check --deploy --fail-level ERROR
python manage.py migrate --noinput
python manage.py collectstatic --noinput
exec gunicorn bkcapta.wsgi:application --bind 0.0.0.0:8000 --workers "${WEB_WORKERS:-1}" --threads "${WEB_THREADS:-2}" --timeout 60 --access-logfile - --error-logfile -
