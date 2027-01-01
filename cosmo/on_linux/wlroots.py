"""Purpose: use the keyboard and mouse and take screenshots on Sway,
Hyprland and others that let every program add a keyboard and a mouse.
"""
import os
import struct
import threading
import time
from pathlib import Path

from on_linux.wayland import Connection
from unix import quiet

ANY_LETTER = True            # its keyboard can have any letter on its keys
KEYBOARDS = "zwp_virtual_keyboard_manager_v1"
MICE = "zwlr_virtual_pointer_manager_v1"
CREATE, KEYMAP, KEY, MODIFIERS = 0, 0, 1, 2
MOVE_TO, BUTTON, FRAME, WHEEL = 1, 2, 4, 7
XKB_TEXT = 1                 # the one format there is for a keymap
ANYWHERE = 0                 # any screen, for a mouse
# ----- Where keys are, by Linux's numbers. Letters stay on the keys that
# ----- print something: some programs go by the place of Enter, not its name
NAMED = {"enter": (28, "Return"), "backspace": (14, "BackSpace"),
         "delete": (111, "Delete"), "control": (29, "Control_L"),
         "shift": (42, "Shift_L"), "insert": (110, "Insert")}
PRINTING = {**dict(zip("1234567890-=", range(2, 14))),
            **dict(zip("qwertyuiop[]", range(16, 28))),
            **dict(zip("asdfghjkl;'`", range(30, 42))),
            **dict(zip("\\zxcvbnm,./", range(43, 54))), " ": 57}
LETTERS = {"space": " "}     # the others are called what they print
MASKS = {"shift": 1, "control": 4}
XKB = 8                      # keymaps count from here
KEYMAP_TEXT = """xkb_keymap {
xkb_keycodes { minimum = 8; maximum = 255; %s };
xkb_types { include "complete" };
xkb_compatibility { include "complete" };
xkb_symbols { %s
modifier_map Shift { <K42> }; modifier_map Control { <K29> }; };
};"""
LEFT, RIGHT = 272, 273       # Linux's numbers for the mouse buttons
DOWNWARDS = 0
WHEEL_STEPS, STEP_SIZE = 5, 15
LEARN_SECONDS = 0.1          # for programs to notice a changed keyboard
CLICK_SECONDS = 0.05
STEP, STEP_SECONDS = 20, 0.01    # some programs lose keys that come faster
lock = threading.RLock()
_devices = None


class Devices:
   """Purpose: be a keyboard and a mouse."""

   def __init__(self):
      self.wayland = Connection()
      seat = self.wayland.bind("wl_seat")
      self.keyboard, self.mouse = (
         self.wayland.make(self.wayland.bind(name), CREATE, seat)
         for name in (KEYBOARDS, MICE))
      self.places = {}
      self.learn("av ")

   def learn(self, letters: str):
      """Purpose: put these letters on the keys, at most one on each."""
      if self.places and set(letters) <= set(self.places):
         return
      places = {each: PRINTING[each] for each in letters if each in PRINTING}
      free = [place for place in PRINTING.values()
              if place not in places.values()]
      places |= dict(zip([each for each in letters if each not in places],
                         free))
      keys = [*NAMED.values(),
              *((place, f"U{ord(each):04X}")
                for each, place in places.items())]
      data = (KEYMAP_TEXT % (
         " ".join(f"<K{place}> = {place + XKB};" for place, _ in keys),
         " ".join(f"key <K{place}> {{ [ {name} ] }};"
                  for place, name in keys))).encode() + b"\0"
      file = os.memfd_create("cosmo")
      try:
         os.write(file, data)
         self.wayland.send(self.keyboard, KEYMAP, XKB_TEXT, len(data),
                           file=file)
         self.wayland.wait()
      finally:
         os.close(file)
      self.places = places
      time.sleep(LEARN_SECONDS)

   def key(self, place: int, down: bool):
      """Purpose: press or release one key."""
      self.wayland.send(self.keyboard, KEY, now(), place, int(down))

   def hold(self, mask: int):
      """Purpose: tell which of Shift and Control are down."""
      self.wayland.send(self.keyboard, MODIFIERS, mask, 0, 0, 0)

   def point(self, method: int, *inputs):
      """Purpose: do one thing with the mouse."""
      self.wayland.send(self.mouse, method, now(), *inputs)
      self.wayland.send(self.mouse, FRAME)
      self.wayland.wait()


def now() -> int:
   """Purpose: return the time the way Wayland counts it."""
   return int(time.monotonic()*1000) & 0xffffffff


def session() -> Devices:
   """Purpose: return the keyboard and mouse, new ones if they are gone."""
   global _devices
   if _devices:
      try:
         _devices.wayland.wait()
         return _devices
      except OSError:
         _devices.wayland.close()
         _devices = None
   _devices = Devices()
   return _devices


def allowed() -> bool:
   """Purpose: tell whether it works without a question, as always here."""
   return True


def tap(*names: str):
   """Purpose: press keys together and release them."""
   with lock:
      devices = session()
      letters = {name: LETTERS.get(name, name) for name in names
                 if name not in NAMED}
      devices.learn("".join(letters.values()))
      places = [devices.places[letters[name]] if name in letters
                else NAMED[name][0] for name in names]
      held = 0
      for name, place in zip(names, places):
         devices.key(place, True)
         held |= MASKS.get(name, 0)
         devices.hold(held)
      for place in reversed(places):
         devices.key(place, False)
      devices.hold(0)
      devices.wayland.wait()


def type_text(text: str):
   """Purpose: type any letters, whatever the keyboard layout."""
   with lock:
      devices = session()
      for piece in pieces(text):
         devices.learn("".join(dict.fromkeys(piece)))
         for i, letter in enumerate(piece, 1):
            for down in (True, False):
               devices.key(devices.places[letter], down)
            if i % STEP == 0:
               devices.wayland.wait()
               time.sleep(STEP_SECONDS)
         devices.wayland.wait()
         time.sleep(LEARN_SECONDS)     # the programs read them now


def pieces(text: str):
   """Purpose: cut a text so that each piece fits on the keys."""
   piece = ""
   for letter in text:
      if len(set(piece + letter)) > len(PRINTING):
         yield piece
         piece = ""
      piece += letter
   if piece:
      yield piece


def use_mouse(left: int, top: int, how: str, pointer):
   """Purpose: go to a place and click there or turn the wheel.
   pointer: tells where the mouse is, and the screen's size.
   """
   with lock:
      devices = session()
      _, _, width, height = pointer()
      devices.point(MOVE_TO, left, top, width, height)
      if how in ("scroll_up", "scroll_down"):
         steps = WHEEL_STEPS if how == "scroll_down" else -WHEEL_STEPS
         # ----- A length has 8 bits behind its point
         devices.point(WHEEL, DOWNWARDS,
                       struct.pack("=i", steps*STEP_SIZE*256), steps)
         return
      button = RIGHT if how == "right_click" else LEFT
      for _ in range(2 if how == "double_click" else 1):
         for down in (1, 0):
            devices.point(BUTTON, button, down)
            time.sleep(CLICK_SECONDS)


def screenshot(path: Path):
   """Purpose: save a picture of the screen."""
   done = quiet("grim", str(path))
   if done.returncode:
      raise OSError("the screen could not be saved; is grim installed? "
                    f"{done.stderr.strip()[:200]}")
