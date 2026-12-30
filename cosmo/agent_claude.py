"""Purpose: use Claude Code, kept running so replies start fast."""
import json
import queue
import re
import subprocess
import threading
import time

import constants as C
from agent_base import (BaseAgent, end_tree, is_ignore, mcp_servers,
                        program)

# ----- Where a reply can be cut: after a mark that a space follows
CLAUSE_END = re.compile(r"[,;:.!?](?=\s)")


class ClaudeAgent(BaseAgent):
   """Purpose: hold one Claude Code session open for the whole run."""

   NAME = "claude"
   STREAMS = True

   def __init__(self, *args):
      super().__init__(*args)
      self.process = None
      self.lock = threading.Lock()
      self.unread = 0              # messages Claude has not taken in yet
      self.open = False            # whether a job can still be steered
      self.model_before = "sonnet"
      self.last_line = ""          # its last words that were no event
      self.words = ""              # the text that is arriving
      self.given = 0               # letters of it that were passed on

   @property
   def label(self) -> str:
      """Purpose: name the model in use, such as HAIKU."""
      return model_name(self.chosen_model).split()[0].upper()

   def ask(self, text: str, about: str = "") -> str:
      """Purpose: answer, with the last model if the new one is not paid."""
      reply = super().ask(text, about)
      if C.UNPAID not in reply or self.chosen_model == self.model_before:
         return reply
      denied = model_name(self.chosen_model)
      back = model_name(self.set_model(self.model_before))
      return (f"{denied} needs paid usage credits, so I'm back on {back}. "
              + super().ask(text, about))

   def start(self):
      """Purpose: launch Claude with only the tools it needs."""
      # ----- Skipping the user's settings, hooks and skills makes each
      # ----- start and each turn much faster. It has no file or shell
      # ----- access.
      servers = {name: {"command": command[0], "args": command[1:]}
                 for name, command in mcp_servers().items()}
      allowed = [f"mcp__{name}" for name in servers] + ["WebSearch"]
      command = [*program("claude"), "-p",
                 "--input-format", "stream-json",
                 "--output-format", "stream-json", "--verbose",
                 "--replay-user-messages", "--include-partial-messages",
                 "--model", self.chosen_model or "sonnet",
                 "--effort", C.EFFORT,
                 "--strict-mcp-config", "--mcp-config",
                 json.dumps({"mcpServers": servers}),
                 "--tools", "WebSearch", "--allowedTools",
                 ",".join(allowed),
                 "--setting-sources", "", "--disable-slash-commands",
                 "--system-prompt", C.RULES]
      if self.session_id:
         command += ["--resume", self.session_id]
      self.events = queue.Queue()
      self.process = subprocess.Popen(
         command, cwd=C.APP_DIR, stdin=subprocess.PIPE,
         stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
         encoding="utf-8", errors="replace",
         creationflags=subprocess.CREATE_NO_WINDOW)
      threading.Thread(target=self._read, daemon=True,
                       args=(self.process, self.events)).start()
      self.blocked = False
      self.unread = 0

   def _read(self, process, events):
      """Purpose: pass Claude's output lines to the waiting request."""
      for line in process.stdout:
         try:
            events.put(json.loads(line))
         except ValueError:
            self.last_line = line.strip() or self.last_line
            self.log(f"claude: {line.strip()[:300]}")
      events.put({"type": "closed"})

   def _write(self, message: dict):
      """Purpose: send one JSON message to Claude.
      If it has just ended, _read reports that to the waiting request.
      """
      try:
         self.process.stdin.write(json.dumps(message) + "\n")
         self.process.stdin.flush()
      except OSError as error:
         self.log(f"claude is gone: {error}")

   def refresh(self):
      """Purpose: replace a paused, closed or overfull session.
      Called while idle, so the next request does not wait for it. A new
      DeskDive does nothing until the user's next spoken request.
      """
      full = self.context > C.MAX_CONTEXT_TOKENS
      if not (self.blocked or full or self.process.poll() is not None):
         return
      self.stop()
      if full:
         self.forget()
      else:
         self.log("restarting DeskDive, keeping the conversation")
      self.start()

   def _send(self, text: str):
      """Purpose: give Claude one message. Call while holding the lock."""
      self.unread += 1
      self._write({"type": "user",
                   "message": {"role": "user", "content": text}})

   def steer(self, text: str) -> bool:
      """Purpose: pass new speech into the running job."""
      with self.lock:
         if self.open:
            self._send(text)
         return self.open

   def _turn(self, text: str) -> str:
      """Purpose: send one message and follow the job to its end."""
      with self.lock:
         self.open = True
         self._send(text)
      try:
         return self._follow()
      finally:
         self.open = False

   def _follow(self) -> str:
      """Purpose: read events until everything said has been answered."""
      remark = ""
      deadline = time.monotonic() + C.TURN_LIMIT_SECONDS
      while True:
         try:
            event = self.events.get(
               timeout=max(0.1, deadline - time.monotonic()))
         except queue.Empty:
            self.interrupt()
            self.blocked = True
            self.delivered = False
            return "That took too long, so I stopped."
         if event["type"] == "stream_event":
            self._stream(event["event"])
            continue
         if event["type"] == "closed":
            self.delivered = False
            why, self.last_line = self.last_line[:120], ""
            return ("Claude stopped unexpectedly. "
                    + (f"It said: {why}" if why
                       else "Please say that again."))
         self.session_id = event.get("session_id") or self.session_id
         self._note(event)
         if event.get("isReplay"):
            self.unread -= 1
         # ----- A remark is progress only if more work follows it
         kinds = {part.get("type"): part for part in parts_of(event)}
         if event["type"] == "assistant" and "text" in kinds:
            remark = kinds["text"]["text"]
         if "tool_use" in kinds and remark:
            self.progress = remark
            remark = ""
         if event["type"] == "result":
            if event.get("subtype") != "success":
               self.log(f"result: {json.dumps(event)[:200]}")
               # ----- Unread messages would start a job nobody wants now
               self.blocked = self.blocked or self.unread > 0
               self.delivered = False
               return "Okay, stopped."
            reply = event.get("result") or "Done."
            if event.get("is_error") and C.SIGNED_OUT in reply:
               self.blocked = True       # a new start reads the new sign-in
               reply = ("Claude Code is not signed in. Open a terminal, "
                        "type claude, sign in, and then ask me again.")
            with self.lock:
               if self.unread <= 0:
                  self.open = False
                  return reply
            # ----- Something said at the last moment gets its own answer
            if not self.delivered:
               self.on_reply(reply)
      # end while waiting

   def _stream(self, event: dict):
      """Purpose: pass a reply on clause by clause while it is written."""
      kind = event.get("type")
      if kind == "message_start":
         self.delivered = self.quiet = False
      elif kind == "content_block_start":
         self.words = ""
         self.given = 0
      elif kind == "content_block_delta":
         self.words += event["delta"].get("text", "")
         ends = [found.end() for found in CLAUSE_END.finditer(self.words)]
         if ends and ends[-1] - self.given >= C.CLAUSE_LETTERS:
            self._pass_on(ends[-1])
      elif kind == "content_block_stop" and not is_ignore(self.words):
         self._pass_on(len(self.words))

   def _pass_on(self, end: int):
      """Purpose: hand over the words up to here, unless nobody listens."""
      part = self.words[self.given:end].strip()
      if part:
         if not self.quiet:
            self.on_part(part, self.given == 0)
         self.delivered = True
         self.given = end

   def _note(self, event: dict):
      """Purpose: record token use, tool calls and tool results."""
      message = event.get("message") or {}
      usage = message.get("usage")
      if usage:
         self.context = sum(usage.get(key) or 0 for key in (
            "input_tokens", "cache_read_input_tokens",
            "cache_creation_input_tokens"))
      for part in parts_of(event):
         if part.get("type") == "tool_use":
            self.note_call(part["name"].split("__")[-1], part["input"])
         elif part.get("type") == "tool_result":
            self.note_result(part["content"])
      # end for each part

   def set_model(self, name: str) -> str:
      """Purpose: change Claude's model; the conversation goes on."""
      self._write({"type": "control_request", "request_id": "model",
                   "request": {"subtype": "set_model", "model": name}})
      deadline = time.monotonic() + C.MODEL_SECONDS
      while time.monotonic() < deadline:
         try:
            event = self.events.get(timeout=1)
         except queue.Empty:
            continue
         answer = event.get("response") or {}
         if answer.get("request_id") == "model":
            if answer.get("subtype") != "success":
               self.log(f"model: {answer.get('error')}")
               return ""
            self.model_before = self.chosen_model or "sonnet"
            self.chosen_model = answer["response"]["model"]
            return self.chosen_model
      # end while waiting
      return ""

   def interrupt(self):
      """Purpose: cancel the running request."""
      if self.busy.is_set():
         self._write({"type": "control_request", "request_id": "stop",
                      "request": {"subtype": "interrupt"}})

   def stop(self):
      """Purpose: close Claude, which also closes its own DeskDive."""
      if not self.process:
         return
      try:
         self.process.stdin.close()
         self.process.wait(C.EXIT_LIMIT_SECONDS)
      except (OSError, subprocess.TimeoutExpired):
         end_tree(self.process)


def model_name(model: str) -> str:
   """Purpose: turn claude-haiku-4-5-20251001 into "Haiku 4.5"."""
   found = re.match(r"claude-([a-z]+)-(\d+)(?:-(\d)(?!\d))?", model)
   if not found:
      return model.capitalize() or "Claude"
   name, major, minor = found.groups()
   return f"{name.capitalize()} {major}" + (f".{minor}" if minor else "")


def parts_of(event: dict) -> list:
   """Purpose: return the content parts of one event."""
   content = (event.get("message") or {}).get("content")
   return content if isinstance(content, list) else []
