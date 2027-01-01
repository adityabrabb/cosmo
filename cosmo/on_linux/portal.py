"""Purpose: use the keyboard and mouse and take screenshots on Wayland.

Programs ask the desktop's "portal" for this, and the desktop asks the user
in a window of its own, the first time. The permission is kept for later.
"""
import itertools
import os
import queue
import time
from pathlib import Path
from urllib.parse import unquote, urlparse

import constants as C
from on_linux import bus
from on_linux.keys import KEYS, symbol

DESKTOP = "org.freedesktop.portal.Desktop"
PATH = "/org/freedesktop/portal/desktop"
REMOTE = "org.freedesktop.portal.RemoteDesktop"
KEYBOARD_AND_MOUSE = "uint32 3"
UNTIL_REVOKED = "uint32 2"   # by the user, in the desktop's settings
PERMIT = C.RUNTIME_DIR/"keyboard_permit"
ANSWER_SECONDS = 60          # for the user to find and read the question
SHOT_SECONDS = 30
STEP, STEP_SECONDS = 20, 0.01    # some programs lose keys that come faster
REFUSED = ("the user did not allow Cosmo to {}; the desktop asked about it "
           "in a window of its own")
LEFT, RIGHT = 272, 273       # the numbers of Linux for the mouse buttons
DOWNWARDS = 0                # the portal's name for the usual wheel
WHEEL_STEPS = 5
FARTHEST = 300               # in one go; longer moves can get lost
MOVES, MOVE_SECONDS = 60, 0.01
CLICK_SECONDS = 0.05
ANY_LETTER = False
BY_USER = 1                  # any higher number is a failure
numbers = itertools.count(1)
_session = ""


def request(method: str, what: str, seconds: float, *inputs: str,
            **options: str) -> dict:
   """Purpose: ask the portal, wait for its answer, and return that.
   what: what it lets us do, in case the user says no.
   """
   token = f"cosmo{next(numbers)}"
   options["handle_token"] = bus.quote(token)
   asker = bus.own_name()[1:].replace(".", "_")
   with bus.Answer(f"{PATH}/request/{asker}/{token}", "Response") as answer:
      bus.call(DESKTOP, PATH, method, *inputs, written(options))
      try:
         refused, found = answer.get(seconds)
      except queue.Empty:
         raise PermissionError(REFUSED.format(what)) from None
   if refused == BY_USER:
      raise PermissionError(REFUSED.format(what))
   if refused:
      raise OSError(f"the desktop could not let Cosmo {what} just now; "
                    "try once more")
   return found or {}


def written(options: dict) -> str:
   """Purpose: write options the way D-Bus takes them."""
   return "@a{sv} {%s}" % ", ".join(
      f"'{name}': <{option}>" for name, option in options.items())


def allowed() -> bool:
   """Purpose: tell whether that can be done without a question."""
   return bool(_session)


def session() -> str:
   """Purpose: return the permission to type and click; ask if needed."""
   global _session
   if _session:
      return _session
   what = "type and click"
   made = request(f"{REMOTE}.CreateSession", what, SHOT_SECONDS,
                  session_handle_token=bus.quote(f"cosmo{next(numbers)}"))
   handle = f"objectpath {bus.quote(made['session_handle'])}"
   options = {"types": KEYBOARD_AND_MOUSE, "persist_mode": UNTIL_REVOKED}
   if PERMIT.exists():
      options["restore_token"] = bus.quote(PERMIT.read_text())
   request(f"{REMOTE}.SelectDevices", what, SHOT_SECONDS, handle, **options)
   started = request(f"{REMOTE}.Start", what, ANSWER_SECONDS, handle, "''")
   keep(started.get("restore_token", ""))
   _session = handle
   return _session


def keep(permit: str):
   """Purpose: keep the permit, which works once, where only the user can
   read it.
   """
   PERMIT.unlink(missing_ok=True)
   if permit:
      with open(os.open(PERMIT, os.O_CREAT | os.O_WRONLY, 0o600),
                "w") as file:
         file.write(permit)


def send(sign: int, down: bool):
   """Purpose: press or release the key of one of X's symbols."""
   notify("KeyboardKeysym", f"int32 {sign}", f"uint32 {int(down)}")


def notify(what: str, *values: str):
   """Purpose: do one thing with the keyboard or the mouse."""
   global _session
   try:
      bus.call(DESKTOP, PATH, f"{REMOTE}.Notify{what}", session(),
               "@a{sv} {}", *values)
   except PermissionError:
      raise
   except OSError:
      _session = ""          # the user has ended it; the next key asks again
      raise


def tap(*names: str):
   """Purpose: press keys together and release them."""
   signs = [KEYS[name] for name in names]
   for sign in signs:
      send(sign, True)
   for sign in reversed(signs):
      send(sign, False)


def type_text(text: str):
   """Purpose: type letters that the user's keyboard has."""
   for i, letter in enumerate(text, 1):
      send(symbol(letter), True)
      send(symbol(letter), False)
      if i % STEP == 0:
         time.sleep(STEP_SECONDS)


def use_mouse(left: int, top: int, how: str, pointer):
   """Purpose: go to a place and click there or turn the wheel.
   pointer: tells where the mouse is, and the screen's size.
   """
   go_to(left, top, pointer)
   if how in ("scroll_up", "scroll_down"):
      steps = WHEEL_STEPS if how == "scroll_down" else -WHEEL_STEPS
      notify("PointerAxisDiscrete", f"uint32 {DOWNWARDS}", f"int32 {steps}")
      return
   button = RIGHT if how == "right_click" else LEFT
   for _ in range(2 if how == "double_click" else 1):
      for down in (1, 0):
         notify("PointerButton", f"int32 {button}", f"uint32 {down}")
         time.sleep(CLICK_SECONDS)


def go_to(left: int, top: int, pointer):
   """Purpose: move the mouse, and look where it is until it is there.
   A screen at 200% can double a move, so each goes only half of the way.
   """
   for _ in range(MOVES):
      x, y, _, _ = pointer()
      if abs(left - x) <= 1 and abs(top - y) <= 1:
         return
      across, down = (max(-FARTHEST, min(FARTHEST, way/2))
                      for way in (left - x, top - y))
      notify("PointerMotion", f"double {across}", f"double {down}")
      time.sleep(MOVE_SECONDS)
   raise RuntimeError("the mouse did not get there, so nothing was clicked")


def screenshot(path: Path):
   """Purpose: save a picture of the screen."""
   taken = request("org.freedesktop.portal.Screenshot.Screenshot",
                   "take screenshots", ANSWER_SECONDS, "''",
                   interactive="false")
   # ----- The desktop puts it where it likes
   found = Path(unquote(urlparse(taken["uri"]).path))
   path.write_bytes(found.read_bytes())
   found.unlink()
