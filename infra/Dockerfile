FROM ghcr.io/astral-sh/uv:0.10.12 AS uv
FROM caddy:2 AS caddy
FROM python:3.14.3-slim
COPY --from=uv /uv /usr/local/bin/uv
COPY --from=caddy /usr/bin/caddy /usr/local/bin/caddy
WORKDIR /opt/app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
ENV PATH="/opt/app/.venv/bin:${PATH}" PYTHONDONTWRITEBYTECODE=1 HOME=/tmp
COPY src/ src/
COPY infra/Caddyfile /etc/caddy/mastercom
WORKDIR /opt/app/src
RUN DJANGO_SECRET_KEY=build-only python manage.py collectstatic --noinput
USER 65534:65534
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "2", "mastercom.wsgi:application"]
