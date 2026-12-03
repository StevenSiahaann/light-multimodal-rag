-include .env
export

.PHONY: setup download-sample dev-api dev-web ingest-sample chat eval eval-live test verify

PYTHON := apps/api/.venv/bin/python
API_HOST ?= 0.0.0.0
API_PORT ?= 8000
WEB_PORT ?= 5175

setup:
	uv sync --directory apps/api --extra dev
	npm --prefix apps/web install

download-sample:
	$(PYTHON) scripts/download_sample.py

dev-api:
	apps/api/.venv/bin/uvicorn lex_rag.infrastructure.http.app:app --app-dir apps/api/src --reload --host $(API_HOST) --port $(API_PORT)

dev-web:
	npm --prefix apps/web run dev

ingest-sample:
	$(PYTHON) scripts/cli_rag.py --ingest-sample

chat:
	$(PYTHON) scripts/cli_rag.py --chat

eval:
	$(PYTHON) scripts/evaluate_pipeline.py

eval-live:
	$(PYTHON) scripts/evaluate_pipeline.py --live

test:
	apps/api/.venv/bin/pytest apps/api/tests -v
	npm --prefix apps/web run test

verify:
	bash scripts/verify.sh
