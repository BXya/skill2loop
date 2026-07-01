# Hooks

`skill2loop` includes a safe hook entrypoint for agent Stop/SessionEnd events. The hook is non-blocking: failures are logged and the host agent should continue normally.

## Script

```bash
scripts/skill2loop-hook.sh
```

The script reads a hook JSON payload from stdin and calls:

```bash
python3 -m skill2loop.cli hook-run
```

Useful environment variables:

- `SKILL2LOOP_ROOT`: repo path. Defaults to the parent of this script.
- `SKILL2LOOP_STORE`: local store path. Defaults to `<repo>/.skill2loop-store`.
- `SKILL2LOOP_HOOK_LOG`: optional hook event log path.
- `SKILL2LOOP_LARK_BASE_TOKEN`: optional Lark/Feishu Base token.
- `SKILL2LOOP_LARK_PROPOSALS_TABLE`: optional proposals table ID.
- `SKILL2LOOP_LARK_ACTIONS_TABLE`: optional actions table ID.
- `SKILL2LOOP_LARK_EVALS_TABLE`: optional eval seeds table ID.
- `SKILL2LOOP_LARK_EPISODES_TABLE`: optional episodes table ID.
- `SKILL2LOOP_LARK_SKILLS_TABLE`: optional skill master table ID.
- `SKILL2LOOP_MEMBER_KEY`: optional stable member identifier.
- `SKILL2LOOP_AGENT_TYPE`: optional agent type label.

If Lark/Feishu variables are not set, the hook writes only local artifacts.

## Example Hook Command

Use an absolute path in your agent's hook config:

```json
{
  "type": "command",
  "command": "/path/to/skill2loop/scripts/skill2loop-hook.sh >/dev/null 2>&1"
}
```

## Manual Test

```bash
python3 -m skill2loop.cli --store /tmp/skill2loop-hook-test hook-run \
  --payload tests/fixtures/hook_payloads/codex_cover_hook.json
```

Expected artifacts:

```text
/tmp/skill2loop-hook-test/skills/<skill>/episodes/<run_id>/manifest.json
/tmp/skill2loop-hook-test/skills/<skill>/review/review_packet.json
```
