"""Purpose: give the one-step PC tools to an AI agent you already use.

Usage: python connect.py claude | codex | vscode | json
"json" prints the setting for Cursor, Windsurf, Gemini CLI and any other
MCP client, and changes nothing.
"""
import json
import subprocess
import sys

from agent_base import mcp_servers, program


def main(target: str) -> int:
   """Purpose: register the tools through the agent's own command."""
   # ----- Only the one-step tools. DeskDive allows one copy at a time, so
   # ----- registering it everywhere would lock the voice app out. Without
   # ----- "--app", tools that need a spoken yes are left out.
   command = [c for c in mcp_servers()["pc"] if c != "--app"]
   entry = {"command": command[0], "args": command[1:]}
   if target == "claude":
      run = [*program("claude"), "mcp", "add", "--scope", "user", "pc",
             "--", *command]
   elif target == "codex":
      run = [*program("codex"), "mcp", "add", "pc", "--", *command]
   elif target == "vscode":
      run = [*program("code"), "--add-mcp",
             json.dumps({"name": "pc", **entry})]
   elif target == "json":
      print(json.dumps({"mcpServers": {"pc": entry}}, indent=2))
      return 0
   else:
      print(__doc__)
      return 2
   return subprocess.run(run).returncode


if __name__ == "__main__":
   sys.exit(main(sys.argv[1] if len(sys.argv) == 2 else ""))
