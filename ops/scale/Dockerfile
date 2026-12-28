# HaanJi as one of several servers: its own user without rights, nothing written to its disk (see compose.yaml).
FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY backend ./backend
RUN uv sync --frozen --no-dev --extra scale && rm -rf /usr/local/bin/uv /usr/local/bin/pip* /usr/local/lib/python3.13/site-packages/pip*
COPY frontend ./frontend
COPY site ./site
COPY data/kb ./data/kb
COPY data/lang ./data/lang
COPY data/nlu ./data/nlu
COPY data/synthetic ./data/synthetic
COPY bench ./bench
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 HAANJI_LEDGER=/tmp/unused.sqlite
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin haanji
USER 10001
CMD ["uvicorn", "haanji.api:app", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "8000"]
