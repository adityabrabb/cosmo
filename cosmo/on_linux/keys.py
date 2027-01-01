"""Purpose: press keys, type any letter and click on X11."""
import ctypes
import time
from ctypes import c_int, c_ubyte, c_uint, c_ulong, c_void_p

from on_linux.x11 import display, root, xlib

xtest = ctypes.CDLL("libXtst.so.6")
KEYS = {"enter": 0xff0d, "backspace": 0xff08, "delete": 0xffff,
        "control": 0xffe3, "shift": 0xffe1, "a": 0x61, "space": 0x20,
        "insert": 0xff63, "v": 0x76}
ANY_LETTER = True            # unused keys take those that it lacks
CORE_KEYBOARD = 0x100
CAPS_LOCK = 2
ANY_SCREEN = -1
LATIN = (range(0x20, 0x7f), range(0xa0, 0x100))
OTHER_LETTERS = 0x01000000   # X numbers them so, by their Unicode place
CLICK_SECONDS = 0.05
LEARN_SECONDS = 0.1          # for programs to notice a changed keyboard
STEP, STEP_SECONDS = 20, 0.01    # some programs lose keys that come faster

xtest.XTestFakeKeyEvent.argtypes = [c_void_p, c_uint, c_int, c_ulong]
xtest.XTestFakeMotionEvent.argtypes = [c_void_p, c_int, c_int, c_int, c_ulong]
xtest.XTestFakeButtonEvent.argtypes = [c_void_p, c_uint, c_int, c_ulong]
xlib.XQueryPointer.argtypes = [c_void_p, c_ulong] + [c_void_p]*7
xlib.XKeysymToKeycode.argtypes = [c_void_p, c_ulong]
xlib.XKeysymToKeycode.restype = c_ubyte
xlib.XkbKeycodeToKeysym.argtypes = [c_void_p, c_ubyte, c_uint, c_uint]
xlib.XkbKeycodeToKeysym.restype = c_ulong
xlib.XkbGetState.argtypes = [c_void_p, c_uint, c_void_p]
xlib.XDisplayKeycodes.argtypes = [c_void_p, c_void_p, c_void_p]
xlib.XChangeKeyboardMapping.argtypes = [c_void_p, c_int, c_int, c_void_p,
                                        c_int]


class State(ctypes.Structure):
   """Purpose: match Xlib's XkbStateRec."""

   _fields_ = [("group", c_ubyte), ("locked_group", c_ubyte),
               ("base_group", ctypes.c_ushort),
               ("latched_group", ctypes.c_ushort), ("mods", c_ubyte),
               ("base_mods", c_ubyte), ("latched_mods", c_ubyte),
               ("locked_mods", c_ubyte), ("rest", c_ubyte*16)]


def tap(*names: str):
   """Purpose: press keys together and release them."""
   with display() as opened:
      codes = [xlib.XKeysymToKeycode(opened, KEYS[name]) for name in names]
      for code in codes:
         xtest.XTestFakeKeyEvent(opened, code, 1, 0)
      for code in reversed(codes):
         xtest.XTestFakeKeyEvent(opened, code, 0, 0)


def click_at(x: float, y: float):
   """Purpose: click a place on the screen and put the mouse back."""
   with display() as opened:
      old_x, old_y, unused = c_int(), c_int(), c_ulong()
      ignored = ctypes.byref(unused)
      xlib.XQueryPointer(opened, root(), ignored, ignored,
                         ctypes.byref(old_x), ctypes.byref(old_y), ignored,
                         ignored, ignored)
      xtest.XTestFakeMotionEvent(opened, ANY_SCREEN, round(x), round(y), 0)
      for down in (1, 0):
         xtest.XTestFakeButtonEvent(opened, 1, down, 0)
         xlib.XSync(opened, 0)
         time.sleep(CLICK_SECONDS)     # GTK 4 misses a faster click
      xtest.XTestFakeMotionEvent(opened, ANY_SCREEN, old_x.value,
                                 old_y.value, 0)


def symbol(letter: str) -> int:
   """Purpose: return X's number for a letter."""
   place = ord(letter)
   return place if any(place in few for few in LATIN) else (
      OTHER_LETTERS | place)


def type_text(text: str):
   """Purpose: type any letters, whatever the keyboard layout.
   Letters it lacks are put on unused keys for a moment.
   """
   with display() as opened:
      state = State()
      xlib.XkbGetState(opened, CORE_KEYBOARD, ctypes.byref(state))
      known, spare = layout(opened, state.group)
      missing = sorted({symbol(letter) for letter in text} - set(known))
      if missing and not spare:
         raise RuntimeError("this keyboard has no unused key for "
                            f"{chr(missing[0] & 0xffffff)!r}")
      shift = xlib.XKeysymToKeycode(opened, KEYS["shift"])
      capitals = bool(state.locked_mods & CAPS_LOCK)
      pieces = list(chunks(text, set(missing), len(spare)))
      try:
         for piece, extra in pieces:
            borrowed = dict(zip(extra, spare))
            for sign, code in borrowed.items():
               put(opened, code, sign)
            if borrowed:
               xlib.XSync(opened, 0)
               time.sleep(LEARN_SECONDS)
            for i, letter in enumerate(piece, 1):
               sign = symbol(letter)
               code, shifted = ((borrowed[sign], False) if sign in borrowed
                                else known[sign])
               shifted ^= (capitals and letter.isalpha()
                           and sign not in borrowed)
               press(opened, code, shift if shifted else 0)
               if i % STEP == 0:
                  xlib.XSync(opened, 0)
                  time.sleep(STEP_SECONDS)
            # end for each letter
            if borrowed:
               xlib.XSync(opened, 0)
               time.sleep(LEARN_SECONDS)     # the programs read them now
         # end for each piece
      finally:
         if missing:
            for code in spare[:len(missing)]:
               put(opened, code, 0)


def layout(opened, group: int) -> tuple:
   """Purpose: return {symbol: (key, with shift)} and the unused keys."""
   low, high = c_int(), c_int()
   xlib.XDisplayKeycodes(opened, ctypes.byref(low), ctypes.byref(high))
   known, spare = {}, []
   for code in range(low.value, high.value + 1):
      signs = [xlib.XkbKeycodeToKeysym(opened, code, group, level)
               for level in (0, 1)]
      if not any(signs) and not xlib.XkbKeycodeToKeysym(opened, code, 0, 0):
         spare.append(code)
      for shifted, sign in enumerate(signs):
         if sign:
            known.setdefault(sign, (code, bool(shifted)))
   # end for each key
   return known, spare


def chunks(text: str, missing: set, most: int):
   """Purpose: yield (part of the text, extra symbols it needs), so that no
   part needs more extra keys than there are.
   """
   part, extra = "", []
   for letter in text:
      sign = symbol(letter)
      if sign in missing and sign not in extra:
         if len(extra) == most:
            yield part, extra
            part, extra = "", []
         extra.append(sign)
      part += letter
   yield part, extra


def put(opened, code: int, sign: int):
   """Purpose: put a symbol on a key; 0 empties it."""
   xlib.XChangeKeyboardMapping(opened, code, 2, (c_ulong*2)(sign, sign), 1)


def press(opened, code: int, shift: int):
   """Purpose: press one key, with the shift key if it is given."""
   if shift:
      xtest.XTestFakeKeyEvent(opened, shift, 1, 0)
   xtest.XTestFakeKeyEvent(opened, code, 1, 0)
   xtest.XTestFakeKeyEvent(opened, code, 0, 0)
   if shift:
      xtest.XTestFakeKeyEvent(opened, shift, 0, 0)
