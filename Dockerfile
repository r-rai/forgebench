FROM node:22-slim AS frontend-builder

WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci || npm install
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends git less \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY pyproject.toml ./
COPY backend/ ./backend/
COPY harbor_tasks/ ./harbor_tasks/
COPY seed/ ./seed/
COPY exports/ ./exports/
RUN git clone https://github.com/pallets/click.git /app/.cache/click \
    && git -C /app/.cache/click checkout cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \
    && git clone https://github.com/marshmallow-code/marshmallow.git /app/.cache/marshmallow \
    && git -C /app/.cache/marshmallow checkout a38b7f6842042e65fd1a485ed152ca99f87880c0
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

ENV PYTHONUNBUFFERED=1
ENV PORT=7860

EXPOSE 7860

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python3 -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"7860\")}/api/health', timeout=3)" || exit 1

CMD ["sh", "-c", "uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
