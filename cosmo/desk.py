"""Purpose: know what is on this PC, and do plain commands at once.

An agent takes about three seconds even for "pause". The few commands here
mean only one thing and are easy to undo, so they need no agent. Anything
less clear, such as a browser that would take its tabs along, is left to it.
"""
import difflib
import json
import re

import constants as C
import quick_tools
from here import part
from speech import plain

controls, desktop = part("controls"), part("desktop")

OPEN = re.compile(rf"{C.POLITE}(?:open|launch|start) ?(?:up )?(?:the |my )?"
                  rf"(?P<name>.+?)(?: app)?{C.POLITE_END}")
NAMED = re.compile(rf"{C.POLITE}(?:open|launch|start|close|switch to|go to) ?"
                   rf"(?:up )?(?:the |my )?(?P<name>.+?)"
                   rf"(?: app| window| tab)?{C.POLITE_END}")
SIMPLE = {action: re.compile(f"{C.POLITE}(?:{said}){C.POLITE_END}")
          for action, said in C.SIMPLE_COMMANDS.items()}


class Desk:
   """Purpose: hold the names of the installed apps and open windows."""

   def start(self):
      """Purpose: read the installed apps in the background."""
      if quick_tools.apps is None:
         quick_tools.apps = quick_tools.Apps()

   # ----- Commands that need no agent
   def command(self, text: str):
      """Purpose: return (action, app) if this is a plain command, or None.
      It must be the whole sentence. Numbers are lost in plain().
      """
      if re.search(r"\d", text):
         return None
      words = plain(text)
      for action, said in SIMPLE.items():
         if said.fullmatch(words):
            return action, ""
      found = OPEN.fullmatch(words)
      app = installed_app(found["name"]) if found else ""
      return ("open", app) if app else None

   def run(self, action: str, app: str) -> str:
      """Purpose: do it and return what to say; nothing if the agent must."""
      if action == "open":
         result = quick_tools.open_app(app)
         if result.startswith("Started"):
            return f"I started {app}, but its window isn't there yet."
         if "not in front" in result:
            return f"{app} is open, but I couldn't bring it to the front."
         return f"{app}'s open."
      if action in C.WINDOW_COMMANDS:
         return change_front(action)
      quick_tools.media(action)
      return "Okay."

   # ----- What helps to understand a request
   def about(self) -> str:
      """Purpose: describe the open windows for the agent, front first."""
      shown = []
      front = quick_tools.front()
      for window, title in list(quick_tools.windows().items())[:C.MOST_SHOWN]:
         line = quoted(title) + (" (in front)" if window == front else "")
         tabs = tabs_of(window)
         if len(tabs) > 1:
            line += f" with tabs {', '.join(quoted(tab) for tab in tabs)}"
         shown.append(line)
      return C.WINDOWS_NOTE.format("; ".join(shown)) if shown else ""

   def near(self, text: str) -> list:
      """Purpose: list names that sound like the unknown one in a request.
      Empty if there is no such name, or if it was heard well.
      """
      found = NAMED.fullmatch(plain(text))
      if not found or len(found["name"].split()) > C.NAME_WORDS or (
            found["name"].split()[0] in C.NO_NAMES):
         return []
      wanted = found["name"]
      names = {name: plain(name) for name in (*app_names(), *(
         part for window, title in quick_tools.windows().items()
         for part in (title, *tabs_of(window))))}
      if any(f" {wanted} " in f" {name} " for name in names.values()):
         return []
      alike = {name: likeness(wanted, said) for name, said in names.items()}
      return sorted((name for name in alike if alike[name] >= C.NEAR_LIKENESS),
                    key=alike.get, reverse=True)[:C.MOST_HINTS]


def app_names() -> list:
   """Purpose: list the installed apps, as far as they have been read."""
   ids = quick_tools.apps.ids if quick_tools.apps else {}
   return [name for name in ids if "uninstall" not in name.lower()]


def installed_app(wanted: str) -> str:
   """Purpose: return the one app with this name; "Chrome" is enough."""
   makers = ("", *(f"{maker} " for maker in C.APP_MAKERS))
   found = [name for name in app_names()
            if plain(name) in [maker + wanted for maker in makers]]
   return found[0] if len(found) == 1 else ""


def likeness(wanted: str, name: str) -> float:
   """Purpose: compare a heard name with a real one or one of its words."""
   wanted = wanted.replace(" ", "")
   return max((difflib.SequenceMatcher(None, wanted, part).ratio()
               for part in (name.replace(" ", ""), *name.split())
               if len(part) >= 4), default=0.0)


def tabs_of(window) -> list:
   """Purpose: name a terminal's tabs; its title shows only one of them."""
   if quick_tools.class_of(window) != C.TERMINAL_WINDOW:
      return []
   return controls.tab_names(window)


def quoted(title: str) -> str:
   """Purpose: shorten a title, and keep it from ending the note early."""
   title = re.sub(r"^[\u2190-\u2bff]\s*", "", title)     # a spinner or star
   return json.dumps(title[:C.TITLE_LETTERS], ensure_ascii=False)


def change_front(action: str) -> str:
   """Purpose: close or resize the window in front.
   Closing a browser or terminal can lose many tabs, so the agent decides.
   """
   window = quick_tools.front()
   title = quick_tools.windows().get(window)
   if not title:
      return ""
   if action != "close":
      desktop.place(window, action)
      return "Okay."
   if quick_tools.class_of(window) in C.TABBED_WINDOWS:
      return ""
   if quick_tools.shut(window):
      # ----- "Letter - Word": the app is named last. The agent hears it too
      return f"Closed {title.rsplit(' - ', 1)[-1]}."
   return "It's still open. It may be asking you to save."
