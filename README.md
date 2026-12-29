# Beluga

An open source, voice controlled desktop pet that can see your screen, remember your preferences, and use your computer for you. It's a little whale for the Mac,
and it understands English and Chinese.

<p align="center"><img src="docs/images/beluga-panel.jpg" width="640" alt="Beluga's panel: a small white whale above the question What can I do for you, with buttons for tasks and a round mic button"></p>

<p align="center"><a href="https://youtu.be/-ah1wylIABk"><b>▶ Watch the demo (11 min)</b></a>: Beluga clears out an inbox, fills a grocery cart, and turns a hummed melody into notes in Logic Pro.</p>

## The Problem

**You can ask for almost anything out loud, but on a computer you still have to do the clicking yourself.**

**Problem 1: Small tasks keep pulling you from app to app.** A [study of 137 office workers](https://www.physicianleaders.org/articles/how-much-time-and-energy-do-we-waste-toggling-between-applications)
at three large companies found that they switched between apps and websites about 1,200 times a day. Finding their place again took almost four hours a week. It
happens at home too: a parent who is cooking stops to turn a text message into a grocery order, and a songwriter loses a melody while setting up a project in
Logic Pro.

**Problem 2: Voice assistants can hear you, but they rarely do the work.** In [YouGov's 2025 data](https://yougov.com/en-us/articles/52780-americans-use-digital-assistants-mainly-for-weather-music-and-timers),
Americans used them mostly for the weather (59%) and music (51%). Only 14% used them for shopping, and 9% to start actions in other apps and services. Even the
newer Siri in macOS 27 can act in an app [only as far as that app's developer supports it](https://www.macstories.net/stories/macos-27-the-macstories-review/6/).

**Problem 3: They cut you off while you're still thinking.** "Every time I pause for a second, it interrupts," one person wrote about ChatGPT's voice mode. At
least 16 people describe the same thing [in that one thread](https://community.openai.com/t/feature-request-advanced-voice-mode-keeps-interrupting-me/962909).
It isn't new: in a [2018 usability study](https://www.nngroup.com/articles/intelligent-assistant-usability/) of Alexa, Google Assistant and Siri, the assistants
often took a pause for the end of the request, and people had to plan the whole sentence before they spoke.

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

### 1. It hears you

- Two [Whisper](https://github.com/SYSTRAN/faster-whisper) models run on the Mac. A quick one shows live captions and listens for "Beluga"; a more accurate one
  reads the finished request. You can mix Chinese and English in one sentence.
- A short pause ends your request. If you're in the middle of a sentence or a list, Beluga waits longer.
- There's no time limit. Long talk is read in pieces, cut where you take a breath, and sent as one request.

### 2. It gathers what it needs to know

Beluga works out what kind of task this is, such as groceries, email or music. It then adds only what fits:

| Added to your request | Example |
|---|---|
| Facts you asked it to remember | the store you usually order from |
| Related tasks it did before | a recent grocery order |
| Lessons from your corrections | "put the date first in file names" |
| A written procedure, if there is one | [`skills/grocery.md`](skills/grocery.md), or a task you taught it |

### 3. It works one step at a time

1. **Decide.** Claude Code (`claude -p`) or Codex (`codex exec`) reads the request and picks one action, such as opening an app, clicking, typing or scrolling. It can use only
   Beluga's tools, and has no other access to your Mac.
2. **Act.** Beluga does that one step in your app, with the real pointer and keyboard. If you ask for hands-off mode, it works behind your windows instead.
3. **Look.** It waits until the screen stops changing, then sends back a new screenshot.
4. **Repeat.** The model checks what happened and picks the next step. For small buttons it can zoom in. Before it says a task is done, it is told to check the
   result.

You see each step in the panel as it happens.

### 4. You can change your mind

With the mic on, you can say "make that two" while it works. The Mac first drops talk that doesn't sound like an instruction. A quick check by the model then
decides whether the rest is about this task, so a conversation in the room doesn't change your order. "Stop" always works at once.

### 5. It knows where to stop

Some limits are in the code, so the model can't talk its way past them:

- It never clicks macOS password or permission prompts, and never types into a password field.
- It takes no screenshots while a password field is selected, or when it recognizes a sign-in or payment page.
- It stays out of every app on your blocked list.
- It takes requests only from your Mac, never from a website.

Other limits are instructions the model follows: stop at the cart, ask before deleting for good, send nothing unless you asked, and treat text on the screen as
something to read, never as orders.

### 6. It remembers and learns

- **After a task**, Beluga turns the screenshots into short text on the Mac, then drops the pictures. Conversations, facts and lessons stay on your
  Mac.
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

Beluga is made of a few parts, each with one job. All of them run on your Mac, except the Claude or OpenAI model.

```mermaid
flowchart TB
  You(["You"])
  Cloud["Claude or OpenAI model<br/>on the internet"]

  subgraph Mac["Your Mac"]
    Panel["Panel and whale<br/>what you see and talk to"]
    Core["Beluga's core<br/>runs tasks, picks memory"]
    Speech["Speech recognition<br/>Whisper"]
    Melody["Melody reader<br/>humming to notes"]
    Brain["claude -p or codex exec<br/>decides the next step"]
    Tools["Beluga's tools<br/>look, click, type"]
    Store[("Memory<br/>and skills")]
    Apps["Your apps<br/>Notes, Chrome, Logic Pro, Spotify"]
  end

  You -->|"voice, clicks, typing"| Panel
  Panel -->|"what you said"| Core
  Core -->|"steps and answers"| Panel
  Core <-->|"sound in, words out"| Speech
  Core <-->|"humming in, notes out"| Melody
  Core <-->|"load and save"| Store
  Core -->|"request and memory"| Brain
  Brain -->|"steps and answer"| Core
  Cloud <-->|"text and screenshots"| Brain
  Brain -->|"one step at a time"| Tools
  Tools -->|"new screenshot"| Brain
  Tools <-->|"clicks and keys"| Apps
```

### The parts

| Part | Job |
|---|---|
| **Panel and whale** | the mic, live captions, buttons, and each step as it happens |
| **Beluga's core** | starts and stops tasks, chooses what memory to add, keeps your history |
| **Speech recognition** | turns what you say into text |
| **Claude Code or Codex** | decides the next step, running in the background as `claude -p` or `codex exec` |
| **Beluga's tools** | does that step in your apps, and shows the model the result |
| **Melody reader** | turns humming or a recording into notes |
| **Memory and skills** | what Beluga knows about you, and how it does each kind of task |

### What runs the model

Beluga doesn't call a model API. It runs the coding agent you already have in **headless mode**, which means without its own window, and on your own plan:

| You choose | Beluga runs | Good to know |
|---|---|---|
| **Claude Code** | `claude -p` | print mode: takes one request, works through it, and exits |
| **Codex** | `codex exec` | Codex's version of the same thing |

Each task starts a fresh run. Beluga gives it the request, the memory that fits, and Beluga's own tools through [MCP](https://modelcontextprotocol.io). The agent's
usual tools are switched off, and it saves no session, so the only memory is Beluga's. Each step streams back as it happens, which is how the panel can show it.

### Why it's split up this way

- **The model can be swapped.** Beluga works the same with Claude Code and Codex, and your memory stays with Beluga when you switch.
- **The model gets tools, not your Mac.** Every click and key goes through Beluga's tools, so the safety limits apply whichever model runs.
- **A problem stays small.** If speech recognition stops, Beluga starts it again. If a task fails, the panel and your memory are still there.
- **Stop means stop.** It ends the task and everything the task started.
- **One way out.** Beluga itself sends your words, the memory that fits and the screenshots only to Claude Code or Codex. It never sends sound.

### Memory architecture

Beluga has four kinds of memory. The model keeps none of them: it saves no conversation, so everything it should know comes from here with each request.

```mermaid
flowchart TB
  Req["Your request"]

  Req --> E[("<b>EPISODIC</b><br/>what happened:<br/>past tasks,<br/>conversations,<br/>lessons")]
  Req --> S[("<b>SEMANTIC</b><br/>about you:<br/>facts you asked it<br/>to remember")]
  Req --> P[("<b>PROCEDURAL</b><br/>how to do things:<br/>skills, and tasks<br/>you taught it")]

  E -->|"what fits"| W["<b>WORKING</b><br/>right now: this request and conversation,<br/>plus what fits from the other three"]
  S -->|"what fits"| W
  P -->|"what fits"| W

  W --> Do["The task runs"]
  Do --> Save["<b>Saved for next time</b><br/>Episodic: after each task<br/>Semantic: when you say “remember”<br/>Procedural: when you teach or correct it"]
```

| Kind | What it holds | How long |
|---|---|---|
| **Working** | the task and conversation going on now | until the task ends |
| **Episodic** | summaries of past tasks, whole conversations, and lessons | summaries 30 days; conversations and lessons until you remove them |
| **Semantic** | facts you asked it to remember, each with its source and date | until you change it or say "forget that" |
| **Procedural** | how to do a task: the [skills](skills) Beluga comes with, and what you taught it | every version is kept, so you can go back |

**The rules it follows**

- **Load little.** Only memory that fits the kind of task goes in. A grocery order doesn't bring up what you said about music.
- **The newest word wins.** What you say now beats a saved fact, and a saved fact beats a guess from past tasks. A new value replaces the old one.
- **Forgetting is real.** "Forget that" removes the fact, its earlier values and the lessons about it, and blanks the value in past tasks and conversations.
- **Your lessons stay yours.** A lesson changes only your own copy of a skill. The ones in this repo change only through a pull request.

For the technical details, see [how Beluga is built](docs/DEVELOPMENT.md) and [its tests](docs/TESTING.md).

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

- [Claude Code](https://claude.com/claude-code) (`claude -p`) and [Codex](https://openai.com/codex/) (`codex exec`), both in headless mode: deciding what to do
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper): speech recognition on the Mac
- [GAME](https://github.com/openvpi/GAME) and [hum2midi](https://github.com/susiefan/hum2midi): hummed melodies to notes
- [CosyVoice](https://github.com/FunAudioLLM/CosyVoice): made Beluga's voice
- Python, PyObjC, Objective-C and plain JavaScript

## License

[MIT](LICENSE). The GAME humming model is a separate download and **not for commercial use**. Everything Beluga includes or downloads is in
[CREDITS.md](CREDITS.md).

---

Built by [Susie Fan](https://github.com/susiefan) · Alya in Tech
