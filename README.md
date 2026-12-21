# Handsfree PC

Talk to your Windows PC and an AI agent does it. No wake word, no key to
hold, no chat window.

![The pill while listening, working, waiting for approval and speaking](docs/pill.png)

- **Works with the agent you have.** Claude Code, Codex, OpenCode, or any
  command-line agent.
- **Works offline too**, with a small model on your PC.
- **Always listening.** Talk while it works or speaks: it stops, answers, or
  changes course mid-job.
- **Your voice stays on your PC.** Speech becomes text locally with Whisper.
- **Quick.** Searches, apps, files, windows and volume take one step instead
  of a chain of screenshots and clicks.
- **Asks first.** Deleting, moving, force-quitting and power need your spoken
  yes, which the app checks itself.
- **Ignores the room.** Talk that is not meant for it gets no answer.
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
the speech model (0.5 to 1.5 GB) and the voice (354 MB). An NVIDIA GPU makes
it faster; without one it uses a smaller model on the processor.

## Use

| Do this | To |
| --- | --- |
| Just talk when it says **Listening** | Give it a job |
| Talk while it speaks | Interrupt it |
| Say "stop" | Cancel |
| Say "no wait, ..." | Change your last request |
| Say "yes" or "no" | Answer when it asks for approval |
| Say "change your voice to Emma" | Pick another voice |
| Say "close yourself" | Quit |
| Click the pill | Mute or unmute |
| Press Ctrl+Enter | Allow an action that shows **Confirm** |
| Click ✕ | Quit, too |

Try "search for jazz piano lessons", "open Calculator and work out 25 times
4", "turn it up a bit" or "close Notepad". If you use the mouse or keyboard
while it is clicking, it pauses. Say your next request to carry on.

## Choose its voice

Set `voice` in `config.toml`, or ask for one by name.

| Kind | Names | Where it runs |
| --- | --- | --- |
| Offline | Heart (default), Bella, Michael, Fenrir, George, Isabella | On your PC |
| Online | Ava, Andrew, Brian, Emma, Jenny, Aria, Michelle, Libby, Ryan, Sonia, Natasha, Emily, Molly, Neerja, Prabhat | Microsoft's free Edge voices |

Online voices sound more natural, but Microsoft receives the text of each
reply. They are unofficial and can fail, and then George steps in.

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

Hearing, the offline voices and the one-step tools need no internet. For the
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
- The one-step tools cannot run commands, delete for good or send anything.
  Web addresses must be http or https, and files must be in your own folders.
- Deleting (to the Recycle Bin), moving, renaming, force-quitting, locking,
  sleep, restart and shutdown wait for your "yes". Anyone the microphone can
  hear can say it.
- Claude Code, Codex and OpenCode are started without shell access. A custom
  agent has whatever access you give it.
- Clicking and typing go through [DeskDive](https://github.com/lymvista/DeskDive),
  which asks you before every Enter, Backspace and Delete.
- The agent is told to ask before it sends, buys or deletes. That is an
  instruction, not a lock, so keep an eye on it.

## Good to know

- Windows only.
- It needs about 1 GB of memory and hardly any processor time while it waits.
  Offline mode adds about 2 GB of graphics memory.
- Clicking inside apps is slower than the one-step tools, because the agent
  looks at the screen after each action.
- Claude Code takes new speech into the job it is doing. Other agents finish
  first, unless you say "stop" or "no wait".
- On a PC whose microphone hears its own speakers, headphones work best.
- Cut off mid-sentence? Raise `pause_seconds` in `config.toml`.
- "Close the other DeskDive window" means another copy is running. DeskDive
  allows one at a time.
- To uninstall, delete this folder and the desktop shortcut. The speech model
  is in `%USERPROFILE%\.cache\huggingface`.

## Credits

[DeskDive](https://github.com/lymvista/DeskDive) (MIT or Apache-2.0) is
downloaded by the installer, not included here. Speech recognition is
[faster-whisper](https://github.com/SYSTRAN/faster-whisper). The voices are
[Kokoro](https://github.com/thewh1teagle/kokoro-onnx) and
[edge-tts](https://github.com/rany2/edge-tts). This project is not affiliated
with any of them, or with any agent it works with.

MIT licensed.
