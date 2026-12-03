FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /build

RUN pip install --no-cache-dir uv

COPY apps/api/pyproject.toml apps/api/README.md ./
COPY apps/api/src ./src

RUN uv venv /opt/venv && \
    . /opt/venv/bin/activate && \
    uv pip install .

FROM python:3.12-slim AS runtime

RUN groupadd -g 10001 appgroup && \
    useradd -u 10001 -g appgroup -m -s /usr/sbin/nologin appuser

WORKDIR /workspace

COPY --from=builder /opt/venv /opt/venv
COPY apps/api/src /workspace/apps/api/src
COPY scripts /workspace/scripts
COPY data/samples /workspace/data/samples

RUN mkdir -p /workspace/data/storage && chown -R appuser:appgroup /workspace/data

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH="/workspace/apps/api/src" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=20s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/livez', timeout=3)"

CMD ["uvicorn", "lex_rag.infrastructure.http.app:app", "--host", "0.0.0.0", "--port", "8000"]

