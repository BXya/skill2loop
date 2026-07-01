#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
STORE="${ROOT}/.skill2loop-store"

cd "${ROOT}"
rm -rf "${STORE}"

python3 -m unittest discover -s tests
python3 -m skill2loop.cli ingest --input tests/fixtures/sessions/loop_engineering_cover_session.json --store "${STORE}"
python3 -m skill2loop.cli ingest --input tests/fixtures/sessions/loop_engineering_cover_session_2.json --store "${STORE}"
python3 -m skill2loop.cli ingest-hook --payload tests/fixtures/hook_payloads/codex_cover_hook.json --store "${STORE}"
python3 -m skill2loop.cli metrics --store "${STORE}"
python3 -m skill2loop.cli evals --store "${STORE}" --skill video-cover-maker
python3 -m skill2loop.cli propose --store "${STORE}" --skill video-cover-maker
python3 -m skill2loop.cli review-export --store "${STORE}" --skill video-cover-maker

echo "MVP artifacts written to ${STORE}"
