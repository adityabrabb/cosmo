"""Purpose: see and move the windows of Hyprland, by asking it with hyprctl."""
import json
import os
import signal

from unix import quiet

HIDDEN = "special:cosmo"     # a workspace that nobody sees
EMPTY = "name:desktop"       # one without windows
DONE = "ok"


def ask(kind: str):
   """Purpose: return one of Hyprland's lists."""
   done = quiet("hyprctl", "-j", kind)
   try:
      return json.loads(done.stdout)
   except ValueError:
      raise OSError("Hyprland did not answer: "
                    f"{(done.stdout + done.stderr).strip()[:200]}") from None


def order(name: str, *inputs: str):
   """Purpose: give Hyprland one order."""
   done = quiet("hyprctl", "dispatch", name, " ".join(inputs))
   if done.stdout.strip() != DONE:
      raise OSError(f"Hyprland refused: {done.stdout.strip()[:200]}")


def facts() -> list:
   """Purpose: return what Hyprland says about each window, the front
   first.
   """
   return sorted((each for each in ask("clients") if each["mapped"]),
                 key=lambda each: each["focusHistoryID"])


def need():
   """Purpose: raise with the reason if windows cannot be used here."""
   ask("version")


def fact(window, name: str, otherwise):
   """Purpose: return one fact about a window, if it is still open."""
   return next((each[name] for each in facts() if each["address"] == window),
               otherwise)


def front():
   """Purpose: return the window the user is working in, or None."""
   return ask("activewindow").get("address")


def windows() -> dict:
   """Purpose: map every open window to its title, the front one first."""
   return {each["address"]: each["title"] for each in facts()}


def title_of(window) -> str:
   """Purpose: return a window's title."""
   return fact(window, "title", "")


def classes(window) -> list:
   """Purpose: return the names a program gives its window."""
   return [name.lower() for name in (fact(window, "initialClass", ""),
                                     fact(window, "class", "")) if name]


def process_of(window) -> int:
   """Purpose: return the number of a window's program, or 0."""
   return fact(window, "pid", 0)


def areas(window) -> list:
   """Purpose: return left, top, width and height of a window; Hyprland
   knows nothing else, and programs draw no shadows there.
   """
   corner, size = fact(window, "at", None), fact(window, "size", None)
   return [[*corner, *size]] if corner and size else []


def pointer() -> tuple:
   """Purpose: return where the mouse is, and the screen's size."""
   screens = ask("monitors")
   if min(min(each["x"], each["y"]) for each in screens) < 0:
      raise OSError("a screen lies left of or above Hyprland's corner 0x0")
   sizes = [inside(each) for each in screens]
   mouse = ask("cursorpos")
   return (mouse["x"], mouse["y"],
           max(each["x"] + width for each, (width, _) in zip(screens, sizes)),
           max(each["y"] + height
               for each, (_, height) in zip(screens, sizes)))


def inside(screen: dict) -> tuple:
   """Purpose: return a screen's size in Hyprland's own steps."""
   size = (round(screen["width"]/screen["scale"]),
           round(screen["height"]/screen["scale"]))
   # ----- An odd number means that the screen stands on its side
   return size[::-1] if screen["transform"] % 2 else size


def to_front(window):
   """Purpose: bring a window to the front, also a hidden one."""
   if fact(window, "workspace", {}).get("name") == HIDDEN:
      here = ask("activeworkspace")["id"]
      order("movetoworkspacesilent", f"{here},address:{window}")
   order("focuswindow", f"address:{window}")


def ask_to_close(window):
   """Purpose: do what the X button of a window does."""
   order("closewindow", f"address:{window}")


def end(window):
   """Purpose: end a window's program by force."""
   os.kill(process_of(window), signal.SIGKILL)


def place(window, how: str):
   """Purpose: resize or snap one window."""
   this = f"address:{window}"
   if how == "minimize":
      order("movetoworkspacesilent", f"{HIDDEN},{this}")
      return
   to_front(window)
   full = bool(fact(window, "fullscreen", 0))
   if full != (how == "maximize"):
      order("fullscreen", "1")     # 1 leaves the bars, and it toggles
   if how not in ("left", "right"):
      return
   screen = next(each for each in ask("monitors") if each["focused"])
   width, height = inside(screen)
   left, top, right, bottom = screen["reserved"]
   half = (width - left - right)//2
   order("setfloating", this)
   order("resizewindowpixel", f"exact {half} {height - top - bottom},{this}")
   order("movewindowpixel", "exact", str(
      screen["x"] + left + (half if how == "right" else 0)),
      f"{screen['y'] + top},{this}")


def show_desktop():
   """Purpose: go to a workspace without windows, or back from there."""
   here = ask("activeworkspace")["name"]
   order("workspace", "previous" if f"name:{here}" == EMPTY else EMPTY)
