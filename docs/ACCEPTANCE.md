# Acceptance Checklist

Use this checklist before trying `skill2loop` on private or production transcripts.

## Local MVP

1. The test suite passes:

```bash
python3 -m unittest discover -s tests
```

2. The local smoke workflow runs:

```bash
scripts/run_mvp.sh
```

3. The generated store contains an episode, metrics, eval seeds, proposals, and a review file:

```text
.skill2loop-store/skills/video-cover-maker/
  episodes/
  metrics.json
  evals/evalset.jsonl
  proposals/
  review/review.md
  review/review_packet.json
```

## What To Inspect

### Trace

Check that the episode keeps meaningful decisions and human feedback, not full noisy runtime logs.

### Metrics

Metrics should measure loop progress, such as:

- acceptance rate
- first-pass acceptance rate
- average rounds to acceptance
- repeat feedback rate
- top failure labels

### Eval Seeds

Eval seeds should turn feedback into reusable checks without overfitting one private example.

### Review Actions

Review actions should be concrete enough for a human to approve or reject:

- Problem
- Plan
- Evidence
- Target: Skill / Harness / Agent / Assets / Eval

## Privacy Gate

Before sharing a generated report or review packet, confirm it does not contain:

- private local paths
- workspace names
- internal document links
- customer or company data
- credentials or tokens
- raw prompts that should not be public
