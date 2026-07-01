# Test Report

This report documents the public synthetic test suite. It intentionally does not include private archived sessions or external review-board links.

## Commands

```bash
python3 -m unittest discover -s tests
scripts/run_mvp.sh
```

## Covered Flows

- session fixture -> episode
- hook payload -> transcript -> episode
- transcript noise filtering
- feedback -> labels
- episode -> metrics
- feedback -> eval seeds
- metrics + evidence -> proposal
- proposal -> review packet
- proposal -> local Markdown review
- skills-sync review fixture -> review row / decision JSON

## Expected Smoke Output

`scripts/run_mvp.sh` writes artifacts under:

```text
.skill2loop-store/skills/video-cover-maker/
```

Typical generated files:

```text
episodes/<run_id>/manifest.json
episodes/<run_id>/trace.jsonl
episodes/<run_id>/feedback.json
metrics.json
evals/evalset.jsonl
proposals/<proposal_id>/diagnosis.md
review/review_packet.json
review/review.md
```

## Current Limits

- Feedback extraction is heuristic and intentionally conservative.
- The MVP generates proposals but does not automatically patch skill files.
- Lark/Feishu sync is optional and must be configured with your own Base token and table IDs.
- Raw transcripts can contain private data; keep runtime stores out of git.
