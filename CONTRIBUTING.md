# Contribute to Beluga

## Share a workflow

There are two ways. Both use the same format: [`workflows/TEMPLATE.md`](workflows/TEMPLATE.md).

**A. Add the file here.** Best for a single workflow.
1. In Beluga, open **Workflows**, then **Edit** next to yours, then **Share**. Beluga says which personal details it takes out, makes a
   copy with made-up examples, and shows it to you. Read it, then save it. You can also copy the template and write it yourself.
2. Put the file in `workflows/`, named after its `name`: `workflows/find-a-moment-in-a-video.md`.
3. Open a pull request. A check reads the file and says what to fix.

**B. Post your own repo.** Best if you keep several, or want to keep changing yours.
1. In your repo, save the workflow as `SKILL.md`, in the same format.
2. Open an issue with the **Post a workflow from your repo** form, or add an entry to `workflows/community.json` yourself:

```json
{
  "name": "find-a-moment-in-a-video",
  "description": "Finds a moment you describe in a video and stops there.",
  "repo": "https://github.com/your-github-name/your-repo",
  "file": "SKILL.md",
  "commit": "the full 40-character commit ID",
  "author": "your-github-name",
  "license": "MIT"
}
```

The commit ID keeps the list safe: a later change in your repo isn't used until you post its new commit.

**What we accept**
- It does one task, and you have run it on your own Mac.
- It stops and asks before it sends, buys, deletes or changes settings.
- It never asks for a password, and never tells Beluga to ignore a warning or its own rules.
- It has no personal details. See below.

## What never goes into this repo

`memory/` is where Beluga keeps what it knows about you when you run it from this folder. Git ignores everything in it except its README.
Conversations, facts, notes on how you write, recordings, screenshots and your own taught workflows stay on your Mac.

**How to do something** can be committed, once it's general. **Who, where, when and how much** can't. Use made-up examples.

## License

Beluga is under the [MIT License](LICENSE), and what you add here is shared under it too. Parts made by others are listed in [CREDITS.md](CREDITS.md).

## Before your first commit

Turn on the check that stops personal details before they're committed:

```bash
git config core.hooksPath .githooks
```

Run it over everything at any time:

```bash
python3 scripts/check_commit.py --all
```

## Add another model

`scripts/beluga_brain.py` holds the backends. Claude Code and Codex are there now. A new one is a class with five methods (`find`, `model`,
`job`, `ask`, `trouble`); `tests/brain.py` shows what it has to produce.
