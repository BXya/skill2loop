# Transcript E2E Report

This is a sanitized example report for the public repo. It describes the E2E path without including private archived session paths or external board links.

## What Ran

Synthetic JSONL transcript:

```text
tests/fixtures/transcripts/codex_cover_transcript.jsonl
```

Mapped skill:

```text
video-cover-maker
```

Commands:

```bash
python3 -m unittest discover -s tests
python3 -m skill2loop.cli ingest-transcript \
  --transcript tests/fixtures/transcripts/codex_cover_transcript.jsonl \
  --skill video-cover-maker \
  --store .skill2loop-e2e-store
python3 -m skill2loop.cli metrics --store .skill2loop-e2e-store
python3 -m skill2loop.cli evals --store .skill2loop-e2e-store --skill video-cover-maker
python3 -m skill2loop.cli propose --store .skill2loop-e2e-store --skill video-cover-maker
python3 -m skill2loop.cli review-export --store .skill2loop-e2e-store --skill video-cover-maker
```

## Expected Result

- One episode is created.
- Feedback about face size and title prominence is captured.
- Metrics are generated.
- Eval seeds are generated.
- A local Markdown review is generated.

## Optional External Board

To test a Lark/Feishu board, create your own Base with `lark-create` and pass your own table IDs to `lark-sync`. No public test depends on a private board.
