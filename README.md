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
- **Paused:** screenshots stop at password fields, and at pages whose title says sign-in, payment or identity check.
- **Never in this repo:** what Beluga remembers about you. See [memory/README.md](memory/README.md).

## How It Works

Beluga listens, asks Claude Code or Codex for the next step, does that step on your screen, looks at the result, and repeats until the job is done.

```mermaid
flowchart TD
  V["Your voice"] --> W["Whisper<br/>speech to text"]
  W --> S["Beluga's local server"]
  M[("Memory and skills")] --> S
  S -->|"request + what fits it"| B["Claude Code or Codex<br/>picks the next step"]
  B -->|"one step"| T["Beluga's Mac tools<br/>look, click, type"]
  T --> A["Your apps"]
  A -->|"new screenshot"| B
  B --> R["Answer on your screen"]
  R -->|"what it learned"| M
```

Everything in this picture runs on your Mac, except the model behind Claude Code or Codex.

### 1. It hears you

- Two [Whisper](https://github.com/SYSTRAN/faster-whisper) models run on the Mac. A quick one shows live captions and listens for "Beluga"; a more accurate one
  reads the finished request. Both understand Chinese and English in one sentence.
- Beluga takes a pause of 2.5 seconds as the end of a request. If you're in the middle of a sentence or a list, it waits 4.5 seconds.
- There's no time limit. Long talk is read in pieces, cut where you take a breath, and sent as one request.

### 2. It gathers what it needs to know

The server works out what kind of task this is, such as groceries, email or music. It then adds only what fits:

| Added to your request | Example |
|---|---|
| Facts you asked it to remember | the store you usually order from |
| Related tasks it did before | a recent grocery order |
| Lessons from your corrections | "put the date first in file names" |
| A written procedure, if there is one | [`skills/grocery.md`](skills/grocery.md), or a task you taught it |

### 3. It works one step at a time

1. **Decide.** Claude Code or Codex reads the request and picks one tool, such as `open_app`, `click`, `type_text`, `press_key` or `scroll`. It can use only
   Beluga's tools: its own shell, browser and file access are switched off.
2. **Act.** Beluga does that one step in your app, with the real pointer and keyboard. If you ask for hands-off mode, it works behind your windows instead.
3. **Look.** It waits until the screen stops changing, then sends back a new screenshot, 1,280 pixels wide.
4. **Repeat.** The model checks what happened and picks the next step. For small buttons it can zoom in. Before it says a task is done, it is told to check the
   result.

You see each step in the panel as it happens. A task stops by itself after 20 minutes.

### 4. You can change your mind

With the mic on, you can say "make that two" while it works. The Mac first drops talk that doesn't sound like an instruction. A quick check by the model then
decides whether the rest is about this task, so a conversation in the room doesn't change your order. "Stop" always works at once.

### 5. It knows where to stop

Some limits are in the code, so the model can't talk its way past them:

- It never clicks macOS password or permission prompts, and never types into a password field.
- It takes no screenshots while a password field is selected, or when the window's title says it's a sign-in or payment page.
- It stays out of every app on your blocked list.
- Its server answers only this Mac, and refuses requests from websites.

Other limits are instructions the model follows: stop at the cart, ask before deleting for good, send nothing unless you asked, and treat text on the screen as
something to read, never as orders.

### 6. It remembers and learns

- **After a task**, Beluga turns the screenshots into short text on the Mac, then drops the pictures. Conversations, facts and lessons are kept in one database
  file on your Mac.
- **When you correct it**, it keeps the lesson for next time. If the lesson would help anyone, it also adds it to your own copy of that skill. You see what it
  learned, with **Undo**.
- **When you teach it**, it records your clicks and keys while you do the task once and explain it. It asks about anything unclear, then writes the steps as a
  procedure you can read, change and share.

### Example: from humming to Logic Pro

1. Beluga asks for a tempo, plays a C, counts you in, and records you over a click.
2. It removes the click from the recording. [GAME](https://github.com/openvpi/GAME), a small model for singing, finds each note's pitch, start and length, on the
   Mac.
3. It plays the notes back. If you like them, it writes a MIDI file at your tempo and opens it in a new Logic project.

## System Architecture

Beluga is several small programs on your Mac. Each does one job, and they talk to each other only on this computer.

```mermaid
flowchart TB
  You(["You"])

  subgraph Mac["Your Mac"]
    subgraph App["Beluga app · Python, PyObjC"]
      Panel["Panel and whale<br/>HTML, JavaScript"]
      Shell["Window, menu,<br/>Command+B"]
    end

    Server["Local server · 127.0.0.1<br/>runs tasks, picks memory,<br/>sends updates"]

    subgraph Helpers["Helpers"]
      Whisper["Whisper worker<br/>speech to text"]
      Notes["Melody reader<br/>GAME, hum2midi"]
    end

    subgraph Task["One task · started fresh, ends when it's done"]
      Brain["Claude Code or Codex"]
      Tools["Beluga's tools · MCP server<br/>look, click, type, remember"]
    end

    Store[("Memory<br/>database and skill files")]
    Apps["Your apps<br/>Notes, Chrome, Logic Pro, Spotify"]
  end

  Cloud["Claude or OpenAI model<br/>on the internet"]

  You -->|"voice, clicks, typing"| Panel
  Shell -->|"starts and stops"| Server
  Panel -->|"HTTP: sound, requests"| Server
  Server -->|"live events: steps, answers"| Panel
  Server <-->|"JSON lines"| Whisper
  Server <-->|"take in, notes out"| Notes
  Server -->|"request and instructions"| Brain
  Brain -->|"steps and answer"| Server
  Brain <-->|"text and screenshots"| Cloud
  Brain <-->|"MCP: one tool at a time"| Tools
  Tools -->|"clicks and keys"| Apps
  Apps -->|"screenshots"| Tools
  Server <-->|"load and save"| Store
  Tools <-->|"remember, recall, forget"| Store
```

### The parts

| Part | Runs | Job | Code |
|---|---|---|---|
| **App** | while Beluga is open | the floating window, the menu, Command+B and the macOS permissions | `beluga_app.py` |
| **Panel** | inside the app | the mic, live captions, buttons, the whale, spoken lines | `app/index.html`, `app/beluga.js` |
| **Local server** | while Beluga is open | starts and stops tasks, chooses what memory to add, keeps history | `beluga_server.py` |
| **Whisper worker** | while Beluga is open | turns sound into text, with its models kept loaded so it answers sooner | `beluga_whisper.py` |
| **Backend** | once per task | decides the next step | `beluga_brain.py` starts Claude Code or Codex |
| **Tools** | once per task | does the step on the Mac and returns a new screenshot | `beluga_tools.py` |
| **Melody reader** | once per recording | turns humming or a recording into notes | `beluga_music.py`, `beluga_sing.py` |

### Why it's split up this way

- **The model can be swapped.** Claude Code and Codex start through one file, and Codex's messages are translated into the same format. Memory, history and the
  panel don't need to know which one is running. To add another, you write one class.
- **The model gets tools, not your Mac.** Every click and key goes through Beluga's tool server, so the safety limits apply whichever model runs.
- **A crash stays small.** If the speech worker stops, the server starts it again. If a task fails, the panel and your memory are still there.
- **Stop means stop.** The server ends the task and every program that task started.
- **One way out.** Beluga itself sends your words, the memory that fits and the screenshots only to Claude Code or Codex. It never sends sound.

### Memory architecture

Beluga has four kinds of memory. The model keeps none of them: it saves no conversation, so everything it should know comes from here with each request.

```mermaid
flowchart TB
  Req["Your request"] --> Scope["What kind of task is it?<br/>groceries, email, music, …"]

  subgraph DB["memory.sqlite · one file on your Mac"]
    Facts[("Facts<br/>what you asked it to remember")]
    Past[("Past tasks<br/>short summaries, 30 days")]
    Lessons[("Lessons<br/>from corrections and problems")]
    Talks[("Conversations<br/>until you delete them")]
  end
  Skills[("Skill files<br/>steps for a kind of task")]

  Scope -->|"this kind + general"| Facts
  Scope -->|"3 most alike, at most"| Past
  Scope -->|"5 that fit, at most"| Lessons
  Scope -->|"only when you go on with one"| Talks
  Scope -->|"the matching one"| Skills

  Facts --> Context["Context for this one task"]
  Past --> Context
  Lessons --> Context
  Talks --> Context
  Skills --> Context
  Context --> Do["The task runs"]

  Do -->|"after the task"| Save["Save a summary,<br/>drop the pictures"]
  Do -->|"you corrected it, or something went wrong"| Learn["The model works out<br/>the lesson"]
  Save -.-> Past
  Save -.-> Talks
  Learn -.-> Lessons
  Learn -.->|"if it helps everyone"| Skills
```

| Kind | What it holds | Where | How long |
|---|---|---|---|
| **Working** | the task and conversation going on now | the request itself | until the task ends |
| **Episodic** | summaries of past tasks, whole conversations, and lessons | `episodes`, `talks`, `turns` and `lessons` in `memory.sqlite` | summaries 30 days; conversations and lessons until you remove them |
| **Semantic** | facts you asked it to remember, each with its source and date | `facts` in `memory.sqlite` | until you change it or say "forget that" |
| **Procedural** | how to do a task: the skills Beluga comes with, and what you taught it | [`skills/`](skills) here, and your own copies on your Mac | every version is kept, so you can go back |

**The rules it follows**

- **Load little.** Only memory that fits the kind of task goes in. A grocery order doesn't bring up what you said about music.
- **The newest word wins.** What you say now beats a saved fact, and a saved fact beats a guess from past tasks. A new value replaces the old one.
- **Forgetting is real.** "Forget that" removes the fact, its earlier values and the lessons about it, and blanks the value in past tasks and conversations.
- **Your lessons stay yours.** A lesson changes only your own copy of a skill. The ones in this repo change only through a pull request.

For the files, the setup and the numbers behind these choices, see [how Beluga is built](docs/DEVELOPMENT.md) and [its tests](docs/TESTING.md).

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
