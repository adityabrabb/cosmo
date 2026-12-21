"""Purpose: pick the AI agent that answers."""
import shutil

import constants as C
from agent_base import online
from agent_claude import ClaudeAgent
from agent_command import CodexAgent, CustomAgent, OpenCodeAgent
from agent_local import LocalAgent

AGENTS = {a.NAME: a for a in (ClaudeAgent, CodexAgent, OpenCodeAgent,
                              LocalAgent, CustomAgent)}


def choose_agent(log, on_reply=print):
   """Purpose: return the configured agent, or the first one installed."""
   name = C.AGENT
   if name == "auto":
      installed = [n for n in ("claude", "codex", "opencode")
                   if shutil.which(n)]
      installed += ["local"] if shutil.which("ollama") else []
      name = "custom" if C.CUSTOM_COMMAND else (installed or [""])[0]
   if name in ("claude", "codex") and not online():
      log(f"no internet, so {name} cannot answer")
      name = "local"
   if name not in AGENTS:
      raise RuntimeError("Install Claude Code, Codex, OpenCode or Ollama, "
                         "or set custom_command in config.toml")
   log(f"agent: {name}")
   return AGENTS[name](log, on_reply)
