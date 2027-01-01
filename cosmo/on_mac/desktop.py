"""Purpose: see and move the windows of a Mac.

A window goes by the number macOS gives it. Its title ends with the name
of its app, which macOS shows in the menu bar instead.
"""
from AppKit import (NSApplicationActivateIgnoringOtherApps,
                    NSApplicationActivationPolicyRegular,
                    NSRunningApplication, NSScreen)
from Quartz import (CGWindowListCopyWindowInfo, kCGNullWindowID,
                    kCGWindowLayer, kCGWindowListExcludeDesktopElements,
                    kCGWindowListOptionAll, kCGWindowListOptionOnScreenOnly,
                    kCGWindowNumber, kCGWindowOwnerPID)

import constants as C
from on_mac import ax, keys
from on_mac.keys import tap, type_text
from on_mac.names import IS_TERMINAL

__all__ = ["ask_to_close", "class_of", "front", "is_of_app", "need_windows",
           "place", "program_in_front", "select_all", "show_desktop", "tap",
           "title_of", "to_front", "type_text", "windows"]

NOT_ALLOWED = ("macOS does not let Cosmo use windows yet; the user must turn "
               "on Cosmo in System Settings, Privacy and Security, "
               "Accessibility")
REAL_WINDOWS = {"AXStandardWindow", "AXDialog", "AXSystemDialog"}
seen = {}                    # number of a window -> (process, the window)
before = {}                  # number of a window -> its place before a snap
hidden = []                  # the programs that show_desktop has hidden


def need_windows():
   """Purpose: raise with the reason if windows cannot be used here."""
   if not ax.trusted():
      ax.ask_permission()
      raise RuntimeError(NOT_ALLOWED)


# ----- What is there
def stack(minimized: bool) -> list:
   """Purpose: list (window number, process), the front one first."""
   which = kCGWindowListExcludeDesktopElements | (
      kCGWindowListOptionAll if minimized
      else kCGWindowListOptionOnScreenOnly)
   return [(window[kCGWindowNumber], window[kCGWindowOwnerPID])
           for window in CGWindowListCopyWindowInfo(which, kCGNullWindowID)
           if window[kCGWindowLayer] == 0]


def running(process: int):
   """Purpose: return what macOS knows about a running program, or None."""
   return NSRunningApplication.runningApplicationWithProcessIdentifier_(
      process)


def is_real(process: int) -> bool:
   """Purpose: tell whether a program is one with windows and a menu bar."""
   app = running(process)
   return bool(app) and (app.activationPolicy()
                         == NSApplicationActivationPolicyRegular)


def remember(process: int, window) -> int:
   """Purpose: note which window a number belongs to; return the number."""
   number = ax.number_of(window)
   if number:
      seen[number] = process, window
   return number


def front():
   """Purpose: return the window the user is working in, or None."""
   if not ax.trusted():
      return None
   for process in dict.fromkeys(owner for _, owner in stack(False)):
      app = ax.as_app(process)
      if ax.fact(app, "AXFrontmost"):
         window = ax.fact(app, "AXFocusedWindow")
         return remember(process, window) or None if window else None
   return None


def windows() -> dict:
   """Purpose: map every open window to its title, the front one first."""
   if not ax.trusted():
      return {}
   shown = stack(False)
   order = {number: i for i, (number, _) in enumerate(shown)}
   found = {}
   for process in dict.fromkeys(p for _, p in shown + stack(True)):
      if not is_real(process):
         continue
      for window in ax.fact(ax.as_app(process), "AXWindows") or ():
         number = remember(process, window)
         title = title_of(number)
         if (number and title not in C.HIDDEN_WINDOWS
               and ax.fact(window, "AXSubrole") in REAL_WINDOWS):
            found[number] = title
   # end for each program
   return dict(sorted(found.items(),
                      key=lambda pair: order.get(pair[0], len(order))))


def element(window):
   """Purpose: return the window that a number belongs to, or None."""
   return seen.get(window, (0, None))[1]


def process_of(window) -> int:
   """Purpose: return the process that a window belongs to, or 0."""
   return seen.get(window, (0, None))[0]


def title_of(window) -> str:
   """Purpose: return a window's title, with the name of its app."""
   thing = element(window)
   role = thing and ax.fact(thing, "AXRole")
   if not role:
      return ""              # it has closed
   title = ax.fact(thing, "AXTitle") or ""
   app = running(process_of(window))
   name = app and app.localizedName() or ""
   return title if name in title else f"{title} - {name}".lstrip(" -")


def class_of(window) -> str:
   """Purpose: name the program of a window; any terminal is "terminal"."""
   app = running(process_of(window)) if window else None
   if not app:
      return ""
   name = (app.bundleIdentifier()
           or str(app.executableURL().lastPathComponent())).lower()
   return C.TERMINAL_WINDOW if IS_TERMINAL.search(name) else name


def program_in_front() -> str:
   """Purpose: return the front window's program."""
   return class_of(front())


def is_of_app(window, title: str, name: str, app: str) -> bool:
   """Purpose: tell whether a window belongs to an installed app."""
   program = running(process_of(window))
   place = program and program.bundleURL()
   return title == name or bool(place) and place.path() == app


# ----- What can be done with it
def to_front(window):
   """Purpose: ask for a window to be brought to the front."""
   thing = element(window)
   if not thing:
      return
   ax.put(thing, "AXMinimized", False)
   ax.put(thing, "AXMain", True)
   ax.act(thing, "AXRaise")
   ax.put(ax.as_app(process_of(window)), "AXFrontmost", True)
   running(process_of(window)).activateWithOptions_(
      NSApplicationActivateIgnoringOtherApps)


def ask_to_close(window):
   """Purpose: do what the red button of a window does."""
   thing = element(window)
   button = thing and ax.fact(thing, "AXCloseButton")
   if not button:
      raise RuntimeError("this window has no close button")
   ax.act(button, "AXPress")


def place(window, how: str):
   """Purpose: resize or snap one window."""
   thing = element(window)
   if how == "minimize":
      ax.put(thing, "AXMinimized", True)
      return
   to_front(window)            # a minimized window comes back first
   if ax.fact(thing, "AXFullScreen"):
      ax.put(thing, "AXFullScreen", False)
   if how == "restore":
      if window in before:
         ax.move(thing, *before.pop(window))
      return
   now = ax.frame(*ax.facts(thing, ("AXPosition", "AXSize")))
   if now:
      left, top, right, bottom = now
      before.setdefault(window, (left, top, right - left, bottom - top))
   left, top, width, height = work_area()
   if how in ("left", "right"):
      width /= 2
      left += width if how == "right" else 0
   ax.move(thing, left, top, width, height)


def work_area() -> tuple:
   """Purpose: return left, top, width and height without menu and Dock."""
   screen = NSScreen.screens()[0]
   free = screen.visibleFrame()
   # ----- AppKit counts from the bottom, everything else from the top
   top = screen.frame().size.height - free.origin.y - free.size.height
   return free.origin.x, top, free.size.width, free.size.height


def show_desktop():
   """Purpose: hide or bring back every window."""
   need_windows()
   shown = [process for process in dict.fromkeys(p for _, p in stack(False))
            if is_real(process)]
   # ----- The one behind comes back first, so the order stays
   for process in shown or reversed(hidden):
      ax.put(ax.as_app(process), "AXHidden", bool(shown))
   hidden[:] = shown


def select_all():
   """Purpose: select everything in the box that has the keyboard.
   Command and A does nothing in an app without that menu command.
   """
   box = ax.fact(ax.as_app(process_of(front())), "AXFocusedUIElement")
   text = box and ax.fact(box, "AXValue")
   if not text or not ax.select(box, keys.units(text)):
      keys.tap("a", command=True)
