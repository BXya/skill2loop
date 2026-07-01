# skills-sync Integration

`skill2loop` can bridge an external skills-sync package into the same human review workflow.

The integration is optional. The core loop does not require any specific skills-sync implementation.

## Why Integrate

A skills-sync tool usually knows how to:

- discover local skill roots
- snapshot skill files
- detect file changes
- generate diffs and review packets
- commit approved changes into an audit repository

`skill2loop` adds the session evidence layer:

- which real runs produced the feedback
- which loop metrics changed
- whether the proposed update targets Skill, Harness, Agent, Assets, or Eval
- a human approval surface

## Review Row Export

```bash
python3 -m skill2loop.cli skills-sync-review-row \
  --review-json /path/to/reviews/<review_id>/review.json
```

This prints a flattened row suitable for a local review file or optional spreadsheet board.

## Decision JSON

```bash
python3 -m skill2loop.cli skills-sync-write-decision \
  --review-json /path/to/reviews/<review_id>/review.json \
  --approve \
  --commit-body "Approved after review."
```

The generated `decision.json` can be handed back to your skills-sync commit flow.

## Optional Skill Master Sync

If your skills-sync tool has a `current.json` state file, you can sync it into an optional Lark/Feishu skill master table:

```bash
python3 -m skill2loop.cli lark-sync-skills \
  --state-json /path/to/skills-sync/state/current.json \
  --config-json /path/to/skills-sync/config.json \
  --base-token "$SKILL2LOOP_LARK_BASE_TOKEN" \
  --table-id "$SKILL2LOOP_LARK_SKILLS_TABLE" \
  --member-name "Example User" \
  --member-key "example-user" \
  --device-name "Example Workstation"
```

The stable identity is:

```text
member key + source system + skill id
```

This avoids mixing same-name skills from different members, agents, or source roots.

## Privacy

Skill state files can contain local paths and internal skill names. Treat synced master data as team-private unless sanitized.
