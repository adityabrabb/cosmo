"""Purpose: check the tool server's protocol and its refusals.

Usage: python tests/test_tools.py
Opens and closes Calculator, hides all windows for a moment, and removes
the folder and screenshot it makes. Needs no AI agent and no microphone.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

SERVER = Path(__file__).parent.parent/"handsfree"/"quick_tools.py"
REFUSED = [("open_web", {"url": "file:///C:/Windows/System32/calc.exe"}),
           ("open_web", {"url": "javascript:alert(1)"}),
           ("open_web", {"url": "--load-extension=x"}),
           ("open_web", {"url": "https://a.example/ --flag"}),
           ("open_web", {"url": "https://a.example", "browser": "cmd"}),
           ("open_item", {"path": "../../Windows"}),
           ("open_item", {"path": "C:/Windows"}),
           ("open_item", {"path": "AppData/Roaming"}),
           ("open_item", {"path": ".ssh"}),
           ("find_files", {"words": " "}),
           ("open_settings", {"page": "nonsense"}),
           ("recycle_item", {"path": "Downloads"}),
           ("power", {"action": "shutdown"}),
           ("open_app", {"name": "zzz no such app"}),
           ("close_window", {"name": "zzz no such window"}),
           ("close_window", {"name": " "}),
           ("media", {"action": "power_off"}),
           ("no_such_tool", {})]
SHOT_SECONDS = 5
failures = 0


def check(name: str, passed: bool, detail=""):
   """Purpose: print and count one result."""
   global failures
   failures += not passed
   line = f"{'PASS' if passed else 'FAIL'}  {name}  {detail}"
   print(line.encode("ascii", "replace").decode())


def screenshots() -> set:
   """Purpose: list the saved screenshots, wherever Pictures is."""
   return {shot for home in (Path.home(), Path.home()/"OneDrive")
           for shot in (home/"Pictures"/"Screenshots").glob("*.png")}


def check_folder(call):
   """Purpose: check new_folder, then remove what it made."""
   name = f"Downloads/cosmo test {os.getpid()}"
   failed, text = call("new_folder", {"path": name})
   check("creates a folder", not failed and (Path.home()/name).is_dir(),
         text)
   failed, text = call("new_folder", {"path": name})
   check("refuses to create it twice", failed, text)
   (Path.home()/name).rmdir()


def check_screenshot(call):
   """Purpose: check that a screenshot is saved, then remove it."""
   before = screenshots()
   call("take_screenshot", {})
   deadline = time.monotonic() + SHOT_SECONDS
   while not (new := screenshots() - before):
      if time.monotonic() > deadline:
         break
      time.sleep(0.1)
   check("saves one screenshot", len(new) == 1, len(new))
   for shot in new:
      shot.unlink()


def check_windows(call):
   """Purpose: hide all windows, then bring Calculator back."""
   def in_front() -> bool:
      return "* Calculator" in call("list_windows", {})[1]

   call("switch_window", {"name": "calculator"})
   shown = in_front()
   call("show_desktop", {})
   time.sleep(1)                # Windows animates it
   check("shows the desktop", shown and not in_front())
   call("show_desktop", {})
   time.sleep(1)
   failed, text = call("switch_window", {"name": "calculator"})
   check("switches to a window", not failed and in_front(), text)


def main() -> int:
   """Purpose: run every check against a real server process."""
   server = subprocess.Popen([sys.executable, str(SERVER)],
                             stdin=subprocess.PIPE, encoding="utf-8",
                             stdout=subprocess.PIPE)
   number = 0

   def request(method: str, **params) -> dict:
      nonlocal number
      number += 1
      server.stdin.write(json.dumps({"jsonrpc": "2.0", "id": number,
                                     "method": method,
                                     "params": params}) + "\n")
      server.stdin.flush()
      return json.loads(server.stdout.readline())

   def call(name: str, inputs: dict) -> tuple:
      result = request("tools/call", name=name, arguments=inputs)["result"]
      return result["isError"], result["content"][0]["text"]

   request("initialize", protocolVersion="2025-06-18")
   tools = request("tools/list")["result"]["tools"]
   check("lists only tools that need no yes", len(tools) == 15
         and "power" not in str([t["name"] for t in tools]))
   check("unknown method", "error" in request("nope"))
   for name, inputs in REFUSED:
      failed, text = call(name, inputs)
      check(f"refuses {name} {inputs}", failed, text)
   failed, text = call("open_app", {"name": "calculator"})
   check("opens an app", not failed and "Calculator" in text, text)
   check_windows(call)
   failed, text = call("close_window", {"name": "calculator"})
   check("closes a window", text.startswith("Closed"), text)
   check_folder(call)
   check_screenshot(call)
   server.stdin.close()
   check("exits cleanly", server.wait(5) == 0)
   return failures


if __name__ == "__main__":
   sys.exit(bool(main()))
