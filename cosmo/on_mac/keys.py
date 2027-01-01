"""Purpose: press keys, type any letter and click on a Mac."""
import time

from Quartz import (CGEventCreate, CGEventCreateKeyboardEvent,
                    CGEventCreateMouseEvent, CGEventGetLocation,
                    CGEventKeyboardSetUnicodeString, CGEventPost,
                    CGEventSetFlags, CGWarpMouseCursorPosition,
                    kCGEventFlagMaskCommand, kCGEventLeftMouseDown,
                    kCGEventLeftMouseUp, kCGEventMouseMoved, kCGHIDEventTap,
                    kCGMouseButtonLeft)

KEYS = {"enter": 36, "backspace": 51, "delete": 117, "a": 0}
MOST_LETTERS = 20            # that fit in one key press
ARRIVE_SECONDS = 0.05        # for a program to notice where the mouse is
STEP_SECONDS = 0.01          # some programs lose keys that come faster


def tap(name: str, command=False):
   """Purpose: press and release a key, with the command key if asked."""
   for down in (True, False):
      event = CGEventCreateKeyboardEvent(None, KEYS[name], down)
      # ----- Also without: a key the user holds would join in
      CGEventSetFlags(event, kCGEventFlagMaskCommand if command else 0)
      CGEventPost(kCGHIDEventTap, event)


def type_text(text: str):
   """Purpose: type any letters, whatever the keyboard layout."""
   for piece in pieces(text):
      for down in (True, False):
         event = CGEventCreateKeyboardEvent(None, 0, down)
         CGEventSetFlags(event, 0)
         CGEventKeyboardSetUnicodeString(event, units(piece), piece)
         CGEventPost(kCGHIDEventTap, event)
      time.sleep(STEP_SECONDS)


def units(text: str) -> int:
   """Purpose: count letters as macOS does; an emoji is two."""
   return len(text.encode("utf-16-le"))//2


def pieces(text: str):
   """Purpose: cut a text into parts that fit in one key press."""
   part = ""
   for letter in text:
      if units(part + letter) > MOST_LETTERS:
         yield part
         part = ""
      part += letter
   if part:
      yield part


def click_at(x: float, y: float):
   """Purpose: click a place on the screen and put the mouse back."""
   before = CGEventGetLocation(CGEventCreate(None))
   for kind, seconds in ((kCGEventMouseMoved, ARRIVE_SECONDS),
                         (kCGEventLeftMouseDown, 0),
                         (kCGEventLeftMouseUp, STEP_SECONDS)):
      CGEventPost(kCGHIDEventTap, CGEventCreateMouseEvent(
         None, kind, (x, y), kCGMouseButtonLeft))
      time.sleep(seconds)
   CGWarpMouseCursorPosition(before)
