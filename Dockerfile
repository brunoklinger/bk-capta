FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.lock /app/requirements.lock
RUN pip install -r requirements.lock \
    && groupadd --gid 10001 bkcapta \
    && useradd --uid 10001 --gid 10001 --no-create-home bkcapta \
    && mkdir -p /var/lib/bkcapta/media /app/staticfiles \
    && chown -R bkcapta:bkcapta /app /var/lib/bkcapta
COPY --chown=bkcapta:bkcapta . /app
USER bkcapta
EXPOSE 8000
CMD ["sh", "/app/deploy/start.sh"]
