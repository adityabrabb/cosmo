"""Purpose: see and move the windows of Linux's X11 desktops.

The window managers agreed on a set of messages for this, whose names
begin with _NET.
"""
import os
from pathlib import Path

import constants as C
from on_linux import entries, x11
from on_linux.keys import tap, type_text
from on_linux.names import IS_TERMINAL
from on_linux.x11 import look_up, tell_manager

__all__ = ["ask_to_close", "class_of", "front", "is_of_app", "need_windows",
           "place", "program_in_front", "select_all", "show_desktop", "tap",
           "title_of", "to_front", "type_text", "windows"]

REMOVE, ADD = 0, 1
# ----- Which of left, top, width and height are given, and by a pager
PLACE_AND_SIZE = 0b1111 << 8 | x11.FROM_PAGER << 12
NORMAL, DIALOG = "_NET_WM_WINDOW_TYPE_NORMAL", "_NET_WM_WINDOW_TYPE_DIALOG"
WAYLAND = ("this desktop runs on Wayland, which does not let programs see or "
           "use other windows; the user can choose an X11 or Xorg session "
           "when signing in")


def need_windows():
   """Purpose: raise with the reason if windows cannot be used here."""
   if os.environ.get("WAYLAND_DISPLAY"):
      raise RuntimeError(WAYLAND)
   x11.connection()


def can_see() -> bool:
   """Purpose: tell whether windows can be used here."""
   try:
      need_windows()
   except (OSError, RuntimeError):
      return False
   return True


def front():
   """Purpose: return the window the user is working in, or None."""
   found = can_see() and look_up(x11.root(), "_NET_ACTIVE_WINDOW")
   return found[0] or None if found else None


def title_of(window) -> str:
   """Purpose: return a window's title."""
   title = window and (look_up(window, "_NET_WM_NAME")
                       or look_up(window, "WM_NAME"))
   return title.decode(errors="replace") if title else ""


def classes(window) -> list:
   """Purpose: return the two names a program gives its window."""
   found = window and look_up(window, "WM_CLASS")
   return found.decode(errors="replace").lower().split("\0")[:2] if (
      found) else []


def class_of(window) -> str:
   """Purpose: name the program of a window; any terminal is "terminal"."""
   names = classes(window)
   if any(IS_TERMINAL.search(name) for name in names):
      return C.TERMINAL_WINDOW
   return names[-1] if names else ""


def program_in_front() -> str:
   """Purpose: return the front window's program."""
   return class_of(front())


def windows() -> dict:
   """Purpose: map every open window to its title, the front one first."""
   if not can_see():
      return {}
   top = x11.root()
   listed = (look_up(top, "_NET_CLIENT_LIST_STACKING")
             or look_up(top, "_NET_CLIENT_LIST") or [])
   normal, dialog = x11.atom(NORMAL), x11.atom(DIALOG)
   skipped = x11.atom("_NET_WM_STATE_SKIP_TASKBAR")
   found = {}
   for window in reversed(listed):
      title = title_of(window)
      kinds = look_up(window, "_NET_WM_WINDOW_TYPE") or [normal]
      state = look_up(window, "_NET_WM_STATE") or []
      # ----- Not panels and docks, nor what its program keeps to itself
      real = dialog in kinds or normal in kinds and skipped not in state
      if title and title not in C.HIDDEN_WINDOWS and real:
         found[window] = title
   return found


def is_of_app(window, title: str, name: str, app: str) -> bool:
   """Purpose: tell whether a window belongs to an installed app."""
   known = {Path(app).stem.lower(),
            entries.read(app).get("StartupWMClass", "").lower()} - {""}
   return title == name or bool(known & set(classes(window)))


def to_front(window):
   """Purpose: ask for a window to be brought to the front."""
   tell_manager(window, "_NET_ACTIVE_WINDOW", x11.FROM_PAGER, 0, 0)


def ask_to_close(window):
   """Purpose: do what the X button of a window does."""
   tell_manager(window, "_NET_CLOSE_WINDOW", 0, x11.FROM_PAGER)


def fill_screen(window, how: int):
   """Purpose: maximize a window (ADD), or end that (REMOVE)."""
   tell_manager(window, "_NET_WM_STATE", how,
                x11.atom("_NET_WM_STATE_MAXIMIZED_VERT"),
                x11.atom("_NET_WM_STATE_MAXIMIZED_HORZ"), x11.FROM_PAGER)


def place(window, how: str):
   """Purpose: resize or snap one window."""
   if how == "minimize":
      with x11.display() as opened:
         x11.xlib.XIconifyWindow(opened, window,
                                 x11.xlib.XDefaultScreen(opened))
      return
   to_front(window)            # a minimized window comes back first
   fill_screen(window, ADD if how == "maximize" else REMOVE)
   if how not in ("left", "right"):
      return
   # ----- The first four numbers are for the first workspace
   left, top, width, height = look_up(x11.root(), "_NET_WORKAREA")[:4]
   edges = look_up(window, "_NET_FRAME_EXTENTS") or [0, 0, 0, 0]
   half = width//2
   tell_manager(window, "_NET_MOVERESIZE_WINDOW", PLACE_AND_SIZE,
                left + (half if how == "right" else 0), top,
                half - edges[0] - edges[1], height - edges[2] - edges[3])


def show_desktop():
   """Purpose: hide or bring back every window."""
   need_windows()
   now = look_up(x11.root(), "_NET_SHOWING_DESKTOP") or [0]
   tell_manager(x11.root(), "_NET_SHOWING_DESKTOP", int(not now[0]))


def select_all():
   """Purpose: select everything in the box that has the keyboard."""
   tap("control", "a")
