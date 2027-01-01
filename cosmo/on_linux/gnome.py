"""Purpose: see and move GNOME's windows on Wayland, through the small
extension in gnome_extension, which install.sh adds to GNOME.
"""
import json

from on_linux import bus

SHELL = "org.gnome.Shell"
PATH = "/io/github/adityabrabb/cosmo/Windows"
WINDOWS = "io.github.adityabrabb.cosmo.Windows"
MISSING = ("GNOME does not run Cosmo's extension yet; the user must sign out "
           "and in again once after installing. If that does not help, they "
           "can run install.sh again")


def ask(method: str, *inputs: str) -> list:
   """Purpose: call the extension."""
   return bus.call(SHELL, PATH, f"{WINDOWS}.{method}", *inputs)


def facts() -> list:
   """Purpose: return what GNOME says about each window, the front first."""
   return json.loads(ask("List")[0])


def need():
   """Purpose: raise with the reason if windows cannot be used here."""
   try:
      ask("List")
   except OSError as error:
      raise RuntimeError(MISSING) from error


def fact(window, name: str, otherwise):
   """Purpose: return one fact about a window, if it is still open."""
   return next((each[name] for each in facts() if each["id"] == window),
               otherwise)


def front():
   """Purpose: return the window the user is working in, or None."""
   return next((each["id"] for each in facts() if each["front"]), None)


def windows() -> dict:
   """Purpose: map every open window to its title, the front one first."""
   return {each["id"]: each["title"] for each in facts()}


def title_of(window) -> str:
   """Purpose: return a window's title."""
   return fact(window, "title", "")


def classes(window) -> list:
   """Purpose: return the names a program gives its window."""
   return [name.lower() for name in fact(window, "names", []) if name]


def process_of(window) -> int:
   """Purpose: return the number of a window's program, or 0."""
   return fact(window, "process", 0)


def corner(window) -> tuple:
   """Purpose: return where a window begins; programs cannot know that."""
   return tuple(fact(window, "whole", [0, 0])[:2])


def frame(window) -> tuple:
   """Purpose: return left, top, right and bottom of a window."""
   left, top, width, height = fact(window, "frame", [0, 0, 0, 0])
   return left, top, left + width, top + height


def pointer() -> tuple:
   """Purpose: return where the mouse is, and the screen's size."""
   return tuple(ask("Pointer")[0])


def to_front(window):
   """Purpose: ask for a window to be brought to the front."""
   ask("Front", f"uint64 {window}")


def ask_to_close(window):
   """Purpose: do what the X button of a window does."""
   ask("Close", f"uint64 {window}")


def end(window):
   """Purpose: end a window's program by force."""
   ask("End", f"uint64 {window}")


def place(window, how: str):
   """Purpose: resize or snap one window."""
   ask("Place", f"uint64 {window}", bus.quote(how))


def lend(text: str):
   """Purpose: put a text on the clipboard for a moment."""
   ask("Lend", bus.quote(text))


def show_desktop():
   """Purpose: hide or bring back every window."""
   ask("ShowDesktop")
