# Beluga

An open source, voice controlled desktop pet that can see your screen, remember your preferences, and use your computer for you. It's a little whale for the Mac,
and it understands English and Chinese.

<p align="center"><img src="docs/images/beluga-panel.jpg" width="640" alt="Beluga's panel: a small white whale above the question What can I do for you, with buttons for tasks and a round mic button"></p>

## The Problem

Small jobs on a computer pull you away from what you're doing. A parent who is cooking has to stop and turn a text message into a grocery order. A
songwriter has a melody in their head, and it fades while they set up a project in Logic Pro. Voice assistants can hear you, but most can't click through
the apps where the work is.

## The Solution

You press **Command+B**, click the mic and say what you want. Beluga looks at your screen, clicks and types in your own apps, shows each step, and tells you
what it did. Say "stop" at any time. It stops at the cart, never sends an email unless you ask it to, and asks before it deletes anything for good.

| Say this | Beluga does this |
|---|---|
| "Take notes for our conversation" | writes short notes in Apple Notes while people talk, in the room or on a call |
| "Add this recipe to my cart" | fills your Instacart cart, reads it back, and stops there |
| "Clean up my promotions" | deletes Gmail promotions 50 at a time, after asking once |
| "Let me hum a melody" | asks for a tempo, plays a C, counts you in, and opens the notes in Logic Pro as you sang them |
| "Turn my Harbor recording into a MIDI file" | finds a recording you already have and writes down its melody |
| "Let me teach you to …" | watches you do a task once, then does it your way |

## How to Use

### What you need

- A Mac with macOS 13 or later, and 3 GB of free space
- Apple's Command Line Tools (`xcode-select --install`) or Xcode
- Claude Code or Codex, signed in to your own plan. Beluga has no API key and no server of its own.

| Runs on | Comes with | Sign in |
|---|---|---|
| Claude Code | the Claude desktop app, or Claude Code | `scripts/claude`, then `/login` |
| Codex | the ChatGPT app, or the Codex CLI | `codex login` |

Check each company's terms before you give Beluga to other people; a personal plan may not cover that.

### Set it up

```bash
git clone https://github.com/susiefan/beluga.git
cd beluga
scripts/build_app.sh && open ~/Applications/Beluga.app
```

The first run downloads about 800 MB, then takes you through the permissions, your Claude or ChatGPT plan, and how Beluga should listen. There's no ready-made
download yet.

### Try it

```
You:     Make a note that says call the school
Beluga:  Got it, I'm on it.   (opens Notes, writes it, checks it)
Beluga:  All done!
```

- **Tap to talk:** one click turns the mic on, the next turns it off. **Always listening:** say "Beluga" or 白鲸.
- **Every button can be said**, in English or Chinese: "start", "go back", "open in Logic".
- **"Stop"**, the Stop button, or Escape twice ends a task.
- **Minimized, it's a little whale** above your other apps. It glows pink while the mic is open and swims while it works.
- **To keep it out of an app**, add the app's name to `~/Library/Application Support/Beluga/blocked-apps.txt`, one per line.

### What leaves your Mac

- **Sent to Claude or Codex, whichever you chose:** your words as text, and screenshots during a task. History shows what was sent.
- **Stays on your Mac:** your voice. Speech is recognized there, and each recording is deleted right after.
- **Always listening:** while a task runs, words that could be an instruction are checked with Claude or Codex. All other talk is dropped on the Mac.
- **Never captured:** password fields, payments and identity checks. Beluga pauses there.
- **Never in this repo:** what Beluga remembers about you. See [memory/README.md](memory/README.md).

## How It Works

```mermaid
flowchart LR
  A[Your voice] --> B[Whisper, on your Mac]
  B --> C[Beluga's local server]
  C <--> D[Claude Code or Codex]
  C --> E[Mac tools: look, click, type]
  E --> F[Your apps]
  F -->|screenshot| C
```

Whisper turns your speech into text on the Mac. A small server on your Mac passes the request to Claude Code or Codex with a set of Mac tools: look at the
screen, click, type, read text. The model takes one step, sees the result, and takes the next. Tasks that need care, such as groceries or email, follow a
written procedure in [`skills/`](skills). Memory is a small database on your Mac.

More: [how Beluga is built](docs/DEVELOPMENT.md) and [its tests](docs/TESTING.md).

## Tradeoffs and Decisions

- **Your own apps, not a connection to each service.** Clicking through the screen is slower than using an API, but it works in apps that have none, with the
  accounts you're already signed in to.
- **Speech stays on the Mac, not in the cloud.** The final words take about 1.6 seconds on a 2017 Intel Mac. In return, what's said in the room isn't sent
  anywhere as sound, and Chinese and English can be mixed in one sentence.
- **Your Claude or ChatGPT plan, not a Beluga subscription.** There's nothing extra to pay us, but setup takes longer, and you need one of the two.
- **It asks before anything that's hard to undo.** Filling a cart is easy to check; a wrong order isn't. So it never checks out for you, and it deletes email for good
  only after you say yes.
- **Hummed notes stay as you sang them.** Snapping them to the beat looks tidier, but it changes the melody. You can still do that in Logic.

## What I Learned

- **Knowing when someone has finished talking is harder than knowing what they said.** An early version cut people off at 20 seconds, and a long grocery list got
  lost. Now there's no limit: Beluga reads long talk in pieces, at your pauses, and treats it as one request.
- **A voice assistant hears itself.** Beluga took its own spoken lines for requests until it learned to ignore them.
- **Measure before you blame the user's timing.** Hummed notes landed on the wrong beat because the reader placed them up to 80 ms off. We compared three
  readers on the same takes and switched to the one that was closest.
- **People repeat their habits.** For groceries, past orders and Buy It Again are a better start than a search box.

## Next Steps

- [ ] Test it on Apple silicon and on newer versions of macOS. So far it has only run on one Intel Mac with macOS 13.
- [ ] Run three newer steps on real accounts: deleting Gmail promotions for good, groceries from past orders, and opening a new Logic project beside an open one
- [ ] Test it with more real voices, a real Zoom call, and a first setup on a new Mac
- [ ] Post a ready-made download, signed so macOS opens it without a warning
- [ ] Support more than the main display

## Contributing

Share a workflow you taught Beluga, or improve one: start with [CONTRIBUTING.md](CONTRIBUTING.md). Nobody's personal data goes into this repo. The rule is in
[AGENTS.md](AGENTS.md); turn on its check before your first commit:

```bash
git config core.hooksPath .githooks
```

## Built With

- [Claude Code](https://claude.com/claude-code) and [Codex](https://openai.com/codex/): deciding what to do
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper): speech recognition on the Mac
- [GAME](https://github.com/openvpi/GAME) and hum2midi: hummed melodies to notes
- [CosyVoice](https://github.com/FunAudioLLM/CosyVoice): made Beluga's voice
- Python, PyObjC, Objective-C and plain JavaScript

## License

[MIT](LICENSE). The GAME humming model is a separate download and **not for commercial use**. Everything Beluga includes or downloads is in
[CREDITS.md](CREDITS.md).

---

Built by [Susie Fan](https://github.com/susiefan) · Alya in Tech
