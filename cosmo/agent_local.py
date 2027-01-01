"""Purpose: answer without internet, with a small model run by Ollama.

It talks to Ollama directly and runs the one-step tools in this process,
so it adds no program and no package. It cannot see the screen or click.
"""
import http.client
import json
import re
import shutil
import socket
import subprocess
import time

import constants as C
import quick_tools
from agent_base import HIDDEN, BaseAgent, end_tree, online

NO_INPUT = "now"
OFFLINE = "That needs the internet, and this PC is offline."


class LocalAgent(BaseAgent):
   """Purpose: hold one conversation with a local model."""

   NAME = "local"
   SEES_WINDOWS = False         # more to read makes a small model worse

   def __init__(self, *args):
      super().__init__(*args)
      self.server = None           # only if this app had to start it
      self.connection = None
      self.stopped = False
      self.model = ""
      self.tools = []
      self.messages = []

   def start(self):
      """Purpose: load the model, so the first request is quick."""
      self.server = start_ollama()
      self.model = local_model()
      if not self.model:
         raise RuntimeError("No offline model. Run: ollama pull "
                            + C.LOCAL_SUGGESTED)
      self.log(f"local model: {self.model}")
      quick_tools.apps = quick_tools.Apps()
      quick_tools.TOOLS.update(quick_tools.APP_TOOLS)
      # ----- It cannot click a message box, so it cannot send
      for tool in ("send_message", "write_draft", "read_window", "click",
                   "press_key", "point_at", "type_into", "see_screen",
                   "click_spot"):
         quick_tools.TOOLS.pop(tool, None)
      # ----- "Run on Claude" needs no tool, and fewer tools suit it better
      quick_tools.TOOLS.pop("change_agent")
      self.tools = [
         {"type": "function", "function": {
            "name": tool["name"], "description": tool["description"],
            "parameters": some_input(tool["inputSchema"])}}
         for tool in quick_tools.answer("tools/list", {})["tools"]]
      # ----- Loads the model and lets it cache both sets of rules
      self._for_me("Hi")
      self._chat([{"role": "user", "content": "Hi"}])

   def stop(self):
      """Purpose: free the memory the model uses."""
      self.interrupt()
      if self.model:
         try:
            call("/api/generate", {"model": self.model, "keep_alive": 0})
         except OSError:
            pass
      end_tree(self.server)

   def interrupt(self):
      """Purpose: cancel the running request."""
      self.stopped = True
      connection = self.connection
      if connection and connection.sock:
         try:
            connection.sock.shutdown(socket.SHUT_RDWR)
         except OSError:
            pass

   def did(self, text: str, reply: str):
      """Purpose: let "undo that" refer to what the app did itself."""
      self.recent.append((text, reply))
      self.messages = [{"role": "user", "content": text},
                       {"role": "assistant", "content": reply}]

   def refresh(self):
      """Purpose: nothing; every request starts with a short context."""

   def _turn(self, text: str) -> str:
      """Purpose: let the model use tools until it has an answer.
      It sees the last exchange only if the user refers to it. A longer
      history makes a small model slower and repeat old actions.
      """
      self.stopped = False
      # ----- The notes would only confuse a small model
      chatting = C.CHATTING in text
      text = C.MARKS.sub("", text)
      called = text.startswith(C.CALLED)
      text = text.removeprefix(C.CALLED)
      if not called and not chatting and not self._for_me(text):
         return C.IGNORE_TOKEN
      short = len(text.split()) <= C.REFERS_WORDS
      if not (chatting or short and C.REFERS_BACK.search(text)):
         self.messages = []
      start = len(self.messages)
      self.messages.append({"role": "user", "content": text})
      reply = self._work()
      if self.stopped:
         self.messages = []
         return "Okay, stopped."
      self.messages = self.messages[start:]
      return " ".join(re.sub("[*_#`]", "", reply).split())

   def _work(self) -> str:
      """Purpose: alternate between the model and its tools."""
      done = []
      result = ""
      for _ in range(C.LOCAL_STEPS):
         try:
            message = self._chat(self.messages, not repeated(done))
         except (OSError, http.client.HTTPException, ValueError) as error:
            if not self.stopped:
               self.log(f"ollama: {type(error).__name__} {error}")
            return "The offline model gave no answer."
         self.messages.append(message)
         if not message.get("tool_calls"):
            # ----- Without words of its own, the tool's result is the truth
            return message["content"].strip() or result[:200] or "Done."
         for tool_call in message["tool_calls"]:
            function = tool_call["function"]
            if not repeated(done):
               done.append(function["name"] + str(function["arguments"]))
            if not repeated(done) and not self.stopped:
               result = self._use(function)
         if self.stopped or result == OFFLINE:
            return result
         if C.REFUSED in result:
            return "Okay, I left it alone."
      # end for each step
      return "I could not finish that."

   def _use(self, function: dict) -> str:
      """Purpose: run one tool, show the model its result, return it."""
      name = function["name"]
      inputs = function.get("arguments") or {}
      inputs.pop(NO_INPUT, None)
      self.note_call(name, inputs)
      if name == "open_web" and not online():
         result = OFFLINE
      else:
         result = quick_tools.answer("tools/call", {
            "name": name, "arguments": inputs})["content"][0]["text"]
      self.messages.append({"role": "tool", "tool_name": name,
                            "content": result[:C.LOCAL_RESULT_LETTERS]})
      return result

   def _for_me(self, text: str) -> bool:
      """Purpose: tell speech for the assistant from talk in the room."""
      messages = [{"role": "system", "content": C.LOCAL_GATE}]
      for said, answer in (*C.LOCAL_EXAMPLES, (text, "")):
         messages += [{"role": "user", "content": f'Heard: "{said}"'},
                      {"role": "assistant",
                       "content": json.dumps({"for": answer})}]
      schema = {"type": "object", "required": ["for"], "properties": {
         "for": {"enum": ["assistant", "other"]}}}
      try:
         reply = self._send({"messages": messages[:-1], "format": schema})
      except (OSError, http.client.HTTPException, ValueError):
         return True               # the real request will report it
      return "other" not in reply["content"]

   def _chat(self, messages: list, tools: bool = True) -> dict:
      """Purpose: get the next answer or tool call."""
      rules = {"role": "system", "content": C.LOCAL_RULES}
      body = {"messages": [rules, *messages],
              "tools": self.tools if tools else []}
      try:
         return self._send(body)
      except ValueError as error:
         # ----- Ollama rejects a badly written tool call; a little
         # ----- randomness gets a different one
         self.log(f"  trying again: {error}")
         return self._send(body, 0.6)

   def _send(self, body: dict, temperature: float = 0) -> dict:
      """Purpose: stream one message, so that it can be cut off."""
      body = {"model": self.model, "think": False, "stream": True,
              "keep_alive": C.LOCAL_KEEP_ALIVE,
              "options": {"num_ctx": C.LOCAL_CONTEXT,
                          "num_predict": C.LOCAL_REPLY_TOKENS,
                          "temperature": temperature}, **body}
      self.connection = http.client.HTTPConnection(
         *C.OLLAMA, timeout=C.TURN_LIMIT_SECONDS)
      text = ""
      calls = []
      try:
         self.connection.request("POST", "/api/chat", json.dumps(body))
         for line in self.connection.getresponse():
            event = json.loads(line)
            if "error" in event:
               raise ValueError(event["error"])
            part = event.get("message") or {}
            text += part.get("content") or ""
            calls += part.get("tool_calls") or []
            if event.get("done") and "format" not in body:
               self.context = (event.get("prompt_eval_count", 0)
                               + event.get("eval_count", 0))
      finally:
         self.connection.close()
      message = {"role": "assistant", "content": text}
      return {**message, "tool_calls": calls} if calls else message


def some_input(schema: dict) -> dict:
   """Purpose: give a tool without inputs one that is thrown away.
   Small models write broken calls when there is nothing to fill in.
   """
   if schema["properties"]:
      return schema
   return {"type": "object", "required": [NO_INPUT],
           "properties": {NO_INPUT: {"type": "boolean"}}}


def repeated(done: list) -> bool:
   """Purpose: tell whether the last action was already done this turn.
   Small models tend to repeat themselves; one song skipped is enough.
   """
   return bool(done) and done[-1] in done[:-1]


def call(path: str, body=None) -> dict:
   """Purpose: make one short request to Ollama."""
   connection = http.client.HTTPConnection(*C.OLLAMA, timeout=5)
   try:
      connection.request("POST" if body else "GET", path,
                         json.dumps(body) if body else None)
      return json.loads(connection.getresponse().read())
   finally:
      connection.close()


def start_ollama():
   """Purpose: start Ollama if needed; return the process if we did."""
   try:
      call("/api/version")
      return None
   except OSError:
      pass
   path = shutil.which("ollama")
   if not path:
      raise RuntimeError("Install Ollama to work offline. See the README")
   server = subprocess.Popen(
      [path, "serve"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
      stderr=subprocess.DEVNULL, **HIDDEN)
   deadline = time.monotonic() + 20
   while time.monotonic() < deadline:
      try:
         call("/api/version")
         return server
      except OSError:
         time.sleep(0.2)
   end_tree(server)
   raise RuntimeError("Ollama did not start")


def local_model() -> str:
   """Purpose: name the configured or smallest model that runs here."""
   if C.LOCAL_MODEL:
      return C.LOCAL_MODEL
   models = [m for m in call("/api/tags")["models"]
             if not m.get("remote_host") and "cloud" not in m["name"]]
   models = [m["name"] for m in sorted(models, key=lambda m: m["size"])]
   return next((m for m in models if "tools" in call(
      "/api/show", {"model": m}).get("capabilities", [])), "")
