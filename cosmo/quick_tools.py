"""Purpose: one-step PC actions for Claude, served over MCP stdio.

These replace long screenshot-and-click chains. Most are harmless or easy
to undo. The risky ones wait for a spoken yes, which comes through the
voice app, so they are offered only when it starts this server (--app).
There is deliberately no tool that runs commands, starts programs by path
or deletes for good.
"""
import ctypes
import difflib
import json
import os
import subprocess
import sys
import threading
import time
import winreg
from ctypes import wintypes
from pathlib import Path
from urllib.parse import urlsplit

import approval
import constants as C
import pc_files
import pc_send
import pc_system
import pc_ui
from pc_system import tap, user32

WM_CLOSE = 0x0010
SW_RESTORE = 9
UNUSED_KEY = 0xE8            # assigned to nothing, so it is harmless
MEDIA_KEYS = {"play_pause": 0xB3, "next": 0xB0, "previous": 0xB1,
              "volume_down": 0xAE, "volume_up": 0xAF}
ENUM_WINDOWS = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND,
                                  wintypes.LPARAM)
user32.GetForegroundWindow.restype = wintypes.HWND
user32.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT,
                                wintypes.WPARAM, wintypes.LPARAM)


# ----- Windows on screen
def title_of(window) -> str:
   """Purpose: return a window's title."""
   text = ctypes.create_unicode_buffer(512)
   user32.GetWindowTextW(wintypes.HWND(window), text, 512)
   return text.value


def class_of(window) -> str:
   """Purpose: return the kind of a window, by Windows' name for it."""
   kind = ctypes.create_unicode_buffer(64)
   user32.GetClassNameW(wintypes.HWND(window), kind, 64)
   return kind.value


def windows() -> dict:
   """Purpose: map handle to title for every real open window."""
   found = {}

   def visit(window, _):
      cloaked = wintypes.DWORD()
      # ----- 14 = DWMWA_CLOAKED: suspended Store apps look visible
      ctypes.windll.dwmapi.DwmGetWindowAttribute(
         wintypes.HWND(window), 14, ctypes.byref(cloaked), 4)
      title = title_of(window)
      hidden = cloaked.value or not user32.IsWindowVisible(
         wintypes.HWND(window))
      if title and not hidden and title not in C.HIDDEN_WINDOWS:
         found[window] = title
      return True

   user32.EnumWindows(ENUM_WINDOWS(visit), 0)
   return found


def focus(window) -> bool:
   """Purpose: bring a window to the front and report whether it worked."""
   handle = wintypes.HWND(window)
   if user32.IsIconic(handle):
      user32.ShowWindow(handle, SW_RESTORE)
   # ----- Windows only lets the process with the latest input do this
   tap(UNUSED_KEY)
   user32.SetForegroundWindow(handle)
   return bool(wait_until(
      lambda: user32.GetForegroundWindow() == window,
      C.FOCUS_SECONDS))


def wait_until(test, seconds: float):
   """Purpose: poll a test; return its first true value or None."""
   deadline = time.monotonic() + seconds
   while time.monotonic() < deadline:
      value = test()
      if value:
         return value
      time.sleep(0.05)
   return None


def matching(name: str) -> dict:
   """Purpose: find open windows whose title contains the name."""
   return {w: t for w, t in windows().items() if name.lower() in t.lower()}


# ----- Installed apps, read once in the background
class Apps:
   """Purpose: hold the Start menu's names and ids."""

   def __init__(self):
      self.ids = {}
      self.thread = threading.Thread(target=self._load, daemon=True)
      self.thread.start()

   def _load(self):
      """Purpose: read the Start menu through PowerShell."""
      script = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
                "Get-StartApps | ConvertTo-Json -Compress")
      done = subprocess.run(
         ["powershell", "-NoProfile", "-Command", script],
         capture_output=True, stdin=subprocess.DEVNULL,
         creationflags=subprocess.CREATE_NO_WINDOW)
      self.ids = {a["Name"]: a["AppID"] for a in json.loads(done.stdout)}

   def find(self, name: str) -> list:
      """Purpose: return the best matching app names, best first."""
      self.thread.join(C.APP_LIST_SECONDS)
      wanted = name.lower().strip()
      lower = {n.lower(): n for n in self.ids}
      if wanted in lower:
         return [lower[wanted]]
      inside = sorted((n for n in lower if wanted in n), key=len)
      close = difflib.get_close_matches(wanted, lower, 4, 0.7)
      return [lower[n] for n in inside or close]


apps = None


def find_browsers() -> dict:
   """Purpose: map each installed browser to its program."""
   found = {"default": None}
   for name, (file, _) in C.BROWSERS.items():
      for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
         try:
            path = winreg.QueryValue(root, rf"{APP_PATHS}\{file}")
         except OSError:
            continue
         found.setdefault(name, path.strip('"'))
   # end for each browser
   return found


APP_PATHS = r"Software\Microsoft\Windows\CurrentVersion\App Paths"
BROWSERS = find_browsers()


# ----- The tools. Each returns one short line for Claude.
def open_web(url: str, browser: str = "") -> str:
   """Purpose: open a web address in a new browser tab."""
   parts = urlsplit(url)
   bad = any(c.isspace() or ord(c) < 32 for c in url)
   if parts.scheme not in ("http", "https") or not parts.hostname or bad:
      raise ValueError("only complete http or https addresses are allowed")
   browser = browser or C.DEFAULT_BROWSER
   if browser not in BROWSERS:
      raise ValueError(f"{browser!r} is not one of {list(BROWSERS)}")
   program = BROWSERS[browser]
   suffix = C.BROWSERS[browser][1] if program else ""
   before = title_of(user32.GetForegroundWindow())
   if program:
      subprocess.Popen([program, url], stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
   else:
      os.startfile(url)

   def loaded():
      title = title_of(user32.GetForegroundWindow())
      ready = title.endswith(suffix) and title != before
      return title if ready and not title.startswith(C.BLANK_TABS) else ""

   title = wait_until(loaded, C.PAGE_SECONDS)
   return (f"Open in front: {title}" if title
           else "Sent to the browser, but the page title is not showing yet")


def open_app(name: str) -> str:
   """Purpose: switch to an app, or start it if it is not open."""
   found = apps.find(name)
   if not found:
      raise ValueError(f"no installed app is called {name!r}")
   app = found[0]
   for window, title in windows().items():
      if title == app or title.endswith(f" - {app}"):
         state = "in front" if focus(window) else "open but not in front"
         return f"{title} was already open, now {state}"
   # end for each window
   before = set(windows())
   os.startfile(f"shell:AppsFolder\\{apps.ids[app]}")

   def appeared():
      return next((w for w in windows() if w not in before), None)

   window = wait_until(appeared, C.APP_SECONDS)
   others = f" (other matches: {', '.join(found[1:4])})" if found[1:] else ""
   if not window:
      return f"Started {app}, but no window has appeared yet{others}"
   if user32.GetForegroundWindow() != window:
      focus(window)
   return f"Opened {app}: window {title_of(window)!r}{others}"


def list_windows() -> str:
   """Purpose: name every open window without a screenshot."""
   front = user32.GetForegroundWindow()
   return "\n".join(("* " if w == front else "  ") + t
                    for w, t in windows().items()) or "No windows are open"


def one_window(name: str):
   """Purpose: find exactly one open window or explain why not."""
   if not name.strip():
      raise ValueError("say which window; list_windows shows them")
   found = matching(name)
   if len(found) != 1:
      shown = "; ".join(found.values()) or "none"
      raise ValueError(f"need exactly one match for {name!r}, got: {shown}")
   return next(iter(found.items()))


def switch_window(name: str) -> str:
   """Purpose: bring one open window to the front."""
   window, title = one_window(name)
   return f"{title}: {'in front' if focus(window) else 'could not focus'}"


def close_window(name: str) -> str:
   """Purpose: ask one window to close, as its X button does."""
   window, title = one_window(name)
   return (f"Closed {title}" if shut(window)
           else f"{title} is still open; it may be asking to save")


def shut(window) -> bool:
   """Purpose: ask a window to close and report whether it did."""
   user32.PostMessageW(window, WM_CLOSE, 0, 0)
   return bool(wait_until(lambda: window not in windows(), C.CLOSE_SECONDS))


def arrange_window(name: str, how: str) -> str:
   """Purpose: resize or snap one open window."""
   window, title = one_window(name)
   pc_system.place(window, how)
   return f"{title}: {how}"


def force_quit(name: str) -> str:
   """Purpose: end a frozen app after the user says yes."""
   return pc_system.force_quit(*one_window(name))


def change_voice(name: str) -> str:
   """Purpose: ask the voice app to speak with another voice."""
   if name.lower() not in C.VOICES:
      raise ValueError(f"choose one of: {', '.join(C.VOICES)}")
   approval.write(approval.REQUEST, {"voice": name.lower()})
   return f"Your next reply is spoken by {name}"


def change_agent(name: str, model: str = "") -> str:
   """Purpose: ask the voice app to let another AI answer."""
   if name not in C.AGENT_NAMES:
      raise ValueError(f"choose one of: {', '.join(C.AGENT_NAMES)}")
   if model and (name != "claude" or model not in C.MODEL_SPELLINGS):
      raise ValueError(f"only claude has: {', '.join(C.MODEL_SPELLINGS)}")
   approval.write(approval.REQUEST, {"agent": name, "model": model})
   return "The app switches after your reply and says so. Reply: Okay."


def quit_assistant() -> str:
   """Purpose: ask the voice app to close after this reply."""
   approval.write(approval.REQUEST, {"quit": True})
   return "The assistant closes after your reply"


def media(action: str, times: int = 0) -> str:
   """Purpose: press a media or volume key, or set mute on or off."""
   if action in ("mute", "unmute"):
      return pc_system.set_mute(action == "mute")
   # ----- "Louder" should be noticeable; a song is skipped once
   times = times or (5 if action in ("volume_up", "volume_down") else 1)
   for _ in range(max(1, min(int(times), 50))):
      tap(MEDIA_KEYS[action])
   return f"Pressed {action} x{times}"


def words(about: str) -> dict:
   """Purpose: describe one text input."""
   return {"type": "string", "description": about}


def choice(*options: str) -> dict:
   """Purpose: describe an input with fixed options."""
   return {"type": "string", "enum": list(options)}


def number(low: int, high: int) -> dict:
   """Purpose: describe a whole-number input."""
   return {"type": "integer", "minimum": low, "maximum": high}


def hints(looks=False, loses=False, repeats=False, online=False) -> dict:
   """Purpose: tell the agent what a tool may do.
   looks: changes nothing. loses: may lose something or cannot be undone.
   repeats: a second identical call changes nothing more. online: may
   reach beyond this PC.
   """
   return {"readOnlyHint": looks, "destructiveHint": loses,
           "idempotentHint": repeats, "openWorldHint": online}


LOOKS = hints(looks=True, repeats=True)
ACTS = hints()
SETS = hints(repeats=True)
LOSES = hints(loses=True)
BROWSES = hints(online=True)
COMMITS = hints(loses=True, online=True)

WINDOW = {"name": words("Part of its title")}
PATH = {"path": words("Relative to the home folder, e.g. Downloads/a.pdf")}
ASKS = " Asks the user itself, so call it directly."
OPTIONAL = {"browser", "times", "model", "which", "only", "search",
            "then"}
WHICH = {"which": number(1, 50)}

# ----- name: (function, description, inputs, hints)
TOOLS = {
   "open_web": (open_web, "Open any web page or search in one step, e.g. "
                "https://www.google.com/search?q=...", {
                   "url": words("Full address, already URL-encoded"),
                   "browser": choice(*BROWSERS)}, BROWSES),
   "open_app": (open_app, "Open an installed app, or switch to it if it is "
                "open.", {"name": words("Start menu name")}, ACTS),
   "find_files": (pc_files.find_files, "Tell where the user's files and "
                  "folders are, by name, newest first.",
                  {"words": words("Words the name contains")}, LOOKS),
   "open_item": (pc_files.open_item, "Open a folder or a document.", PATH,
                 ACTS),
   "new_folder": (pc_files.new_folder, "Create a folder.", PATH, SETS),
   "list_windows": (list_windows, "List open windows; * is in front.", {},
                    LOOKS),
   "switch_window": (switch_window, "Bring an open window to the front.",
                     WINDOW, SETS),
   "arrange_window": (arrange_window, "Resize or snap a window.", {
      **WINDOW, "how": choice("maximize", "minimize", "restore", "left",
                              "right")}, SETS),
   "close_window": (close_window, "Close one window. A browser window takes "
                    "all its tabs with it, so ask first for browsers.",
                    WINDOW, LOSES),
   "show_desktop": (pc_system.show_desktop, "Hide all windows, or bring "
                    "them back.", {}, ACTS),
   "take_screenshot": (pc_system.take_screenshot, "Save a screenshot for "
                       "the user.", {}, ACTS),
   "media": (media, "Music, video and volume keys. next skips the song. One "
             "volume step is 2 percent; times is only for volume.",
             {"action": choice(*MEDIA_KEYS, "mute", "unmute"),
              "times": number(1, 50)}, ACTS),
   "set_brightness": (pc_system.set_brightness, "Set screen brightness.",
                      {"percent": number(5, 100)}, SETS),
   "open_settings": (pc_system.open_settings, "Open a Windows Settings "
                     "page. background is the wallpaper.",
                     {"page": choice(*C.SETTINGS_PAGES)}, SETS),
   "pc_status": (pc_system.pc_status, "Time, battery and free space.", {},
                 LOOKS),
}
APP_TOOLS = {
   "move_item": (pc_files.move_item, "Move or rename a file or folder."
                 + ASKS, {**PATH, "to": words(
                    "New path or existing folder, relative to home")}, LOSES),
   "recycle_item": (pc_files.recycle_item, "Delete a file or folder to the "
                    "Recycle Bin." + ASKS, PATH, LOSES),
   "force_quit": (force_quit, "End a frozen app." + ASKS, WINDOW, LOSES),
   "power": (pc_system.power, "Lock, sleep, restart, shut down, or cancel "
             "a shutdown." + ASKS, {"action": choice(
                "lock", "sleep", "restart", "shutdown", "cancel")}, LOSES),
   "send_message": (pc_send.send_message, "Type a message into the empty "
                    "message box that was clicked, and send it." + ASKS, {
                       "text": words("The user's own words, unchanged"),
                       "to": words("Who or what receives it")}, COMMITS),
   "write_draft": (pc_send.write_draft, "Type text at the cursor of the "
                   "text box that was clicked, without sending it or "
                   "pressing Enter.", {
                      "text": words("The whole text")}, ACTS),
   "press_key": (pc_send.press_key, "Press Enter, Backspace or Delete in "
                 "the front window. times is not for Enter." + ASKS, {
                    "key": choice(*pc_send.KEYS), "times": number(1, 50)},
                 COMMITS),
   "read_window": (pc_ui.read_window, "List the names of buttons, links, "
                   "boxes and text in the front window. Much faster than a "
                   "screenshot.", {
                      "only": words("Show lines with any of these words")},
                   LOOKS),
   "click": (pc_ui.click, "Click a button, link, tab, menu, item or box in "
             "the front window by its name." + ASKS, {
                "name": words("Its name, or part of it"), **WHICH,
                "then": {"type": "array", "items": {"type": "string"},
                         "description": "Names to click after it, in "
                                        "order"}}, COMMITS),
   "point_at": (pc_ui.point_at, "Draw a ring around something in the front "
                "window to show the user where it is.", {
                   "name": words("Its name, or part of it"), **WHICH}, LOOKS),
   "type_into": (pc_ui.type_into, "Replace the text in a named box of the "
                 "front window." + ASKS, {
                    "name": words("Name of the text box"),
                    "text": words("The whole text"),
                    "search": {"type": "boolean", "description":
                               "Press Enter after it; search boxes only"},
                    **WHICH}, COMMITS),
   "change_voice": (change_voice, "Change the voice you speak with. A new "
                    "one is downloaded first, 63 MB.",
                    {"name": choice(*C.VOICES)}, SETS),
   "change_agent": (change_agent, "Change which AI answers the user, as in "
                    "'switch to Codex'. Not for opening or showing an app. "
                    "local is the offline model.",
                    {"name": choice(*C.AGENT_NAMES),
                     "model": choice(*C.MODEL_SPELLINGS)}, SETS),
   "quit_assistant": (quit_assistant, "Close this voice assistant itself, "
                      "only when the user asks for that.", {}, SETS),
}


# ----- MCP over stdio: one JSON message per line
def answer(method: str, params: dict) -> dict:
   """Purpose: produce the result for one MCP request."""
   if method == "initialize":
      return {"protocolVersion": params["protocolVersion"],
              "capabilities": {"tools": {}},
              "serverInfo": {"name": "pc", "version": "1.0"}}
   if method == "tools/list":
      return {"tools": [
         {"name": name, "description": about, "annotations": given,
          "inputSchema": {"type": "object", "properties": inputs,
                          "required": [i for i in inputs
                                       if i not in OPTIONAL]}}
         for name, (_, about, inputs, given) in TOOLS.items()]}
   if method == "tools/call":
      try:
         text = TOOLS[params["name"]][0](**params.get("arguments") or {})
         failed = False
      except Exception as error:
         text, failed = f"Failed: {error}", True
      return {"content": [{"type": "text", "text": text}],
              "isError": failed}
   if method == "ping":
      return {}
   raise LookupError(method)


def main():
   """Purpose: answer requests until Claude closes the pipe."""
   global apps
   apps = Apps()
   if "--app" in sys.argv:
      TOOLS.update(APP_TOOLS)
   sys.stdin.reconfigure(encoding="utf-8")
   sys.stdout.reconfigure(encoding="utf-8", newline="\n")
   for line in sys.stdin:
      message = json.loads(line)
      if "id" not in message:
         continue
      reply = {"jsonrpc": "2.0", "id": message["id"]}
      try:
         reply["result"] = answer(message["method"],
                                  message.get("params") or {})
      except LookupError as error:
         reply["error"] = {"code": -32601, "message": f"unknown {error}"}
      print(json.dumps(reply), flush=True)
   # end for each request


if __name__ == "__main__":
   main()
