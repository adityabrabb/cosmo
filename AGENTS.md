# Instructions for AI agents

Cosmo is a voice front end for AI agents on Windows, Linux and Mac, plus an MCP server
with one-step PC tools.

## Setting it up for a user

1. Check that this is Windows, Linux, or a Mac with an Apple chip, with
   64-bit Python 3.11 or newer.
2. Tell the user what will be downloaded: Python packages, DeskDive (6 MB),
   on first start the speech model (0.5 to 1.5 GB) and the voice (63 MB),
   and, with an NVIDIA GPU, about 1.3 GB of libraries. `-NoGpu` (Linux:
   `--no-gpu`) skips those.
3. Run `powershell -ExecutionPolicy Bypass -File install.ps1`, or on Linux
   and Mac `bash install.sh`. If it names missing system packages, ask the
   user to install them.
4. Ask which agent should answer. If it is not the first one found, copy
   `config.example.toml` to `config.toml` and set `agent`.
5. Run `tests/test_tools.py` with the Python in `.venv`. It opens and
   closes Calculator.
6. Tell the user to double-click **Cosmo** on the desktop, or to start it
   from their apps on Linux and Mac. On a Mac they must also turn it on
   under Accessibility in Privacy & Security. In GNOME on Wayland they must
   sign out and in again once, for the extension that the installer adds. Do not
   start it for them: it turns the microphone on.

To give yourself the PC tools without the voice app, run
`python cosmo/connect.py` with `claude`, `codex` or `vscode`. For any
other MCP client, use `json` and add the printed setting to its MCP config.
Change a user's config only if they asked for it.

## Working on the code

- `app.py` connects the microphone, agent, voice and pill.
- `on_windows/`, `on_linux/` and `on_mac/` hold the same modules with the
  same functions; `here.py` lists them and picks the folder. A safety rule
  never goes in there, only what a system needs to be told. `unix.py` is
  what Linux and the Mac share, and `own_voice.py` takes his own voice out of
  the microphone on both. Windows does that itself.
- On Linux, `desktop.py` asks `xorg.py`, `gnome.py` (with the extension in
  `gnome_extension/`) or `kde.py` about windows. `portal.py` types and clicks
  for these two, and `bus.py` is D-Bus. `sway.py` and `hyprland.py` know
  their windows, `wlroots.py` types and clicks there, and `wayland.py` is the
  Wayland protocol. `eyes.py` looks at the screen on any Wayland desktop.
- `pill.py` shows Bloo Dango through `picture.py`. His drawings are in
  `design/bloo.html`; run `design/bake.py` after changing one.
- `agent_base.py` holds what all agents share. `agent_claude.py` keeps one
  process open; `agent_command.py` runs one process per request;
  `agent_local.py` talks to Ollama and runs the tools itself.
- `quick_tools.py` is the MCP server. Its tools are in `pc_files.py`,
  `pc_system.py`, `pc_send.py` (messages) and `pc_ui.py` (reading, clicking
  and typing by name, through `controls.py`, which also reads the box in
  use). All use only the standard library, and PyObjC on a Mac. `connect.py` adds the server to
  other agents.
- `desk.py` does plain commands without the agent, and tells it which
  windows and tabs are open.
- `mark.py` draws the ring around a button.
- `settings.py` reads and checks `config.toml`; a new setting goes there, in
  `constants.py` and in `config.example.toml`.
- `approval.py` carries a question from a tool to the user and back.
- `speech.py` hears; `voice.py` speaks; `echo.py` hears the user over it.
- `lean.py` keeps memory and processor use low.
- `constants.py` holds every setting and the agent's rules.
- To add an agent, subclass `CommandAgent`, provide `command` and `read`,
  and add it to `AGENTS` and `PROGRAMS` in `agents.py` and to `AGENT_NAMES`
  in `constants.py`.
- `tests/test_ui.py`, `test_send.py --windows` and `test_tools.py` check a
  system against real windows. GitHub runs them on Linux with X11 and on a
  Mac. `test_echo.py` checks that he does not hear himself, and
  `test_whole.py` holds a spoken conversation through a pretend sound card.
- 3-space indent, lines under 80 characters, a purpose line on every
  function.

Keep these safety properties:

- No tool may run commands, start programs by path or delete for good.
- Only three places press Enter: `send_message` in a message box, for words
  the user said (`was_said`) or after a yes; `press_key`, always after a yes;
  and `type_into` in a search box. Never in a command line.
- Never ask for a key press as approval. DeskDive's own question (Ctrl+Enter)
  is dropped by restarting it; the pc tools ask for a spoken yes instead.
- A tool that is hard to undo calls `require_yes` and belongs in `APP_TOOLS`.
  Its question must come from the real arguments, never from the agent.
- Every tool ends with its hints (`LOOKS`, `ACTS`, `SETS`, `LOSES`, ...),
  which other agents use to decide what to ask. If in doubt, choose `LOSES`.
- Speech never passes through `cmd.exe` or a shell. See `program()`.
- Never approve DeskDive's Confirm prompt in code, nor a desktop's own
  question whether Cosmo may type, click or see the screen.
- The GNOME extension must never type, click, or tell what is in a window or
  on the clipboard: any program of the user can call it.
- `click_spot` needs a yes unless the place has a name that `risk` allows.
- Only one DeskDive process can run at a time, so do not register it in
  other agents.
