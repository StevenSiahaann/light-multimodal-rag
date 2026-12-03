#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "=================================================================="
echo " Light Multimodal Legal RAG — 5-Gate Verification Suite"
echo "=================================================================="

# Gate 1: Hardcoded Secret Scan
echo "[Gate 1/5] Scanning tracked files for hardcoded API keys & secrets..."
if grep -RInE "(AIza[0-9A-Za-z_-]{30,}|sk-[0-9A-Za-z]{30,}|AQ\.[0-9A-Za-z_-]{20,})" apps scripts deploy docs README.md .env.example 2>/dev/null; then
  echo "[FAIL] Gate 1: Potential secret detected!"
  exit 1
fi
echo "[PASS] Gate 1: Zero hardcoded secrets."

# Gate 2: Architectural & UI Anti-Glassmorphism Invariants
echo "[Gate 2/5] Checking UI solid-surface & TypeScript strict invariants..."
if grep -RInE "backdrop-blur|backdrop-filter:\s*blur" apps/web/src 2>/dev/null; then
  echo "[FAIL] Gate 2: Prohibited glassmorphism blur detected in UI!"
  exit 1
fi
if grep -RInE ":\s*any\b" apps/web/src 2>/dev/null; then
  echo "[FAIL] Gate 2: Prohibited TypeScript 'any' detected!"
  exit 1
fi
echo "[PASS] Gate 2: Architectural & solid-surface invariants clean."

# Gate 3: Python Lint & Automated Test Suite
echo "[Gate 3/5] Running Ruff linter & Pytest AAA suite..."
apps/api/.venv/bin/ruff check --config apps/api/pyproject.toml apps/api scripts
apps/api/.venv/bin/pytest apps/api/tests -q
echo "[PASS] Gate 3: Backend lint & Pytest suite green."

# Gate 4: Frontend Static Typecheck & Vitest Suite
echo "[Gate 4/5] Running TypeScript typecheck & Vitest UI tests..."
npm --prefix apps/web run typecheck
npm --prefix apps/web run test
echo "[PASS] Gate 4: Frontend typecheck & Vitest suite green."

# Gate 5: Production Frontend Build & Sample PDF Integrity
echo "[Gate 5/5] Verifying production web build & sample scanned PDF..."
npm --prefix apps/web run build >/dev/null
test -s data/samples/Perpres_76_2013.pdf
echo "[PASS] Gate 5: Production bundle & Perpres_76_2013.pdf verified."

echo "=================================================================="
echo " ALL 5 VERIFICATION GATES PASSED [PASS]"
echo "=================================================================="

