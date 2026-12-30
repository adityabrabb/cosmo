"""Purpose: what every AI agent backend shares."""
import collections
import json
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import constants as C

BLOCKED = re.compile(r"session is currently \w+"
                     r'|"state":\s*"(paused|terminated|editing)"', re.I)
REVIEWING = re.compile(r'"(status|state)":\s*"reviewing"', re.I)
SHIM_TARGET = re.compile(r'"%(?:~dp0|dp0%)\\([^"%]+\.(?:exe|c?js|mjs))"')


class BaseAgent:
   """Purpose: turn one spoken request into one reply.

   A backend sets NAME and CONFIRM_RULE and provides start, stop,
   interrupt and _turn.
   """

   NAME = ""
   CONFIRM_RULE = C.CONFIRM_BY_POLLING
   STREAMS = False              # whether replies arrive in parts
   SEES_WINDOWS = True          # whether to tell it what is open

   def __init__(self, log, on_reply=print):
      self.log = log
      self.on_reply = on_reply     # for an answer before the last one
      self.on_part = print         # for (part of a reply, is it the first)
      self.delivered = False       # the last words went out in parts
      self.quiet = False           # the user spoke over this reply
      self.progress = ""           # the agent's latest remark mid-job
      self.session_id = None
      self.chosen_model = C.MODEL  # empty means the agent's default
      self.blocked = False         # DeskDive is paused or stopped
      self.blocked_first = False   # ...and was so before this turn acted
      self.reviewing = False       # DeskDive is showing a Confirm prompt
      self.results = 0
      self.calls = 0               # tools used in this turn
      self.context = 0             # tokens the conversation now holds
      self.recent = collections.deque(maxlen=C.KEPT_TURNS)
      self.notes = ""
      self.busy = threading.Event()

   @property
   def label(self) -> str:
      """Purpose: name this agent on the pill."""
      return self.NAME.upper()

   def start(self):
      """Purpose: get ready. Backends without a process need nothing."""

   def stop(self):
      """Purpose: end every process this backend started."""

   def interrupt(self):
      """Purpose: cancel the running request."""

   def set_model(self, name: str) -> str:
      """Purpose: change the model and return its full name.
      Returns nothing if this agent cannot, or if there is no such model.
      """
      return ""

   def steer(self, text: str) -> bool:
      """Purpose: pass new speech into the running job.
      Returns False if this agent cannot, or if the job has just ended.
      """
      return False

   def refresh(self):
      """Purpose: tidy up while idle, so the next request is quick."""
      if self.context > C.MAX_CONTEXT_TOKENS and not self.reviewing:
         self.forget()

   def forget(self):
      """Purpose: begin a new session that keeps only recent exchanges."""
      self.log(f"fresh start after {self.context} tokens")
      self.session_id = None
      self.context = 0
      self.notes = self.history()

   def history(self) -> str:
      """Purpose: write out the recent exchanges for a new session."""
      if not self.recent:
         return ""
      lines = [f"User: {q}\nYou: {a}" for q, a in self.recent]
      return ("Earlier in this conversation:\n" + "\n".join(lines)
              + "\n\nNew speech: ")

   def did(self, text: str, reply: str):
      """Purpose: remember a command that the app carried out itself.
      The agent hears of it with the next request, for "undo that".
      """
      self.recent.append((text, reply))
      self.notes += C.DID.format(text=text, reply=reply)

   def ask(self, text: str, about: str = "") -> str:
      """Purpose: run one request to the end and return the reply.
      What is known about the moment is sent along, but not remembered.
      """
      self.refresh()
      was_reviewing, self.reviewing = self.reviewing, False
      message = self.notes + about + text
      self.notes = ""
      reply = self._run(message)
      # ----- A click elsewhere during a Confirm prompt pauses DeskDive.
      # ----- The user has now spoken again, so carry on without making
      # ----- them repeat it.
      if was_reviewing and self.blocked_first:
         self.refresh()
         reply = self._run(text)
      if not is_ignore(reply):
         self.recent.append((text, reply))
      return reply

   def _run(self, text: str) -> str:
      """Purpose: mark the agent busy for the length of one turn."""
      self.results = self.calls = 0
      self.progress = ""
      self.delivered = self.quiet = False
      self.blocked_first = False
      self.busy.set()
      try:
         return self._turn(text)
      finally:
         self.busy.clear()

   def _turn(self, text: str) -> str:
      """Purpose: send one message and wait for the reply."""
      raise NotImplementedError

   def note_call(self, name: str, inputs: dict):
      """Purpose: log one tool call without DeskDive's bookkeeping."""
      self.calls += 1
      shown = {k: v for k, v in (inputs or {}).items() if k != "envelope"}
      self.log(f"  {name} {json.dumps(shown)[:160]}")

   def note_result(self, content):
      """Purpose: notice when DeskDive is paused or wants approval."""
      text = json.dumps(content).replace('\\"', '"')
      self.results += 1
      self.reviewing = bool(REVIEWING.search(text))
      found = BLOCKED.search(text)
      if found:
         self.blocked = True
         self.blocked_first = self.results == 1
         self.log(f"  DeskDive blocked: {found.group(0)}")


def is_ignore(reply: str) -> bool:
   """Purpose: tell whether the agent decided the speech was not for it."""
   # ----- Small models sometimes misspell it, as in "IGN.."
   letters = re.sub("[^A-Z]", "", reply.upper())
   return letters.startswith(C.IGNORE_TOKEN[:3]) and len(letters) < 9


def online() -> bool:
   """Purpose: tell whether the internet can be reached."""
   for host in C.ONLINE_HOSTS:
      try:
         socket.create_connection((host, 443), 2).close()
         return True
      except OSError:
         continue
   return False


def mcp_servers() -> dict:
   """Purpose: list the tool servers as name -> [program, arguments...]."""
   python = Path(sys.executable)
   # ----- pythonw has no console streams, and MCP needs them
   python = python.with_name(python.name.replace("pythonw", "python"))
   tools = str(C.APP_DIR/"quick_tools.py")
   servers = {"pc": [str(python), tools, "--app"]}
   if C.DESKDIVE_EXE.exists():
      servers["deskdive"] = [str(C.DESKDIVE_EXE), "--config",
                             str(C.DESKDIVE_CONFIG), "mcp"]
   return servers


def program(name: str) -> list:
   """Purpose: find a command and skip npm's .cmd wrapper.

   A .cmd file is run by cmd.exe, which would treat characters in the
   arguments as commands. Speech must never reach it, so the wrapper is
   replaced by the program inside it.
   """
   path = shutil.which(name)
   if not path:
      raise RuntimeError(f"'{name}' is not installed or not on PATH")
   if Path(path).suffix.lower() not in (".cmd", ".bat"):
      return [path]
   text = Path(path).read_text(encoding="utf-8", errors="replace")
   found = SHIM_TARGET.findall(text)
   if not found:
      raise RuntimeError(f"Set the real .exe for '{name}', not {path}")
   target = str(Path(path).parent/found[-1])
   return [target] if target.lower().endswith(".exe") else ["node", target]


def end_tree(process):
   """Purpose: end a process this app started, and its children."""
   if process and process.poll() is None:
      subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)],
                     capture_output=True,
                     creationflags=subprocess.CREATE_NO_WINDOW)
      process.wait()


def deskdive_running() -> bool:
   """Purpose: tell whether any DeskDive process is open."""
   found = subprocess.run(
      ["tasklist", "/FI", "IMAGENAME eq deskdive.exe"], text=True,
      capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
   return "deskdive.exe" in found.stdout


def wait_for_deskdive_exit():
   """Purpose: let the last DeskDive release its lock; only one may run."""
   deadline = time.monotonic() + C.EXIT_LIMIT_SECONDS
   while deskdive_running() and time.monotonic() < deadline:
      time.sleep(0.1)
