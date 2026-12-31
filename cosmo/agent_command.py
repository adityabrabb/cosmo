"""Purpose: use agents that run once per request and then exit."""
import json
import os
import subprocess
import threading

import constants as C
from agent_base import (BaseAgent, end_tree, mcp_servers, program,
                        wait_for_deskdive_exit)
from speech import after_name

STOPPED = "Okay, stopped."
# ----- No shell, no second way to control the PC, no slow extras
CODEX_OFF = ("shell_tool", "unified_exec", "shell_snapshot", "computer_use",
             "browser_use", "browser_use_external", "in_app_browser",
             "in_app_local_automation", "apps", "plugins", "remote_plugin",
             "hooks", "multi_agent", "image_generation", "goals",
             "skill_search", "tool_suggest",
             "workspace_dependencies", "daemon_auto_start")


class CommandAgent(BaseAgent):
   """Purpose: run one process per request and read its output."""

   ERRORS = subprocess.STDOUT   # logged, because it is not JSON

   def __init__(self, *args):
      super().__init__(*args)
      self.process = None
      self.stopped = False
      self.reply = ""

   def command(self, text: str) -> tuple:
      """Purpose: return (arguments, text for stdin, extra environment)."""
      raise NotImplementedError

   def read(self, line: str):
      """Purpose: learn from one line of output."""
      raise NotImplementedError

   def _turn(self, text: str) -> str:
      """Purpose: run the agent once and return what it said."""
      self.stopped = False
      wait_for_deskdive_exit()
      self.blocked = False
      self.reply = ""
      arguments, stdin, extra = self.command(text)
      self.process = subprocess.Popen(
         arguments, cwd=C.WORK_DIR, env={**os.environ, **extra},
         stdin=subprocess.PIPE, stdout=subprocess.PIPE,
         stderr=self.ERRORS, encoding="utf-8", errors="replace",
         creationflags=subprocess.CREATE_NO_WINDOW)
      timer = threading.Timer(C.TURN_LIMIT_SECONDS, self.interrupt)
      timer.start()
      if self.stopped:
         # ----- Cancelled just before the process existed
         end_tree(self.process)
      try:
         self.process.stdin.write(stdin)
         self.process.stdin.close()
         for line in self.process.stdout:
            self.read(line.rstrip("\n"))
         code = self.process.wait()
      except OSError:
         code = self.process.wait()
      finally:
         timer.cancel()
      if self.stopped:
         return STOPPED
      if not self.reply:
         self.log(f"{self.NAME} ended with code {code} and no reply")
         return f"{self.NAME} gave no answer. The log has the details."
      return self.reply.strip()

   def read_json(self, line: str) -> dict:
      """Purpose: decode one event; log anything that is not one."""
      try:
         event = json.loads(line)
      except ValueError:
         event = None
      if not isinstance(event, dict):
         if line.strip():
            self.log(f"{self.NAME}: {line[:300]}")
         return {}
      return event

   def interrupt(self):
      """Purpose: cancel the running request."""
      self.stopped = True
      end_tree(self.process)

   stop = interrupt


class CodexAgent(CommandAgent):
   """Purpose: use OpenAI's Codex CLI."""

   NAME = "codex"
   counted = 0                  # tokens this session had used before

   def ask(self, text: str, about: str = "") -> str:
      """Purpose: answer, after a reminder that others may be speaking.
      Called by name, there is no doubt who is meant.
      """
      if C.CALLED not in text and after_name(C.MARKS.sub("", text)) is None:
         about += C.WHO_SPEAKS
      return super().ask(text, about)

   def command(self, text: str) -> tuple:
      """Purpose: build a Codex run without shell access."""
      settings = {"developer_instructions": C.RULES,
                  "model_reasoning_effort": C.EFFORT}
      # ----- Written as settings, so versions without one ignore it
      settings.update({f"features.{name}": False for name in CODEX_OFF})
      for name, command in mcp_servers().items():
         settings[f"mcp_servers.{name}.command"] = command[0]
         settings[f"mcp_servers.{name}.args"] = command[1:]
         settings[f"mcp_servers.{name}.default_tools_approval_mode"] = (
            "approve")
         # ----- A tool may be waiting for the user's spoken yes
         settings[f"mcp_servers.{name}.tool_timeout_sec"] = (
            C.APPROVAL_SECONDS + 30)
      arguments = [*program("codex"), "exec"]
      if self.session_id:
         arguments += ["resume", self.session_id]
      arguments += ["--json", "--skip-git-repo-check",
                    "--ignore-user-config", "--ignore-rules",
                    "-c", 'sandbox_mode="read-only"']
      if self.chosen_model:
         arguments += ["--model", self.chosen_model]
      # ----- JSON strings and lists are also valid TOML values
      for key, value in settings.items():
         arguments += ["-c", f"{key}={json.dumps(value)}"]
      return [*arguments, "-"], text, {}

   def read(self, line: str):
      """Purpose: follow Codex's JSON events."""
      event = self.read_json(line)
      item = event.get("item") or {}
      kind = event.get("type")
      if kind == "thread.started":
         if self.session_id != event["thread_id"]:
            self.counted = 0
         self.session_id = event["thread_id"]
      elif kind == "turn.completed":
         self.count(event.get("usage") or {})
      elif kind in ("error", "turn.failed"):
         self.log(f"codex: {line[:300]}")
      elif kind == "item.completed":
         if item.get("type") == "agent_message":
            self.reply = self.progress = item["text"]
         elif item.get("type") == "mcp_tool_call":
            self.note_call(item["tool"], item.get("arguments"))
            self.note_result(item.get("result") or item.get("error"))
      # end if kind of event

   def count(self, usage: dict):
      """Purpose: estimate the size of the conversation.
      Codex reports the sum over every step of the whole session, so take
      this turn's share and divide it by this turn's steps.
      """
      total = usage.get("input_tokens", 0)
      self.context = (total - self.counted)//(self.results + 1)
      self.counted = total


class OpenCodeAgent(CommandAgent):
   """Purpose: use OpenCode with any model it is signed in to."""

   NAME = "opencode"

   def command(self, text: str) -> tuple:
      """Purpose: build an OpenCode run limited to these tools."""
      servers = mcp_servers()
      config = {
         "mcp": {name: {"type": "local", "command": command,
                        "enabled": True,
                        "timeout": (C.APPROVAL_SECONDS + 30)*1000}
                 for name, command in servers.items()},
         "agent": {"cosmo": {
            "mode": "primary", "prompt": C.RULES,
            "permission": {"*": "deny", "websearch": "allow",
                           **{f"{name}_*": "allow" for name in servers}},
         }}}
      arguments = [*program("opencode"), "run", "--standalone",
                   "--format", "json", "--agent", "cosmo"]
      if self.chosen_model:
         arguments += ["--model", self.chosen_model]
      if self.session_id:
         arguments += ["--session", self.session_id]
      # ----- "--" stops speech from being read as an option
      return ([*arguments, "--", text], "",
              {"OPENCODE_CONFIG_CONTENT": json.dumps(config)})

   def read(self, line: str):
      """Purpose: follow OpenCode's JSON events."""
      event = self.read_json(line)
      part = event.get("part") or {}
      self.session_id = event.get("sessionID") or self.session_id
      if event.get("type") == "text":
         self.reply = self.progress = part.get("text", "")
      elif event.get("type") == "tool_use":
         state = part.get("state") or {}
         self.note_call(part.get("tool", ""), state.get("input"))
         self.note_result(state.get("output") or state.get("error"))
      elif event.get("type") == "step_finish":
         tokens = part.get("tokens") or {}
         self.context = (tokens.get("input", 0)
                         + (tokens.get("cache") or {}).get("read", 0))
      elif event.get("type") in ("error", "retry"):
         self.log(f"opencode: {line[:300]}")
         # ----- It would try for minutes, and silence tells nobody why
         if event.get("attempt", 0) >= C.OPENCODE_TRIES:
            self.reply = ("OpenCode can't reach its AI model. Check that, or "
                          "say, run on, and another one.")
            end_tree(self.process)


class CustomAgent(CommandAgent):
   """Purpose: use any other command-line agent, set in config.toml.

   Its standard output is the reply. It keeps no session here, so every
   request carries the rules and the recent exchanges. Connect the tools
   to that agent once with connect.py.
   """

   NAME = "custom"
   ERRORS = subprocess.DEVNULL  # must not be read aloud

   def __init__(self, *args):
      super().__init__(*args)
      if not C.CUSTOM_COMMAND:
         raise RuntimeError("Set custom_command in config.toml")

   def command(self, text: str) -> tuple:
      """Purpose: fill the prompt into the user's own command."""
      prompt = (C.RULES + "\n\n"
                + (self.history() or "New speech: ") + text)
      name, *rest = C.CUSTOM_COMMAND
      arguments = [*program(name),
                   *(a.replace("{prompt}", prompt) for a in rest)]
      in_arguments = any("{prompt}" in a for a in rest)
      return arguments, "" if in_arguments else prompt, {}

   def read(self, line: str):
      """Purpose: collect plain text."""
      self.reply += line + "\n"
