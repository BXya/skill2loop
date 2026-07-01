# TODO

## Milestone 0 - Repo Hygiene

- [x] Initialize repo
- [x] Add tests and synthetic fixtures
- [x] Remove private default configuration before public release

## Milestone 1 - Local Loop Ledger

- [x] Define episode / trace / feedback / metrics / proposal data structures
- [x] Build SQLite + file artifact store
- [x] Provide synthetic session fixtures
- [x] Provide ingest commands

## Milestone 2 - Per-skill Metrics

- [x] Aggregate acceptance rate, average acceptance rounds, feedback count, repeat feedback rate
- [x] Write per-skill metrics JSON

## Milestone 3 - Feedback -> Eval

- [x] Map natural-language feedback to labels / stage / severity
- [x] Generate eval seed JSONL
- [x] Link eval seeds to source episodes

## Milestone 4 - Attribution -> Proposal

- [x] Attribute evidence to Agent / Harness / Skill / Assets / Eval
- [x] Generate reviewable proposals and actions
- [x] Export local Markdown review files

## Milestone 5 - Hook Adapter

- [x] Add safe Stop/SessionEnd hook runner
- [x] Support transcript JSONL ingestion
- [ ] Add official skill lifecycle hooks when host agents expose them
- [ ] Add more transcript adapters

## Milestone 6 - Replay & Regression

- [ ] Convert approved eval seeds into runnable regression tests
- [ ] Compare old skill vs proposed skill on replay cases
- [ ] Add regression gate before applying approved changes

## Milestone 7 - Human Review

- [x] Local review packet
- [x] Local Markdown review export
- [x] Optional Lark/Feishu sync adapter
- [ ] Read approved decisions back from local files or external boards
- [ ] Apply approved proposals to target skill repositories
