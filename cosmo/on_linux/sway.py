"""Purpose: see and move the windows of Sway, by asking it with swaymsg."""
import json
import os
import signal

from unix import quiet

KEPT = "__i3_scratch"        # where Sway keeps hidden windows
TILED = "_cosmo_tiled"       # a mark on windows hidden out of the tiling
EMPTY = "desktop"            # a workspace without windows
WINDOWS = {"con", "floating_con"}


def ask(kind: str):
   """Purpose: return one of Sway's lists."""
   done = quiet("swaymsg", "--raw", "--type", kind)
   if done.returncode:
      raise OSError(f"Sway did not answer: {done.stderr.strip()[:200]}")
   return json.loads(done.stdout)


def tell(window, *orders: str):
   """Purpose: give Sway orders about one window."""
   order(*(f"[con_id={int(window)}] {each}" for each in orders))


def order(*orders: str):
   """Purpose: give Sway orders."""
   done = quiet("swaymsg", "--", "; ".join(orders))
   if done.returncode:
      raise OSError(f"Sway refused: {done.stdout.strip()[:200]}")


def found(thing: dict, kept=False):
   """Purpose: find the windows in a part of Sway's tree; those used last
   come first, and hidden ones are marked.
   """
   kept = kept or thing["name"] == KEPT
   inside = sorted(thing["nodes"] + thing["floating_nodes"],
                   key=lambda each: thing["focus"].index(each["id"])
                   if each["id"] in thing["focus"] else len(thing["focus"]))
   if thing["type"] in WINDOWS and thing.get("pid") and not inside:
      yield {**thing, "kept": kept}
   for each in inside:
      yield from found(each, kept)


def facts() -> list:
   """Purpose: return what Sway says about each window, the front first."""
   return sorted(found(ask("get_tree")),
                 key=lambda each: (not each["focused"], each["kept"]))


def need():
   """Purpose: raise with the reason if windows cannot be used here."""
   ask("get_version")


def fact(window) -> dict:
   """Purpose: return the facts about a window, if it is still open."""
   return next((each for each in facts() if each["id"] == window), {})


def front():
   """Purpose: return the window the user is working in, or None."""
   return next((each["id"] for each in facts() if each["focused"]), None)


def windows() -> dict:
   """Purpose: map every open window to its title, the front one first."""
   return {each["id"]: each["name"] or "" for each in facts()}


def title_of(window) -> str:
   """Purpose: return a window's title."""
   return fact(window).get("name") or ""


def classes(window) -> list:
   """Purpose: return the names a program gives its window."""
   known = fact(window)
   old = known.get("window_properties") or {}
   return [name.lower() for name in (old.get("instance"), old.get("class"),
                                     known.get("app_id")) if name]


def process_of(window) -> int:
   """Purpose: return the number of a window's program, or 0."""
   return fact(window).get("pid", 0)


def areas(window) -> list:
   """Purpose: return left, top, width and height of a window as the user
   sees it, and of all that its program draws, such as its shadow.
   """
   known = fact(window)
   if not known:
      return []
   outer, inner, drawn = (known[name] for name in ("rect", "window_rect",
                                                   "geometry"))
   left, top = outer["x"] + inner["x"], outer["y"] + inner["y"]
   width, height = inner["width"], inner["height"]
   return [[left, top, width, height],
           [left - drawn["x"], top - drawn["y"], width + 2*drawn["x"],
            height + 2*drawn["y"]]]


def pointer() -> tuple:
   """Purpose: return the screen's size. Sway keeps the mouse's place, which
   would come first, to itself.
   """
   screens = [each["rect"] for each in ask("get_outputs") if each["active"]]
   if min(min(each["x"], each["y"]) for each in screens) < 0:
      raise OSError("a screen lies left of or above Sway's corner 0 0")
   return (None, None, max(each["x"] + each["width"] for each in screens),
           max(each["y"] + each["height"] for each in screens))


def to_front(window):
   """Purpose: bring a window to the front, also a hidden one."""
   known = fact(window)
   tell(window, "focus")
   if TILED in known.get("marks", []):
      tell(window, "floating disable", f"unmark {TILED}")


def ask_to_close(window):
   """Purpose: do what the X button of a window does."""
   tell(window, "kill")


def end(window):
   """Purpose: end a window's program by force."""
   os.kill(process_of(window), signal.SIGKILL)


def place(window, how: str):
   """Purpose: resize or snap one window."""
   if how == "minimize":
      if fact(window).get("type") == "con":
         tell(window, f"mark --add {TILED}")
      tell(window, "move scratchpad")
      return
   to_front(window)
   tell(window, "fullscreen " + ("enable" if how == "maximize"
                                 else "disable"))
   if how not in ("left", "right"):
      return
   area = next(each["rect"] for each in ask("get_workspaces")
               if each["focused"])
   half = area["width"]//2
   left = area["x"] + (half if how == "right" else 0)
   tell(window, "floating enable",
        f"resize set width {half} px height {area['height']} px",
        f"move absolute position {left} px {area['y']} px")


def show_desktop():
   """Purpose: go to a workspace without windows, or back from there."""
   here = next(each["name"] for each in ask("get_workspaces")
               if each["focused"])
   order("workspace back_and_forth" if here == EMPTY
         else f"workspace {EMPTY}")
