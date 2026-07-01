#!/usr/bin/env bash
set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="${SKILL2LOOP_ROOT:-$(cd "${SCRIPT_DIR}/.." && pwd)}"
STORE="${SKILL2LOOP_STORE:-${ROOT}/.skill2loop-store}"
LOG="${SKILL2LOOP_HOOK_LOG:-${STORE}/hook/events.jsonl}"

cd "${ROOT}" || exit 0

python3 -m skill2loop.cli --store "${STORE}" hook-run --log "${LOG}"
