"""Purpose: see and move the windows of Hyprland, by asking it with hyprctl."""
import json
import os
import signal

from unix import quiet

HIDDEN = "special:cosmo"     # a workspace that nobody sees
EMPTY = "desktop"            # one without windows
DONE = "ok"
# ----- Hyprland takes orders in Lua if its settings are in Lua, as new ones
# ----- are. Each order is first as it was before, then in Lua
ORDERS = {
   "focus": ("focuswindow address:{window}",
             'hl.dsp.focus({{window="address:{window}"}})'),
   "close": ("closewindow address:{window}",
             'hl.dsp.window.close({{window="address:{window}"}})'),
   "send": ("movetoworkspacesilent {space},address:{window}",
            'hl.dsp.window.move({{window="address:{window}", '
            'workspace="{space}", follow=false}})'),
   "fill": ("fullscreen 1",
            'hl.dsp.window.fullscreen({{mode="maximized"}})'),
   "float": ("setfloating address:{window}",
             'hl.dsp.window.float({{window="address:{window}", '
             'action="enable"}})'),
   "resize": ("resizewindowpixel exact {x} {y},address:{window}",
              'hl.dsp.window.resize({{window="address:{window}", x={x}, '
              'y={y}}})'),
   "move": ("movewindowpixel exact {x} {y},address:{window}",
            'hl.dsp.window.move({{window="address:{window}", x={x}, '
            'y={y}}})'),
   "visit": ("workspace {space}", 'hl.dsp.focus({{workspace="{space}"}})')}


def ask(kind: str):
   """Purpose: return one of Hyprland's lists."""
   done = quiet("hyprctl", "-j", kind)
   try:
      return json.loads(done.stdout)
   except ValueError:
      raise OSError("Hyprland did not answer: "
                    f"{(done.stdout + done.stderr).strip()[:200]}") from None


def order(name: str, **inputs):
   """Purpose: give Hyprland one of the orders above."""
   try:
      lua = ask("status").get("configProvider") == "lua"
   except OSError:
      lua = False            # it is older than that question
   text = ORDERS[name][lua].format(**inputs)
   done = quiet("hyprctl", "dispatch", *([text] if lua
                                         else text.split(" ", 1)))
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
      order("send", window=window, space=ask("activeworkspace")["id"])
   order("focus", window=window)


def ask_to_close(window):
   """Purpose: do what the X button of a window does."""
   order("close", window=window)


def end(window):
   """Purpose: end a window's program by force."""
   os.kill(process_of(window), signal.SIGKILL)


def place(window, how: str):
   """Purpose: resize or snap one window."""
   if how == "minimize":
      order("send", window=window, space=HIDDEN)
      return
   to_front(window)
   if bool(fact(window, "fullscreen", 0)) != (how == "maximize"):
      order("fill")          # it toggles
   if how not in ("left", "right"):
      return
   screen = next(each for each in ask("monitors") if each["focused"])
   width, height = inside(screen)
   left, top, right, bottom = screen["reserved"]
   half = (width - left - right)//2
   order("float", window=window)
   order("resize", window=window, x=half, y=height - top - bottom)
   order("move", window=window, y=screen["y"] + top,
         x=screen["x"] + left + (half if how == "right" else 0))


def show_desktop():
   """Purpose: go to a workspace without windows, or back from there."""
   here = ask("activeworkspace")["name"]
   order("visit", space="previous" if here == EMPTY else f"name:{EMPTY}")
