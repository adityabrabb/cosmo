# Handsfree PC

Talk to your Windows PC and an AI agent does it. No wake word, no key to
hold, no chat window.

![Bloo Dango, the small ice dragon in the corner of the screen, in each state](docs/bloo.png)

- **Works with the agent you have.** Claude Code, Codex, OpenCode, or any
  command-line agent.
- **Works offline too**, with a small model on your PC.
- **Always listening.** Talk while it works or speaks: it stops, answers, or
  changes course mid-job.
- **Its ears and voice run on your PC.** No speech service, nothing to hang.
- **Quick.** Searches, apps, files, windows and volume take one step instead
  of a chain of screenshots and clicks.
- **Asks first.** Deleting, moving, force-quitting and power need your spoken
  yes, which the app checks itself.
- **Sends what you dictate.** "Tell Rohan I'm late" goes out without a second
  question, but only in your own words. Anything else needs your yes.
- **Ignores the room.** Talk that is not meant for it gets no answer. Say "I'm
  not talking to you" and it waits for its name; until then nothing you say
  is sent or logged. Change the name in `config.toml`.
- **No extra API key.** It uses the agent's own sign-in and limits.

## Install

You need Windows 10 or 11, 64-bit Python 3.11 or newer, and one agent that is
already signed in, or [Ollama](https://ollama.com) for offline use.

```powershell
git clone https://github.com/adityabrabb/handsfree-pc
cd handsfree-pc
powershell -ExecutionPolicy Bypass -File install.ps1
```

Or paste this into your agent:

> Clone https://github.com/adityabrabb/handsfree-pc, read AGENTS.md and set
> it up for me.

Then double-click **Handsfree PC** on the desktop. The first start downloads
the speech model (0.5 to 1.5 GB) and the voice (63 MB). An NVIDIA GPU makes
it faster; without one it uses a smaller model on the processor.

## Use

| Do this | To |
| --- | --- |
| Just talk when it says **Listening** | Give it a job |
| Talk while it speaks | Interrupt it |
| Say "stop" | Cancel |
| Say "no wait, ..." | Change your last request |
| Say "yes" or "no" | Answer when it asks for approval |
| Say "change your voice to Joe" | Pick another voice |
| Say "I'm not talking to you" | Make it wait quietly |
| Say its name, "Cosmo" | Call it back |
| Say "close yourself" | Quit |
| Click the little dragon | Mute or unmute |
| Point at him | See what he is doing, which AI answers and how fast |
| Drag him | Move him |
| Click the X in his bubble | Quit |
| Press Ctrl+Enter | Allow an action that shows **Confirm** |

Try "search for jazz piano lessons", "open Calculator and work out 25 times
4", "turn it up a bit" or "close Notepad". If you use the mouse or keyboard
while it is clicking, it pauses. Say your next request to carry on.

## Choose its voice

Set `voice` in `config.toml`, or ask for one by name.

Amy (default), Kristin, Joe and Norman are American. Alba, Cori and Alan are
British. All of them run on your PC. Each is a 63 MB download the first time.

## Choose your agent

It uses the first one it finds. To pick, copy `config.example.toml` to
`config.toml` and set `agent`.

| Agent | `agent =` | How it runs | Tested |
| --- | --- | --- | --- |
| Claude Code | `"claude"` | Stays open, so it is the fastest | By voice |
| Codex | `"codex"` | Starts for each request, which adds seconds | Partly: it misjudged some vague requests |
| OpenCode | `"opencode"` | Starts for each request | Questions and tools, with a local model |
| Offline | `"local"` | A small model in Ollama | By voice, with the internet blocked |
| Anything else | `"custom"` | Any command that takes a prompt and prints a reply | Passing prompts and replies |

### Offline

Hearing, speaking and the one-step tools need no internet. For the
thinking part, install Ollama and one small model that can use tools:

```powershell
ollama pull qwen3.5:2b    # 2.7 GB
```

If there is no internet when Handsfree PC starts, Claude Code and Codex are
replaced by this model. It uses the smallest suitable one; set `local_model`
to choose. Start Handsfree PC once online first, so that it can download the
speech model and the voice.

It was tested with `huihui_ai/qwen3.5-abliterated:2b`, a 1.9 GB variant, on a
4 GB graphics card: about 2 seconds for most commands. A small model handles
simple commands, not long jobs. It cannot click, type or see the screen, and it
makes more mistakes. It still cannot delete, move, force quit or shut down
without your spoken yes.

### Any other agent

For a custom agent, set `custom_command` and connect the tools as below.

## Only want the tools?

`handsfree/quick_tools.py` is an MCP server that needs only Python. It gives
any agent 15 tools for web pages, apps, files, windows, volume, brightness,
settings and PC status. Tools that need a spoken yes come only with the voice
app.

```powershell
python handsfree/connect.py claude   # or codex, or vscode
python handsfree/connect.py json     # prints the setting for any other client
```

## Safety and privacy

**An open microphone controls your PC while this runs.** Mute or close it
when you are not using it.

- Your words, and screenshots when it has to look, go to your agent's
  provider. That includes room talk it then ignores. Audio is not sent, and
  the offline agent sends nothing.
- The last session's transcript is kept in `.runtime/last_run.log` until the
  next start.
- The one-step tools cannot run commands or delete for good.
  Web addresses must be http or https, and files must be in your own folders.
- Deleting (to the Recycle Bin), moving, renaming, force-quitting, locking,
  sleep, restart and shutdown wait for your "yes". Anyone the microphone can
  hear can say it.
- Claude Code, Codex and OpenCode are started without shell access. A custom
  agent has whatever access you give it.
- Clicking and typing go through [DeskDive](https://github.com/lymvista/DeskDive),
  which asks you before every Enter, Backspace and Delete.
- Messages: the app presses Enter by itself only if the text is in a message
  box and matches what the microphone just heard. It asks first if the words
  differ, if the window looks like a payment page, or if you tell another
  agent to delete, buy, install or publish. It never types into a command
  line. It cannot check that the right chat is open; the agent does that.
- The agent is told to ask before it posts, buys or deletes. That is an
  instruction, not a lock, so keep an eye on it.

## Good to know

- Windows only.
- It needs about 1 GB of memory and hardly any processor time while it waits.
  Offline mode adds about 2 GB of graphics memory.
- Clicking inside apps is slower than the one-step tools, because the agent
  looks at the screen after each action.
- Claude Code takes new speech into the job it is doing. Other agents finish
  first, unless you say "stop" or "no wait".
- Its voice gets no louder than 70% volume would make it, because louder
  speakers leak into the microphone. If it still interrupts itself, raise
  `echo_threshold` in `config.toml`, or use headphones.
- Cut off mid-sentence? Raise `pause_seconds` in `config.toml`.
- Answers background noise? Lower `max_doubt`. Misses you? Raise it. What it
  dropped is in `.runtime/last_run.log`.
- "Close the other DeskDive window" means another copy is running. DeskDive
  allows one at a time.
- To uninstall, delete this folder and the desktop shortcut. The speech model
  is in `%USERPROFILE%\.cache\huggingface`.

## Credits

[DeskDive](https://github.com/lymvista/DeskDive) (MIT or Apache-2.0) is
downloaded by the installer, not included here. Speech recognition is
[faster-whisper](https://github.com/SYSTRAN/faster-whisper). The voices are
[Piper](https://github.com/OHF-Voice/piper1-gpl) (GPL-3.0), installed
separately by pip. This project is not affiliated with any of them, or with any
agent it works with.

MIT licensed.
