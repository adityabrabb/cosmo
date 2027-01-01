"""Purpose: see and move the windows of a Linux desktop.

X11 has one way for all desktops. Wayland has none, so each desktop is
asked in its own way.
"""
import importlib
import os
import time
from pathlib import Path

import constants as C
from on_linux import entries
from on_linux.names import IS_TERMINAL

__all__ = ["ask_to_close", "class_of", "front", "is_of_app", "need_windows",
           "place", "program_in_front", "select_all", "show_desktop", "tap",
           "title_of", "to_front", "type_text", "windows"]

ON_WAYLAND = bool(os.environ.get("WAYLAND_DISPLAY"))
BACK_SECONDS = 5
SETTLE_SECONDS = 0.2         # for a program to notice what has changed
ONLY_ON_WAYLAND = "org.kde."  # what KDE's programs put before their name
MANAGERS = {"GNOME": "gnome", "KDE": "kde"}
# ----- These say that they are there, whatever the desktop is called
SMALL = {"SWAYSOCK": "sway", "HYPRLAND_INSTANCE_SIGNATURE": "hyprland"}
OTHER = ("this Wayland desktop does not let programs see or use other "
         "windows; GNOME, KDE, Sway, Hyprland and X11 do")


def _parts() -> tuple:
   """Purpose: return the modules for this desktop's windows and keys."""
   if not ON_WAYLAND:
      names = "xorg", "keys"
   elif small := next((SMALL[name] for name in SMALL if name in os.environ),
                      ""):
      names = small, "wlroots"
   else:
      here = os.environ.get("XDG_CURRENT_DESKTOP", "").split(":")
      names = (next((MANAGERS[name] for name in here if name in MANAGERS),
                    ""), "portal")
   return tuple(name and importlib.import_module(f"on_linux.{name}")
                for name in names)


manager, keys = _parts()


def need_windows():
   """Purpose: raise with the reason if windows cannot be used here."""
   if not manager:
      raise RuntimeError(OTHER)
   manager.need()


def can_see() -> bool:
   """Purpose: tell whether windows can be used here."""
   try:
      need_windows()
   except (OSError, RuntimeError):
      return False
   return True


def front():
   """Purpose: return the window the user is working in, or None."""
   return manager.front() if can_see() else None


def windows() -> dict:
   """Purpose: map every open window to its title, the front one first."""
   return {window: title for window, title in manager.windows().items()
           if title and title not in C.HIDDEN_WINDOWS} if can_see() else {}


def title_of(window) -> str:
   """Purpose: return a window's title."""
   return manager.title_of(window) if window else ""


def class_of(window) -> str:
   """Purpose: name the program of a window; any terminal is "terminal"."""
   names = manager.classes(window) if window else []
   if any(IS_TERMINAL.search(name) for name in names):
      return C.TERMINAL_WINDOW
   return names[-1].removeprefix(ONLY_ON_WAYLAND) if names else ""


def program_in_front() -> str:
   """Purpose: return the front window's program."""
   return class_of(front())


def is_of_app(window, title: str, name: str, app: str) -> bool:
   """Purpose: tell whether a window belongs to an installed app."""
   known = {Path(app).stem.lower(),
            entries.read(app).get("StartupWMClass", "").lower()} - {""}
   return title == name or bool(known & set(manager.classes(window)))


def to_front(window):
   """Purpose: ask for a window to be brought to the front."""
   manager.to_front(window)


def ask_to_close(window):
   """Purpose: do what the X button of a window does."""
   manager.ask_to_close(window)


def end(window):
   """Purpose: end a window's program by force."""
   manager.end(window)


def place(window, how: str):
   """Purpose: resize or snap one window."""
   manager.place(window, how)


def show_desktop():
   """Purpose: hide or bring back every window."""
   need_windows()
   manager.show_desktop()


def wait_for_permit():
   """Purpose: let Wayland ask the user whether this may use the keyboard.
   Its question comes to the front, so wait until their window is back.
   """
   if not ON_WAYLAND or keys.allowed():
      return
   window = front()
   keys.session()
   deadline = time.monotonic() + BACK_SECONDS
   while front() != window:
      if time.monotonic() > deadline:
         raise RuntimeError("the window changed, so nothing was typed")
      time.sleep(0.05)
   time.sleep(SETTLE_SECONDS)


def tap(*names: str):
   """Purpose: press keys together and release them."""
   wait_for_permit()
   keys.tap(*names)


def type_text(text: str):
   """Purpose: type any letters, whatever the keyboard layout.
   Where only keys that the keyboard has can be pressed, a text with other
   letters is pasted.
   """
   wait_for_permit()
   if not keys.ANY_LETTER and not text.isascii():
      manager.lend(text)
      time.sleep(SETTLE_SECONDS)
      keys.tap(*(("control", "shift", "v")
                 if program_in_front() == C.TERMINAL_WINDOW
                 else ("shift", "insert")))
   else:
      keys.type_text(text)


def click_at(left: int, top: int):
   """Purpose: click a place on the screen."""
   if ON_WAYLAND:
      importlib.import_module("on_linux.eyes").use_mouse(left, top, "click")
   else:
      keys.click_at(left, top)


def select_all():
   """Purpose: select everything in the box that has the keyboard."""
   tap("control", "a")
