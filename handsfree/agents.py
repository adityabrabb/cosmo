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


def saved_agent() -> tuple:
   """Purpose: return the agent last switched to, and its model if chosen."""
   if C.AGENT_FILE.exists():
      name, _, model = C.AGENT_FILE.read_text(
         encoding="utf-8").strip().partition(" ")
      if name in installed():
         return name, model
   return configured(), ""


def save_agent(agent, model: str):
   """Purpose: start with this agent next time."""
   C.AGENT_FILE.write_text(f"{agent.NAME} {model}".strip(),
                           encoding="utf-8")


def choose_agent(log, on_reply=print, on_part=print):
   """Purpose: return the agent to start with."""
   name, model = saved_agent()
   if name in ("claude", "codex") and not online():
      log(f"no internet, so {name} cannot answer")
      name = "local"
   if name not in AGENTS:
      if C.AGENT not in ("auto", *AGENTS):
         raise RuntimeError(f"config.toml: no agent is called {C.AGENT}")
      raise RuntimeError("No AI yet: install Claude Code, Codex or Ollama")
   log(f"agent: {name}")
   agent = make_agent(name, log, on_reply, on_part)
   if name == "claude" and model:
      agent.chosen_model = model
   return agent


def make_agent(name: str, log, on_reply, on_part=print):
   """Purpose: create one agent."""
   agent = AGENTS[name](log, on_reply)
   agent.on_part = on_part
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
