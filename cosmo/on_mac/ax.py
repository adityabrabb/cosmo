"""Purpose: ask other programs about their windows and controls through
Accessibility, the interface that VoiceOver uses.

A thing is a window, a button and so on; its facts go by names like
AXTitle. A thing that has gone, or a program that hangs, gives None.
"""
import ctypes

import objc
from ApplicationServices import (
   AXIsProcessTrusted, AXIsProcessTrustedWithOptions,
   AXUIElementCopyActionNames, AXUIElementCopyAttributeValue,
   AXUIElementCopyMultipleAttributeValues, AXUIElementCreateApplication,
   AXUIElementCreateSystemWide, AXUIElementIsAttributeSettable,
   AXUIElementPerformAction, AXUIElementSetAttributeValue,
   AXUIElementSetMessagingTimeout, AXValueCreate, AXValueGetType,
   AXValueGetValue, AXValueRef, kAXErrorCannotComplete, kAXErrorSuccess,
   kAXTrustedCheckOptionPrompt, kAXValueAXErrorType, kAXValueCFRangeType,
   kAXValueCGPointType, kAXValueCGSizeType)
from Foundation import NSBundle

ONLY_FRONT_WINDOW = 1
PATIENCE_SECONDS = 1.0       # with a program that does not answer
trusted = AXIsProcessTrusted
as_app = AXUIElementCreateApplication

# ----- Apple keeps this one to itself, but every window tool needs it: it
# ----- gives a window the number that the rest of macOS knows it by
_found = {}
_services = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices."
                        "framework/ApplicationServices")
objc.loadBundleFunctions(
   NSBundle.bundleWithIdentifier_("com.apple.ApplicationServices"), _found,
   [("_AXUIElementGetWindow", b"i^{__AXUIElement=}o^I")])
AXUIElementSetMessagingTimeout(AXUIElementCreateSystemWide(),
                               PATIENCE_SECONDS)


def ask_permission():
   """Purpose: let macOS show the user where to allow this."""
   AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt: True})


def fact(thing, name: str):
   """Purpose: return one fact about a thing, or None."""
   error, value = AXUIElementCopyAttributeValue(thing, name, None)
   return value if error == kAXErrorSuccess else None


def facts(thing, names: tuple) -> list:
   """Purpose: return many facts at once, which is much faster."""
   error, values = AXUIElementCopyMultipleAttributeValues(thing, names, 0,
                                                          None)
   if error != kAXErrorSuccess:
      return [None]*len(names)
   return [None if isinstance(value, AXValueRef)
           and AXValueGetType(value) == kAXValueAXErrorType else value
           for value in values]


def put(thing, name: str, value) -> bool:
   """Purpose: change a fact; tell whether the program agreed."""
   return AXUIElementSetAttributeValue(thing, name, value) == kAXErrorSuccess


def can_put(thing, name: str) -> bool:
   """Purpose: tell whether a fact may be changed."""
   error, able = AXUIElementIsAttributeSettable(thing, name, None)
   return error == kAXErrorSuccess and bool(able)


def actions(thing) -> list:
   """Purpose: list what can be done to a thing."""
   error, names = AXUIElementCopyActionNames(thing, None)
   return list(names) if error == kAXErrorSuccess else []


def act(thing, action: str) -> bool:
   """Purpose: do something to a thing; tell whether it worked.
   A program that opens a dialog answers only once that is closed, so no
   answer is no failure.
   """
   return AXUIElementPerformAction(thing, action) in (
      kAXErrorSuccess, kAXErrorCannotComplete)


def to_front(process: int) -> bool:
   """Purpose: bring a program forward; tell whether macOS agreed.
   Newer ways are refused to a program that is not in front itself.
   """
   number = (ctypes.c_uint32*2)()
   return not (_services.GetProcessForPID(process, number)
               or _services.SetFrontProcessWithOptions(number,
                                                       ONLY_FRONT_WINDOW))


def select(box, letters: int) -> bool:
   """Purpose: select the first letters of a text; tell if that worked."""
   whole = AXValueCreate(kAXValueCFRangeType, (0, letters))
   put(box, "AXSelectedTextRange", whole)
   chosen = fact(box, "AXSelectedText")
   return bool(chosen) and chosen == fact(box, "AXValue")


def number_of(window) -> int:
   """Purpose: return the number macOS gave a window, or 0."""
   error, number = _found["_AXUIElementGetWindow"](window, None)
   return number if error == kAXErrorSuccess else 0


def frame(place, size):
   """Purpose: turn AXPosition and AXSize into (left, top, right, bottom)."""
   if place is None or size is None:
      return None
   corner = AXValueGetValue(place, kAXValueCGPointType, None)[1]
   size = AXValueGetValue(size, kAXValueCGSizeType, None)[1]
   return (corner.x, corner.y, corner.x + size.width,
           corner.y + size.height)


def move(window, left: float, top: float, width: float, height: float):
   """Purpose: give a window a place and a size."""
   corner = AXValueCreate(kAXValueCGPointType, (left, top))
   size = AXValueCreate(kAXValueCGSizeType, (width, height))
   # ----- A window that is too big for the new place moves only once it
   # ----- has shrunk, and some grow only once there is room
   for name, value in (("AXSize", size), ("AXPosition", corner),
                       ("AXSize", size)):
      put(window, name, value)
