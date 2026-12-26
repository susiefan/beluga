# Workflows people share

Each file here teaches Beluga one task. They show up in Beluga under **Workflows**, marked "Shared", and run only when you press
**Start**.

| Folder | What's in it | In this repo? |
|---|---|---|
| `workflows/` | workflows people contribute, one file each | yes |
| `workflows/community.json` | workflows people keep in their own repo, as a list of links | yes |
| `skills/` | the workflows Beluga comes with | yes |
| `memory/` | your own memory, conversations and taught workflows | never; only its README |

## The format

It's the `SKILL.md` format that [Claude's skills](https://agentskills.io/specification) use, with what Beluga needs added. Start from
[`TEMPLATE.md`](TEMPLATE.md).

| Part | Where it comes from | What it's for |
|---|---|---|
| `name`, `description`, `license` | Claude's format | the file's name; what it does and when to use it |
| `metadata: title, start, apps, author` | Beluga | the button's words, the request it sends, the apps it uses, your GitHub name |
| `metadata: ask` (optional) | Beluga | the one question to ask first, when something changes each time |
| `## Goal`, `## Steps`, `## Check`, `## Never` | Beluga | a good result, numbered steps, how to confirm it, what not to touch |
| `## How to decide`, `## Example` (optional) | Beluga | rules and reasons; one made-up example |

Write steps for a person who can see the screen: name the app and the button, never a screen position.

## No personal details, ever

A shared workflow holds how to do a task, never whose task it was. No names, addresses, emails, phone or account numbers, amounts,
private links or file names. Use made-up examples, such as Alex Example and alex@example.com.

**Share** in Beluga does this for you: it tells you what it will take out, makes a clean copy with made-up examples, and shows it to
you before saving. The same check runs on every commit and every pull request.

How to send yours in: [CONTRIBUTING.md](../CONTRIBUTING.md).
