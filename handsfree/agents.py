"""Purpose: pick the AI agent that answers."""
import shutil

import constants as C
from agent_base import online
from agent_claude import ClaudeAgent
from agent_command import CodexAgent, CustomAgent, OpenCodeAgent
from agent_local import LocalAgent

AGENTS = {a.NAME: a for a in (ClaudeAgent, CodexAgent, OpenCodeAgent,
                              LocalAgent, CustomAgent)}
PROGRAMS = {"claude": "claude", "codex": "codex", "opencode": "opencode",
            "local": "ollama"}


def installed() -> list:
   """Purpose: list the agents this PC has, the preferred one first."""
   names = [name for name, file in PROGRAMS.items() if shutil.which(file)]
   return (["custom"] if C.CUSTOM_COMMAND else []) + names


def configured() -> str:
   """Purpose: return the agent of config.toml, or the first installed."""
   return C.AGENT if C.AGENT != "auto" else (installed() or [""])[0]


def saved_agent() -> str:
   """Purpose: return the agent last switched to, or the configured one."""
   if C.AGENT_FILE.exists():
      name = C.AGENT_FILE.read_text(encoding="utf-8").strip()
      if name in installed():
         return name
   return configured()


def choose_agent(log, on_reply=print):
   """Purpose: return the agent to start with."""
   name = saved_agent()
   if name in ("claude", "codex") and not online():
      log(f"no internet, so {name} cannot answer")
      name = "local"
   if name not in AGENTS:
      raise RuntimeError("Install Claude Code, Codex, OpenCode or Ollama, "
                         "or set custom_command in config.toml")
   log(f"agent: {name}")
   return make_agent(name, log, on_reply)


def make_agent(name: str, log, on_reply):
   """Purpose: create one agent."""
   agent = AGENTS[name](log, on_reply)
   # ----- The model in config.toml belongs to the agent chosen there
   agent.chosen_model = C.MODEL if name == configured() else ""
   return agent


def obstacle(name: str) -> str:
   """Purpose: say why an agent cannot be used now; empty if it can."""
   spoken = C.AGENT_NAMES[name][0]
   if name not in installed():
      return f"I can't, {spoken} is not set up on this PC."
   if name in ("claude", "codex") and not online():
      return f"I can't, {spoken} needs the internet."
   return ""


def choices() -> str:
   """Purpose: name every agent the user can switch to."""
   names = [C.AGENT_NAMES[name][0] for name in installed()]
   return " or ".join(filter(None, [", ".join(names[:-1]), names[-1]]))
