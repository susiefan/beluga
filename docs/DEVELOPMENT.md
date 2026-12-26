# How Beluga is built

For people who change Beluga or make its download. To use Beluga, read the [README](../README.md).

## The parts

| Part | Language | What it does |
|---|---|---|
| `scripts/launcher.m`, `app/setup.html` | Objective-C, HTML | the downloaded app: the first window, then starts Beluga |
| `scripts/beluga_app.py` | Python, PyObjC | the window, the menu, Command+B, permissions |
| `app/index.html`, `app/beluga.js` | HTML, JavaScript | everything you see: the panel and the whale |
| `scripts/beluga_server.py` | Python | a server on 127.0.0.1 that runs requests and serves the panel |
| `scripts/beluga_whisper.py` | Python | speech recognition, in a process of its own |
| `scripts/beluga_tools.py` | Python | what Claude or Codex can do on the Mac: look, click, type |

Each person who uses a Mac gets their own port: 8770 for the first account, 8771 for the second. The server refuses every website.

Everything Beluga keeps is in `~/Library/Application Support/Beluga`: its code, Python, speech models, and your memory. Deleting that folder is a
full reset.

## Every folder and main file

| Path | What it is |
|---|---|
| `app/` | the panel |
| `scripts/beluga_server.py` | runs each request and serves the panel |
| `scripts/beluga_brain.py` | the two backends, and the place to add another |
| `scripts/beluga_tools.py` | what the model can do on the Mac |
| `scripts/beluga_music.py`, `beluga_sing.py`, `beluga_recording.py`, `hum2midi/` | a hummed take (read by [GAME](https://github.com/openvpi/GAME)) or a recording (read by hum2midi), turned into notes |
| `scripts/beluga_connect.py` | connects Claude and Codex, and checks that they work |
| `scripts/beluga_memory.py`, `beluga_talks.py`, `beluga_learn.py` | memory, conversations, and what it learns from corrections |
| `scripts/beluga_teach.py`, `recorder.py`, `beluga_workflows.py`, `beluga_share.py` | teaching, workflows and sharing |
| `skills/` | the workflows Beluga comes with |
| `workflows/` | the ones people share |
| `memory/` | where Beluga keeps your data when you run it from this folder; committed empty |
| `tests/` | what each part has to do; see [TESTING.md](TESTING.md) |

## Claude Code and Codex

Beluga connects to each one it finds and shows it in its menu, under **Runs on**: a green dot when it works, **Reconnect** when you're signed
out, **Set up** when it isn't there yet. Choose the one you want. You can change it at any time, and an earlier conversation goes on with the other one. Beluga
never changes it by itself, because your screenshots would then go to another company.

Both get Beluga's tools and nothing else: their own shell, browser, plugins and file access are switched off, and neither keeps a conversation.
Check each company's terms before you give Beluga to other people; a personal plan may not cover that.

`BELUGA_MODEL` and `BELUGA_CODEX_MODEL` pick the model, and `BELUGA_BRAIN=claude` or `codex` picks the backend for one run.

## Why speech recognition is a download of its own

Claude and Codex take text and pictures from Beluga, not sound. So Beluga turns speech into text first, with
[Whisper](https://github.com/SYSTRAN/faster-whisper), on the Mac.

| Choice | Download | Why, or why not |
|---|---|---|
| **Whisper, on the Mac** (what we use) | about 630 MB | Understands Chinese and English in one sentence. Nothing you say leaves the Mac for it. |
| macOS's own recognition | none | One language at a time. Whether a language works without Apple's servers depends on the Mac: on our 2017 test Mac, English does and Chinese doesn't. |
| A service on the internet | none | What you say leaves the Mac, it usually costs money per minute, and it needs a connection. With Always listening, that would be everything said in the room. |

Beluga uses two Whisper models, because one can't be both quick and accurate enough:

| Model | Size | Used for | Time for a short sentence (2017 Intel Mac) |
|---|---|---|---|
| `base` | 145 MB | live captions, and listening for "Beluga" or 白鲸 | about 0.3 s |
| `small` | 484 MB | requests, dictation, notes | about 1.2 s |

Whisper also writes the notes of a call, and tells which language a story or a video is in.

macOS's recognition has one job: the first quick captions in English. Beluga asks macOS whether it can do that without Apple's servers
(`captions_stay_here` in `beluga_permissions.py`), and goes without if it can't.

**To make the download smaller:** Beluga runs both models at 8 bits, but downloads them at 16. Models converted to 8 bits would be about half the
size. We would have to make and host them ourselves. Using only `base` would save 484 MB, but it misses more, above all Chinese and accents.

## The setup

The first run has two halves, because a new Mac doesn't have the Python that Beluga's panel needs.

| # | Screen | Who shows it | What happens |
|---|---|---|---|
| 1 | Language | setup window | English or 中文, saved in the file `language`. You can speak both either way. |
| 2 | What's coming | setup window | The four things to do. Stops here if there is less than 3 GB free. |
| 3 | Downloads | setup window | Python, the packages, the speech models, the humming model: about 800 MB, with a bar for each. |
| 4 | Permissions | panel | Microphone, Camera, Speech Recognition, Accessibility, Screen Recording. macOS asks; Beluga never answers for you. |
| 5 | Claude or Codex | panel | Finds it, signs you in on the company's own page, and tests it with one real question. |
| 6 | How it listens | panel | After a click, or always, for its name. |
| 7 | Try me | panel | One sentence to say. After this the file `onboarded` exists, and the setup doesn't come back. |

- **Opened from the disk image?** The setup asks to be moved to Applications first. From the image, it would be gone after ejecting it.
- **No internet, or quit halfway?** What is there stays. The next start goes on from that point.
- **Permissions come before the sign-in**, because testing Claude or Codex looks at the screen once.
- **macOS wants a restart after Screen Recording.** The panel remembers the step (`beluga-first` in its local storage).
- **Permissions and the sign-in can be left for later.** Beluga asks again when it needs them.

Where to change it: steps 1 to 3 are in `app/setup.html`, and `launcher.m` does the work behind them. Steps 4 to 7 are `firstShow` in
`app/beluga.js`. Every text needs both languages; `tests/words.js` checks the panel's.

### The downloads

`scripts/setup_python.sh` does them, for the download and for `build_app.sh`.

- Python comes from [python-build-standalone](https://github.com/astral-sh/python-build-standalone), for Apple silicon or Intel. Its checksum is in
  the script; a file that doesn't match is thrown away.
- The packages are in `scripts/requirements.txt`, each at one version, and only as ready-made files: nothing is compiled on the user's Mac.
- The speech models come from Hugging Face, each at one exact revision.
- `setup_python.sh --check` says whether everything is there. With `BELUGA_STEPS=1` it prints its progress for the window, such as `@voice 42`.

When you change a version, check that it has a file for **both** kinds of Mac and for **macOS 13**: `python3 scripts/check_downloads.py` reads the
listings and downloads nothing. `av` 18 has no file for Apple silicon on macOS 13, so Apple silicon gets `av` 15.1.

## Make the download

```bash
scripts/make_dmg.sh 0.2.0
```

This makes `dist/Beluga-0.2.0.dmg`, about 5 MB, for Apple silicon and Intel. It takes only files Git knows, so nothing of yours gets in. Then
test it:

```bash
bash tests/dmg.sh
```

### Signing, so it opens without a warning

Without a certificate, macOS stops the app on other people's Macs: they have to allow it under **System Settings, Privacy & Security, Open Anyway**.
The image then has a note that explains this. macOS may also ask for all permissions again after an update, because it can't tell that the new
version comes from the same people.

Both go away with a paid [Apple Developer](https://developer.apple.com/programs/) account:

1. Create a **Developer ID Application** certificate and put it in your keychain.
2. Store the sign-in for Apple's check once: `xcrun notarytool store-credentials beluga`
3. Make the image: `BELUGA_SIGN="Developer ID Application: …" BELUGA_NOTARY=beluga scripts/make_dmg.sh 0.2.0`

This path is written, but hasn't been tried: we don't have a certificate yet.

### The icon and the whale

There is one drawing of the whale, in `app/index.html`. Everything else comes from it: `scripts/whale_svg.py` writes it as an SVG file,
`scripts/make_icon.py` makes the app icon, and the minimized whale and the setup window use it too. Change it there only.

## Work on Beluga

`scripts/build_app.sh` installs the version in this folder into `~/Applications`. It uses a smaller launcher than the download, so macOS keeps your
permissions from one build to the next. If you also install the download on the same Mac, macOS asks for the permissions once more.

The tests are listed in [TESTING.md](TESTING.md). Nothing personal goes into this repo: see [AGENTS.md](../AGENTS.md).

## Not checked yet

- The whole setup with its real downloads, on a Mac that has never had Beluga.
- Apple silicon. Every program is built for it, and every package has a file for it, but nobody has run it there.
- macOS 14 and later. Beluga has only run on macOS 13.
- Signing with a Developer ID, and Apple's check.

## The humming model

A take hummed to Beluga's click is read by [GAME](https://github.com/openvpi/GAME) 1.0.3 small (`scripts/beluga_sing.py`). The setup downloads it, 46 MB, and checks it.
Its code is MIT, but **the model is CC BY-NC-SA 4.0: not for commercial use**. If Beluga is ever sold, replace it. Without it, hum2midi reads the take.

Measured on Dec 20, 2026, note starts compared with the true ones:

| | 8 made-up hums (131 notes): within 30 ms | right pitch | 6 real takes (65 clear starts): within 30 ms |
|---|---|---|---|
| **GAME** | 94% | 123 | 91% |
| hum2midi | 77% | 104 | 55% (it couldn't read two of them) |
| Basic Pitch | 72%, with 182 extra notes | 102 | 65% |
