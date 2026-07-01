# Review Workflow

`skill2loop` supports two review styles:

1. Local Markdown review files, which are the default and require no external service.
2. Optional Lark/Feishu Base sync for teams that want spreadsheet-style approvals.

## Local Review

Generate a local review file:

```bash
python3 -m skill2loop.cli review-export --store .skill2loop-store --skill video-cover-maker
```

Open:

```text
.skill2loop-store/skills/video-cover-maker/review/review.md
```

Each action includes:

- `Problem`: what went wrong and representative feedback.
- `Plan`: what should be changed.
- `Evidence`: feedback examples or affected stage.
- `Decision`: approve, reject, or discuss.

This is the safest default for public use because no third-party system is required.

## Optional Lark/Feishu Review Board

If your team already uses Lark/Feishu Base, create your own review board:

```bash
python3 -m skill2loop.cli lark-create --name "skill2loop review board"
```

Then sync a skill by explicitly passing your own Base token and table IDs:

```bash
python3 -m skill2loop.cli lark-sync \
  --store .skill2loop-store \
  --skill video-cover-maker \
  --base-token "$SKILL2LOOP_LARK_BASE_TOKEN" \
  --proposals-table "$SKILL2LOOP_LARK_PROPOSALS_TABLE" \
  --actions-table "$SKILL2LOOP_LARK_ACTIONS_TABLE" \
  --evals-table "$SKILL2LOOP_LARK_EVALS_TABLE" \
  --episodes-table "$SKILL2LOOP_LARK_EPISODES_TABLE"
```

No default public configuration points to any private Base.

## Tables

The optional adapter writes these logical tables:

- `Skills`: skill master data, optionally separated by member and agent type.
- `Proposals`: high-level review proposal per skill.
- `Actions`: concrete change actions for approval.
- `Eval Seeds`: candidate regression tests.
- `Episodes`: source evidence records.

Rows are keyed by `sync key` so repeated syncs update current rows instead of blindly appending duplicates.

## Decision Flow

1. Review the proposal summary.
2. Approve, reject, or discuss each action.
3. Approve eval seeds only if the feedback should become a durable regression test.
4. Apply approved changes manually or with a future patch runner.

The current MVP generates evidence and actions; it does not automatically rewrite your skill files.
