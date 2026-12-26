# Tests

What each test checks, and whether it takes over your screen.

Run them with Beluga's Python: `"$HOME/Library/Application Support/Beluga/venv/bin/python" tests/<name>.py`

| Test | Checks | Uses your screen |
|---|---|---|
| `brain` | the same task leaves the same record on both backends (`real`: asks both) | no |
| `commit_rule`, `share` | personal details stay out of the repo and out of shared workflows | no |
| `names`, `books` | apps and keys by the names people use; a book whose title was misheard | no |
| `dmg.sh` | the download: what's in it, and its first run in an empty home folder | no |
| `first_run.js` | the rest of the setup: permissions, sign-in, how it listens | a browser |
| `edges`, `setup.sh` | what may reach Beluga, unusual situations, crashes; the first run on a new Mac, without the network | no |
| `recording` | finding a recording by its name and writing its melody (`real` asks both backends) | no |
| `connect`, `learn` | connecting each backend; what is learned from a correction (`learn real` asks the model) | no |
| `memory`, `talks`, `workflows`, `procedures` | memory, conversations, workflows, and the right procedure for each request | no |
| `heard`, `wake`, `idiom` | what counts as an instruction; the wake word; 成语接龙 | no |
| `teaching`, `voice`, `score_demos`, `pitch`, `hum` | lessons, writing in your voice, clicks against demos, notes and pitch | no |
| `listening.js` | the panel with recorded speech: mic, Stop, Back, loading | a browser |
| `screens.js`, `sequences.js` | every screen in both languages; things done in an awkward order | a browser |
| `pet.js` | the whale you see when Beluga is minimized, and each of its looks | a browser |
| `mic.js` | the mic button: spinning, pink, off, and what it says when nothing is heard | a browser |
| `humming.js`, `story.js` | the steps of humming, from the tempo to the notes, and greetings; a book and the whale's mic | a browser |
| `manners.js`, `captions.js`, `say_buttons.js` | never cutting you off or talking over you; live captions; every button by voice | a browser |
| `brain_panel`, `menu`, `flows_panel`, `talks_panel`, `camera` | the real app on both backends | yes, waits until the Mac is idle |
| `note_live`, `hotkey`, `quit_live` | a note with a title and an interruption; Command+B; quitting in the middle of a task | yes, waits until the Mac is idle |
| `hum_aloud` | a made-up voice hums through the speakers to the real app | yes, and it makes sound |
| `mic_start` | how long the real microphone takes to start | yes, waits until the Mac is idle |
| `room_aloud` | a TV and other people talking, pause and resume, 成语接龙, the camera button | yes, and it's loud |
| `aloud` | speaks to the real app through the speakers and its microphone | yes, and it's loud |
| `live`, `hands_off`, `notes`, `skydive` | whole tasks | yes, waits until the Mac is idle |

`BELUGA_BRAIN=claude` or `codex` picks the backend for the tests that ask a model. Some live tests need the empty file
`~/Library/Application Support/Beluga/test-mode`; delete it afterwards. Results about your own accounts stay in that folder.
