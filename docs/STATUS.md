# Status

## Current MVP

Implemented:

- session fixture ingestion
- hook payload ingestion
- JSONL transcript ingestion
- local artifact store with SQLite index
- per-skill metrics
- feedback-derived eval seed candidates
- optimization proposals
- human review packet
- local Markdown review export
- optional Lark/Feishu Base sync adapter
- optional skills-sync bridge

## Public Defaults

- Local review export is the default workflow.
- External review boards require explicit user-provided configuration.
- No private Base token, table ID, local path, or member key is hardcoded as a default.

## Current Limits

- Feedback classification is heuristic.
- The system proposes changes but does not automatically patch skills.
- Generated stores can contain private transcript data and should not be committed.
