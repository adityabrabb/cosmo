# Instructions for AI agents

Cosmo is a Windows voice front end for AI agents, plus an MCP server
with one-step PC tools.

## Setting it up for a user

1. Check that this is Windows with 64-bit Python 3.11 or newer.
2. Tell the user what will be downloaded: Python packages, DeskDive (6 MB),
   on first start the speech model (0.5 to 1.5 GB) and the voice (63 MB),
   and, with an NVIDIA GPU, about 1 GB of libraries. `-NoGpu` skips those.
3. Run `powershell -ExecutionPolicy Bypass -File install.ps1`.
4. Ask which agent should answer. If it is not the first one found, copy
   `config.example.toml` to `config.toml` and set `agent`.
5. Run `python tests/test_tools.py`.
6. Tell the user to double-click **Cosmo** on the desktop. Do not
   start it for them: it turns the microphone on.

To give yourself the PC tools without the voice app, run
`python handsfree/connect.py` with `claude`, `codex` or `vscode`. For any
other MCP client, use `json` and add the printed setting to its MCP config.
Change a user's config only if they asked for it.

## Working on the code

- `app.py` connects the microphone, agent, voice and pill.
- `pill.py` shows Bloo Dango through `layered.py`. His drawings are in
  `design/bloo.html`; run `design/bake.py` after changing one.
- `agent_base.py` holds what all agents share. `agent_claude.py` keeps one
  process open; `agent_command.py` runs one process per request;
  `agent_local.py` talks to Ollama and runs the tools itself.
- `quick_tools.py` is the MCP server, with `pc_files.py` and
  `pc_system.py`. They use only the standard library.
- `approval.py` carries a question from a tool to the user and back.
- `speech.py` hears; `voice.py` speaks.
- `lean.py` keeps memory and processor use low.
- `constants.py` holds every setting and the agent's rules.
- To add an agent, subclass `CommandAgent`, provide `command` and `read`,
  and add it to `AGENTS` in `agents.py`.
- 3-space indent, lines under 80 characters, a purpose line on every
  function.

Keep these safety properties:

- No tool may run commands, start programs by path or delete for good.
- Only `pc_send.py` presses Enter: in a message box, for words the user said
  (`was_said`) or after a yes. Never in a command line.
- A tool that is hard to undo calls `require_yes` and belongs in `APP_TOOLS`.
  Its question must come from the real arguments, never from the agent.
- Speech never passes through `cmd.exe` or a shell. See `program()`.
- DeskDive's Confirm prompt stays with the user. Do not approve it in code.
- Only one DeskDive process can run at a time, so do not register it in
  other agents.
