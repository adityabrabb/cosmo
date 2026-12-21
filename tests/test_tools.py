"""Purpose: check the tool server's protocol and its refusals.

Usage: python tests/test_tools.py
Opens and closes Calculator. Needs no AI agent and no microphone.
"""
import json
import subprocess
import sys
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
failures = 0


def check(name: str, passed: bool, detail=""):
   """Purpose: print and count one result."""
   global failures
   failures += not passed
   line = f"{'PASS' if passed else 'FAIL'}  {name}  {detail}"
   print(line.encode("ascii", "replace").decode())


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
   failed, text = call("close_window", {"name": "calculator"})
   check("closes a window", text.startswith("Closed"), text)
   server.stdin.close()
   check("exits cleanly", server.wait(5) == 0)
   return failures


if __name__ == "__main__":
   sys.exit(bool(main()))
