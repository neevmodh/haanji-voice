# Long-lived server for streaming voice and the phone line (WebSockets don't fit serverless).
# Railway, Fly, Render or any container host:  docker build -t haanji . && docker run -p 8000:8000 --env-file .env haanji
FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY backend ./backend
RUN uv sync --frozen --no-dev
COPY frontend ./frontend
COPY site ./site
COPY data/kb ./data/kb
COPY data/lang ./data/lang
COPY data/nlu ./data/nlu
COPY data/synthetic ./data/synthetic
COPY bench ./bench
ENV PATH="/app/.venv/bin:$PATH" HAANJI_LEDGER=/data/haanji_ledger.sqlite PORT=8000
VOLUME /data
CMD ["sh", "-c", "uvicorn haanji.api:app --app-dir backend --host 0.0.0.0 --port ${PORT}"]
