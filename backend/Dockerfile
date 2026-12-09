FROM python:3.12-slim-bookworm AS dependencies
WORKDIR /build
COPY backend/requirements.txt .
RUN python -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir -r requirements.txt

FROM python:3.12-slim-bookworm
ENV PATH=/opt/venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN groupadd --system --gid 10001 siga && useradd --system --uid 10001 --gid siga --no-create-home siga
WORKDIR /app/backend
COPY --from=dependencies /opt/venv /opt/venv
COPY backend/alembic.ini .
COPY backend/migrations ./migrations
COPY backend/siga ./siga
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "siga.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--timeout-graceful-shutdown", "25"]
