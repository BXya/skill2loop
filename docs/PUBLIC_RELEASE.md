# Public Release Notes

This repo is now configured as a local-first public MVP.

## What Is Safe In The Current Tree

- No private Base token, table ID, local user path, or member key is used as a default.
- Runtime stores are ignored by git.
- Test fixtures are synthetic.
- Lark/Feishu sync is optional and requires user-provided configuration.
- Local Markdown review export is the default approval surface.

## Important: Do Not Publish The Existing Git History

Earlier commits in this local repository contained private paths and review-board IDs. The current files are sanitized, but the history is not.

For a public release, publish a clean-history copy:

```bash
rsync -a --exclude .git --exclude .skill2loop-store ./ /tmp/skill2loop-public/
cd /tmp/skill2loop-public
git init
git add .
git commit -m "Initial public MVP"
```

Then create a new public remote from that clean copy.

## Preflight Checks

```bash
python3 -m unittest discover -s tests
python3 -m py_compile skill2loop/*.py
git diff --check
scripts/run_mvp.sh
rg -n '<your-private-domain>|<your-name>|<your-board-token>|/Users/<your-user>' .
```

Replace the placeholders with private names, domains, board IDs, and local path fragments from your own environment. The command should return no private identifiers. Generic references to optional Lark/Feishu support are expected.
