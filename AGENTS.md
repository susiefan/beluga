# Rules for anyone, or any agent, working in this repo

Beluga is a voice agent for the Mac. This repo is meant to be public. Read this before you commit.

## Commit rule: no personal content

1. **Never commit a user's memory.** Conversations, requests and answers, facts, past tasks, speaking profiles, recordings, screenshots, logs,
   and results from someone's real accounts (email, carts, playlists, calendar) stay on that person's Mac.
2. **`memory/` ships empty.** The folder and its README are committed so that Beluga works for everyone who downloads it. Nothing else in it is,
   ever. Don't add exceptions to `memory/.gitignore`.
3. **How-to knowledge may be committed**, once it's general: steps, app names, buttons, settings and the reasons for a choice. It goes in `skills/`
   (comes with Beluga) or `workflows/` (shared by people).
4. **Take out personal details first**: names, addresses, emails, phone and account numbers, amounts, private links, file names, tastes. Where an
   example helps, make one up, and keep it obviously made up (Alex Example, alex@example.com, 555-0100).
5. **The same goes for workflows other people share.** Beluga tells them, before it makes the copy, that it removes personal details and uses
   made-up examples, and shows them the result before saving.
6. **Tests and docs follow the rule too.** Write what was checked and whether it passed, not what was in the account.

`scripts/check_commit.py` enforces this on every commit and push (`git config core.hooksPath .githooks`) and on every pull request. If it stops you,
take the detail out. Don't get around it with `--no-verify`.

## Other rules

- Everything that needs a model goes through `scripts/beluga_brain.py`. It must work on both Claude Code and Codex.
- Keep documents here only if users or contributors need them. The launch plan, requirements, dashboard, mockups and other planning files are internal:
  they live in a separate folder outside this repo, and the commit check refuses them.
