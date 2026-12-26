# Your memory

Everything Beluga knows about you lives in one folder on your Mac, and only there. Beluga makes the files itself the first time it needs
them, so there is nothing to set up.

- The app uses `~/Library/Application Support/Beluga`.
- Beluga started from this project (`python3 scripts/beluga_server.py`) uses this folder, `memory/`.

| File or folder | What it holds |
|---|---|
| `memory.sqlite` | your conversations as short text, facts you asked Beluga to remember, and summaries of past tasks |
| `skills/` | workflows you taught or saved, with every earlier version |
| `voice/` | how you talk, learned from your own words |
| `teach/`, `demos/`, `music/`, `library/` | lesson recordings, hums and books |
| `brain.json` | which model Beluga runs on |
| `runs/` | the log of a task while it runs; removed after it |

**Nothing in this folder is ever committed**, except this README. Git ignores the rest, and a check refuses it if someone tries to add it
anyway. To share a workflow, use **Share** in Beluga: it makes a copy without your personal details.
