![Cosmo: say it, and your PC does it. "Close everything except my browser!"](docs/cover.png)

# Cosmo

**Say it, and your PC does it.** Cosmo is a small ice dragon who sits
in the corner of your screen, listens, and gets things done with the AI you
already use. No wake word, no key to hold, no chat window.

> "Open my downloads and close everything else."
> "Search for jazz piano lessons."
> "Tell Rohan I'm late."
> "No wait, make that twenty minutes."

- **Works with your AI.** Claude Code, Codex, OpenCode or any other
  command-line agent, on its own sign-in. Say "run on Codex" to switch.
- **Works offline too**, with a small model on your PC.
- **You can interrupt.** Talk while he works or speaks: he stops, answers or
  changes course, then picks up where he was. A "yeah" does not stop him.
- **You can just chat.** Say his name to begin; half a minute of quiet ends it.
- **Asks first.** Deleting, moving, force-quitting and power need your spoken
  yes, and the app itself checks it.
- **Knows when you mean him.** Room talk gets no answer. Say "I'm not talking
  to you" and he waits for his name; until then nothing you say is sent or
  logged.
- **Light.** He hears and speaks on your PC, and takes about 350 MB of memory in
  use, with Claude Code and his tools included.

## Install

You need one AI agent that is already signed in, or
[Ollama](https://ollama.com) for offline use, and Python 3.11 or newer.

| System | State |
| --- | --- |
| Windows 10 and 11, 64-bit | Finished |
| Linux with X11 | Beta, tested on Ubuntu 24.04 |
| Linux with Wayland: GNOME 45 or newer, KDE Plasma 5.27 or newer | Beta, tested on GNOME 46 and 51, Plasma 5.27 and 6.8 |
| Linux with Sway or Hyprland | Beta, tested on Sway 1.9 and 1.12 and Hyprland 0.57 |
| Linux with another Wayland desktop | He hears, speaks and opens apps, files and web pages, but cannot see or use windows |
| Mac with an Apple chip, macOS 14 or newer | Beta |

### Windows

Get Python from [python.org](https://www.python.org/downloads/windows/) and
tick "Add python.exe to PATH".

```powershell
git clone https://github.com/adityabrabb/cosmo
cd cosmo
powershell -ExecutionPolicy Bypass -File install.ps1
```

Then double-click **Cosmo** on the desktop.

### Linux and Mac

```bash
git clone https://github.com/adityabrabb/cosmo
cd cosmo
bash install.sh
```

It tells you if a system package is missing. Then start **Cosmo** from your
apps; on a Mac he is in the Applications folder in your home folder.

A Mac asks for the microphone at the first start. Also turn on Cosmo in System
Settings, Privacy & Security, under **Accessibility**, so that he can click
and type, and under **Screen Recording** for screenshots.

GNOME and KDE on Wayland ask you once whether Cosmo may type and click,
and once whether he may take screenshots. In GNOME, turn on "Allow Remote
Interaction" there. The installer also adds a small GNOME extension, because
GNOME lets nothing else see and move windows: sign out and in again once after
installing. It cannot type, click or read what is in a window.

### Any system

Paste this into your agent:

> Clone https://github.com/adityabrabb/cosmo, read AGENTS.md and set it up
> for me.

The first start downloads the speech model (0.5 to 1.5 GB) and the voice
(63 MB); his bubble shows how far it is. An NVIDIA GPU makes him faster, and
adds 1.3 GB to the install. Without one he uses a smaller model on the
processor.

**Updating:** close Cosmo, then run `git pull` and the installer again. From
version 1.0 this is needed, because the program folder is now called `cosmo`;
if you added the `pc` tools to another agent, remove `pc` there and run
`connect.py` again.

## Use

Just talk. These are worth knowing:

| Say | To |
| --- | --- |
| "Stop" | Cancel |
| "No wait, ..." | Change your last request |
| "Yes" or "no" | Answer when he asks |
| "I'm not talking to you" | Make him wait quietly |
| "Cosmo" | Call him back |
| "Run on Codex" | Change which AI answers |
| "Switch to Haiku 5.5" | Change the Claude model |
| "Where is the save button?" | See a soft ring around it |
| "Change your voice to Joe" | Change how he sounds |
| "Close yourself" | Quit |

| With the mouse | To |
| --- | --- |
| Point at him | See what he is doing, which AI answers and how fast |
| Click him | Mute or unmute |
| Right-click him | Choose the AI |
| Drag him | Move him |
| Click the X in his bubble | Quit |

![Cosmo's dragon in the corner of the screen, in each state](docs/bloo.png)

He asks aloud before anything risky, and a spoken yes is enough. If you use
the mouse or keyboard while he is clicking, he pauses; say your next request
to carry on.

## Choose his AI

He starts with the first one he finds. Say "run on Claude", "run on Codex",
"run on OpenCode" or "run offline", or right-click him. He keeps your choice
for next time, and stays on the old AI if the new one does not start. Except
for the offline model, the new AI is told what you just talked about.

| AI | `agent =` | Speed | Tested |
| --- | --- | --- | --- |
| Claude Code | `"claude"` | Fastest, because it stays open | By voice |
| Codex | `"codex"` | Some seconds more per request | By voice |
| OpenCode | `"opencode"` | Some seconds more per request | Questions and tools, with a local model |
| Offline | `"local"` | About 2 seconds on a 4 GB graphics card | By voice, with the internet blocked |
| Anything else | `"custom"` | Depends on the agent | Passing prompts and replies |

### Offline

Install Ollama and one small model that can use tools:

```bash
ollama pull qwen3.5:2b    # 2.7 GB
```

If there is no internet when Cosmo starts, this model replaces Claude Code
and Codex. Start him once online first, so that he can download the speech
model and the voice.

A small model handles simple commands, not long jobs, and makes more mistakes.
It cannot click, type or see the screen. It still cannot delete, move, force
quit or shut down without your spoken yes. It was tested with
`huihui_ai/qwen3.5-abliterated:2b`, a 1.9 GB variant.

### Claude's models

Say "switch to Haiku", "Sonnet", "Opus" or "Fable" for the newest one, or name
a version, as in "switch to Haiku 4.5". It takes effect at once and the
conversation goes on. If a model needs paid credits, he says so and goes back.

## Settings

Copy `config.example.toml` to `config.toml`. Every line is explained there,
and all are optional: the AI and its model, a custom agent, his name, voice
and speed, the browser and how sensitive the microphone is.

Voices: Amy (default), Kristin, Joe and Norman are American; Alba, Cori and
Alan are British. Each is a 63 MB download the first time.

| If he | Then |
| --- | --- |
| Cuts you off mid-sentence | Raise `pause_seconds` |
| Answers background noise | Lower `max_doubt` |
| Misses what you say | Raise `max_doubt`; `.runtime/last_run.log` shows what he dropped |
| Interrupts himself | Raise `echo_threshold`, or use headphones |
| Says "Close the other DeskDive window" | Close DeskDive; only one can run |
| Shows "I hear nothing" | Allow the microphone. Windows: Settings, Privacy & security, Microphone, "Let desktop apps access your microphone". Mac: System Settings, Privacy & Security, Microphone |
| Says that GNOME does not run his extension | Sign out and in again once. If that does not help, run `install.sh` again and look for "Cosmo's windows" in GNOME's Extensions app |
| Says Claude Code is not signed in | Open a terminal, type `claude`, sign in, then ask again |
| Does not start, or anything else | Look at the end of `.runtime/last_run.log`, or [open an issue](https://github.com/adityabrabb/cosmo/issues) |

## Only want the tools?

`cosmo/quick_tools.py` is an MCP server that needs only Python. It gives
any agent 15 tools for web pages, apps, files, windows, volume, brightness,
settings and PC status. Tools that need a spoken yes come only with Cosmo.

```bash
python cosmo/connect.py claude   # or codex, or vscode
python cosmo/connect.py json     # prints the setting for any other client
```

The first command adds a server called `pc` to that agent's own settings; to
undo it, remove `pc` there.

## Safety and privacy

**An open microphone controls your PC while this runs.** Mute or close it
when you are not using it.

- With each request, the titles of your open windows and terminal tabs go to
  your agent's provider too, but not to the offline model.
- Your words, and screenshots when it has to look, go to your agent's
  provider. That includes room talk it then ignores. Audio is not sent, and
  the offline agent sends nothing.
- The last session's transcript is kept in `.runtime/last_run.log` until the
  next start.
- The one-step tools cannot run commands or delete for good.
  Web addresses must be http or https, and files must be in your own folders.
- Deleting (to the Recycle Bin or Trash), moving, renaming, force-quitting, locking,
  sleep, restart and shutdown wait for your "yes". Anyone the microphone can
  hear can say it.
- Claude Code, Codex and OpenCode are started without shell access. A custom
  agent has whatever access you give it.
- Inside windows he clicks and types by the names of buttons and boxes, the
  way screen readers do. Buttons such as Delete, Buy, Send, Install or Allow
  wait for your "yes", as does replacing text you wrote. This goes by the
  button's name, so a misleading or unusual name can slip through. He never
  types passwords this way, into a command line or into the Run box. He
  presses Enter by himself only in search boxes and to send messages, as
  described below; any other Enter, Backspace or Delete waits for your "yes".
- Closing a window needs no yes. Most programs ask about unsaved work
  themselves, but a browser closes all its tabs.
- On Wayland he clicks what has no name by its place on the screen. He shows
  the place with a ring and waits for your "yes" first.
- Everything else goes through [DeskDive](https://github.com/lymvista/DeskDive).
  It holds back every Enter, Backspace and Delete, and Cosmo then drops that
  step. He never asks you to press a key; a spoken yes is the only approval.
- Messages: the app presses Enter by itself only if the text is in a message
  box and matches what the microphone just heard. It asks first if the words
  differ, if the window looks like a payment page, or if you tell another
  agent to delete, buy, install or publish. It never types into a command
  line. It cannot check that the right chat is open; the agent does that.
- The agent is told to ask before it posts, buys or deletes. That is an
  instruction, not a lock, so keep an eye on it.

## Good to know

- In GNOME and KDE on Wayland, letters that are not on a US keyboard, as in
  Hindi, are pasted: they are on the clipboard for a second and a half, and
  then what you had copied is back. On KDE only copied text comes back, not a
  copied picture.
- On Plasma 5.27 with Wayland, KDE's own programs do not tell him the names of
  their buttons, so there he looks at the screen instead, which is slower.
- NVIDIA speed-up is for Windows and 64-bit Intel or AMD Linux.
- He speaks English, and "stop", "yes", "no" and the other phrases above work
  in English only, whatever `language` you set.
- Clicking by name takes about a quarter of a second, plus the AI's thinking.
  Where buttons have no names, as in games and some drawing apps, he needs a
  screenshot for each action, which is slower.
- Claude Code takes new speech into the job it is doing. Other agents finish
  first, unless you say "stop" or "no wait". While they work in a noisy room,
  say his name, or he takes your words for part of the noise.
- His voice gets no louder than 70% volume would make it, because louder
  speakers leak into the microphone.
- The speech model needs about 1 GB of graphics memory, the offline AI about
  2 GB more.
- To uninstall, delete this folder and the shortcut: on the desktop on Windows,
  `~/.local/share/applications/cosmo.desktop` on Linux, and
  `~/Applications/Cosmo.app` on a Mac. In GNOME also remove "Cosmo's windows"
  in the Extensions app. The speech model is in
  `.cache/huggingface` in your home folder.

## Credits

[DeskDive](https://github.com/lymvista/DeskDive) (MIT or Apache-2.0) is
downloaded by the installer, not included here. Speech recognition is
[faster-whisper](https://github.com/SYSTRAN/faster-whisper). The voices are
made with [Piper](https://github.com/OHF-Voice/piper1-gpl) (GPL-3.0),
installed separately by pip, and
[its voice models](https://huggingface.co/rhasspy/piper-voices), downloaded on
first use. This project is not affiliated with any of them, or with any
agent it works with.

MIT licensed.
