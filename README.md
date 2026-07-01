# skill2loop

Turn one-off skill usage into traceable, evaluable, human-reviewed improvement loops.

`skill2loop` is an early MVP for teams who use agent skills and want those skills to improve from real sessions instead of disappearing into chat history. It captures a skill run, extracts useful trace and feedback, calculates per-skill metrics, and generates reviewable improvement actions.

The default workflow is local-first. External review boards such as Lark/Feishu Base are optional adapters, not required infrastructure.

## Core Model

- **Trace**: what the agent did and what decisions mattered.
- **Metrics**: whether the loop is improving, for example acceptance rounds and repeat feedback rate.
- **Feedback**: human corrections and preferences, extracted from session transcripts.
- **Optimization**: reviewable actions attributed to Skill, Harness, Agent, Assets, or Eval.

## Quick Start

```bash
git clone <repo-url> skill2loop
cd skill2loop
python3 -m unittest discover -s tests

python3 -m skill2loop.cli ingest \
  --input tests/fixtures/sessions/loop_engineering_cover_session.json \
  --store .skill2loop-store

python3 -m skill2loop.cli ingest-hook \
  --payload tests/fixtures/hook_payloads/codex_cover_hook.json \
  --store .skill2loop-store

python3 -m skill2loop.cli metrics --store .skill2loop-store
python3 -m skill2loop.cli evals --store .skill2loop-store --skill video-cover-maker
python3 -m skill2loop.cli propose --store .skill2loop-store --skill video-cover-maker
python3 -m skill2loop.cli review-export --store .skill2loop-store --skill video-cover-maker
```

Then inspect:

```text
.skill2loop-store/
  registry.sqlite
  skills/video-cover-maker/
    episodes/
    evals/
    proposals/
    review/review.md
    review/review_packet.json
```

## CLI Overview

- `ingest`: ingest a synthetic session JSON fixture.
- `ingest-hook`: ingest a hook payload containing `transcript_path`.
- `hook-run`: safe non-blocking hook entrypoint for agent Stop/SessionEnd hooks.
- `ingest-transcript`: ingest a Codex/Claude-style JSONL transcript.
- `metrics`: aggregate per-skill metrics.
- `evals`: generate eval seed candidates from feedback.
- `propose`: generate an optimization proposal.
- `review-packet`: write a machine-readable review packet.
- `review-export`: write a local Markdown review file for human approval.

Optional adapters:

- `lark-create`, `lark-sync`, `lark-sync-skills`: sync review data to a Lark/Feishu Base that you own.
- `skills-sync-*`: bridge an external skills-sync review package into the same review flow.

## Local Review

The local review file is the recommended public default:

```bash
python3 -m skill2loop.cli review-export --store .skill2loop-store --skill video-cover-maker
```

It creates `review/review.md` with concrete actions in this shape:

```text
Problem: what went wrong, with representative human feedback
Plan: what should change
Evidence: source feedback and affected stage
Decision: approve / reject / discuss
```

## Optional Lark/Feishu Sync

If you want a spreadsheet-style review board, create your own Base and pass its IDs explicitly. No public command ships with a default Base token or table ID.

```bash
python3 -m skill2loop.cli lark-create --name "skill2loop review board"

python3 -m skill2loop.cli lark-sync \
  --store .skill2loop-store \
  --skill video-cover-maker \
  --base-token "$SKILL2LOOP_LARK_BASE_TOKEN" \
  --proposals-table "$SKILL2LOOP_LARK_PROPOSALS_TABLE" \
  --actions-table "$SKILL2LOOP_LARK_ACTIONS_TABLE" \
  --evals-table "$SKILL2LOOP_LARK_EVALS_TABLE" \
  --episodes-table "$SKILL2LOOP_LARK_EPISODES_TABLE"
```

## Repo Map

```text
skill2loop/
  cli.py              # command line entrypoint
  episodes.py         # session fixture -> episode
  transcripts.py      # JSONL transcript -> episode
  hooks.py            # hook payload parsing and skill inference
  metrics.py          # per-skill metrics
  evals.py            # feedback -> eval seeds
  proposals.py        # attribution and proposal generation
  review.py           # local review packet / Markdown export
  lark_sync.py        # optional Lark/Feishu Base adapter
  skills_sync.py      # optional skills-sync bridge
  storage.py          # SQLite + file artifact store
  taxonomy.py         # feedback labels and attribution rules
scripts/
  run_mvp.sh          # local smoke workflow
  skill2loop-hook.sh  # portable hook wrapper
tests/
  fixtures/           # synthetic fixtures only
```

## Privacy Notes

`skill2loop` can ingest raw agent transcripts. Those transcripts may contain private prompts, file paths, customer data, credentials, or internal links. Treat `.skill2loop-store/` as private runtime data and do not commit it.

Before publishing reports generated from real sessions, sanitize them or replace them with synthetic examples.

If you are publishing this project publicly, read [`docs/PUBLIC_RELEASE.md`](docs/PUBLIC_RELEASE.md) first. The working tree is sanitized, but an existing private development history should be replaced with a clean public history.
