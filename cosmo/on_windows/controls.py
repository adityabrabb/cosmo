"""Purpose: read and use the controls of a window by their names, through
Windows' own accessibility interface (UI Automation), the one screen
readers use.
"""
import ctypes
from ctypes import wintypes

import constants as C
from control import (CHECKBOX, DOCUMENT, DROPDOWN, FIELD, ITEM, LINK,
                     MENU_ITEM, OPTION, TAB, TEXT, UNKNOWN)
from control import BUTTON as A_BUTTON
from control import Control as AnyControl
from on_windows import com
from on_windows.desktop import (ENUM_WINDOWS, class_of, process_of,
                                select_all, user32)

# ----- Properties of a control, by Windows' numbers
CLASS_NAME, CONTROL, PASSWORD, VALUE = 30012, 30003, 30019, 30045
LABEL, ENABLED, HANDLE, OFFSCREEN = 30005, 30010, 30020, 30022
CAN_OPEN, CAN_PRESS, CAN_PICK, CAN_TICK = 30028, 30031, 30036, 30041
OPENED, PICKED, TICKED, DEFAULT_ACTION = 30070, 30079, 30086, 30100
NEEDED = (LABEL, CONTROL, CLASS_NAME, PASSWORD, ENABLED, HANDLE, CAN_OPEN,
          CAN_PRESS, CAN_PICK, CAN_TICK, OPENED, PICKED, TICKED,
          DEFAULT_ACTION, VALUE)
IS_NUMBER, IS_TEXT, IS_BOOL = 3, 8, 11
# ----- Patterns: what can be done to a control
PRESS, OPEN, PICK, TICK, DEFAULT = 10000, 10005, 10010, 10015, 10018
SCROLL, TEXT_PATTERN = 10017, 10014
BUTTON, COMBO, TAB_ITEM, EDIT = 50000, 50003, 50019, 50004
KINDS = {BUTTON: A_BUTTON, 50002: CHECKBOX, COMBO: DROPDOWN,
         EDIT: FIELD, 50030: DOCUMENT, 50005: LINK,
         50007: ITEM, 50011: MENU_ITEM, 50013: OPTION,
         TAB_ITEM: TAB, 50020: TEXT, 50024: ITEM, 50029: ITEM,
         50031: A_BUTTON, 50015: "slider", 50016: "number box",
         50006: "image", 50035: "column"}
CACHED = 12                  # reads a property fetched with the control
DESCENDANTS = 4
OWNER = 4
CLICK_MESSAGE = 0x00F5       # BM_CLICK, for classic Windows buttons
SELECT_MESSAGE = 0x00B1      # EM_SETSEL, for boxes that ignore Ctrl+A
MENU_CLASS = "#32768"
REAL_PIXELS = -4             # not the ones Windows scales for old programs
AUTOMATION = ("e22ad333-b25f-460c-83d0-0581107395c9",
              "34723aff-0c9d-49d0-9896-7ab52df8cd8a")
user32.GetWindow.restype = wintypes.HWND


class Variant(ctypes.Structure):
   """Purpose: match Windows' VARIANT, a value of any kind."""

   _fields_ = [("kind", ctypes.c_ushort), ("unused", ctypes.c_ushort*3),
               ("value", ctypes.c_void_p), ("more", ctypes.c_void_p)]


class Control(AnyControl):
   """Purpose: hold one control and what Windows says about it."""

   def __init__(self, element):
      self.element = element
      facts = {what: look_up(element, what, CACHED) for what in NEEDED}
      number = facts[CONTROL]
      self.facts = facts
      self.name = " ".join((facts[LABEL] or "").split())
      self.kind = KINDS.get(number, UNKNOWN)
      self.class_name = facts[CLASS_NAME] or ""
      self.value = facts[VALUE] or ""
      self.enabled = bool(facts[ENABLED])
      self.password = bool(facts[PASSWORD])
      if facts[CAN_TICK]:
         self.state = "on" if facts[TICKED] == 1 else "off"
      elif facts[CAN_PICK] and facts[PICKED]:
         self.state = "selected"
      self.field = self.kind in (FIELD, DOCUMENT) or (
         number == COMBO and not facts[CAN_OPEN])
      self.usable = self.enabled and (
         number == EDIT or any(facts[can] for can in (
            CAN_OPEN, CAN_PRESS, CAN_PICK, CAN_TICK, DEFAULT_ACTION)))

   def press(self):
      """Purpose: do what a click on this control would do."""
      facts = self.facts
      classic = "button" in self.class_name.lower()
      if facts[CONTROL] == BUTTON and classic and facts[HANDLE]:
         # ----- Pressing these the other way waits until the dialog closes
         user32.PostMessageW(wintypes.HWND(facts[HANDLE]), CLICK_MESSAGE,
                             0, 0)
      elif self.field:
         self.focus()
      elif facts[CAN_TICK]:
         self._use(TICK)
      elif facts[CAN_PICK]:
         self._use(PICK)
      elif facts[CAN_PRESS]:
         self._use(PRESS)
      elif facts[CAN_OPEN]:
         self._use(OPEN, 4 if facts[OPENED] == 1 else 3)
      else:
         self._use(DEFAULT, 4)

   def focus(self):
      """Purpose: let the keyboard go to this control."""
      com.call(self.element, 3)

   def scroll(self):
      """Purpose: bring it into view; raises if it does not scroll."""
      self._use(SCROLL)

   def select_all(self):
      """Purpose: select the text of this box, which has the keyboard."""
      select_all()
      if self.facts[HANDLE] and "edit" in self.class_name.lower():
         user32.PostMessageW(wintypes.HWND(self.facts[HANDLE]),
                             SELECT_MESSAGE, 0, -1)

   def box(self):
      """Purpose: return its place on the screen, or None."""
      user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(REAL_PIXELS))
      box = wintypes.RECT()
      try:
         com.call(self.element, 43, com.pointer(box))
      except OSError:
         return None
      return box.left, box.top, box.right, box.bottom

   def name_now(self) -> str:
      """Purpose: ask for the name again, in case it has changed."""
      return " ".join((look_up(self.element, LABEL) or "").split())

   def _use(self, pattern: int, slot=3):
      """Purpose: call one function of one of the control's patterns."""
      tool = ctypes.c_void_p()
      com.call(self.element, 16, ctypes.c_int(pattern), com.pointer(tool))
      if not tool:
         raise RuntimeError("it cannot be clicked by name")
      try:
         com.call(tool, slot)
      finally:
         com.release(tool)


class Reader:
   """Purpose: fetch the controls of a window and its open menus."""

   def __init__(self):
      com.start()
      self.controls = []
      self.automation = None

   def read(self, window, everything: bool):
      """Purpose: fill in the controls; everything adds the hidden ones."""
      self.automation = make_automation()
      for each in [*menus(window), window]:
         self._read(each, everything)

   def close(self):
      """Purpose: hand every control back to Windows."""
      com.release(*(c.element for c in self.controls), self.automation)
      self.controls, self.automation = [], None

   def _read(self, window, everything: bool):
      """Purpose: fetch all controls of one window in a single request."""
      root, wish, rule, found = (ctypes.c_void_p() for _ in range(4))
      try:
         com.call(self.automation, 6, wintypes.HWND(window),
                  com.pointer(root))
         com.call(self.automation, 20, com.pointer(wish))
         for what in NEEDED:
            com.call(wish, 3, ctypes.c_int(what))
         if everything:
            com.call(self.automation, 21, com.pointer(rule))
         else:
            com.call(self.automation, 23, ctypes.c_int(OFFSCREEN),
                     Variant(IS_BOOL), com.pointer(rule))
         com.call(root, 8, ctypes.c_int(DESCENDANTS), rule, wish,
                  com.pointer(found))
         count = ctypes.c_int()
         if found:
            com.call(found, 3, com.pointer(count))
         for i in range(min(count.value, C.MOST_CONTROLS)):
            element = ctypes.c_void_p()
            com.call(found, 4, ctypes.c_int(i), com.pointer(element))
            self.controls.append(Control(element))
      except OSError:
         pass                # a menu closed, or the window takes no part
      finally:
         com.release(found, rule, wish, root)


def make_automation():
   """Purpose: open UI Automation, which gives up on programs that hang."""
   automation = com.create(*AUTOMATION)
   try:
      for limit in (61, 63):           # to connect, and to answer
         com.call(automation, limit, wintypes.DWORD(C.ANSWER_MS))
   except BaseException:
      com.release(automation)
      raise
   return automation


def menus(front) -> list:
   """Purpose: find open menus and lists that float above a window."""
   found = []
   mine = process_of(front)

   def visit(window, _):
      handle = wintypes.HWND(window)
      if window == front or not user32.IsWindowVisible(handle):
         return True
      if process_of(window) == mine and (
            class_of(window) == MENU_CLASS
            or user32.GetWindow(handle, OWNER) == front):
         found.append(window)
      return True

   user32.EnumWindows(ENUM_WINDOWS(visit), 0)
   return found


def tab_names(window) -> list:
   """Purpose: name the tabs of any window, also one that is not in front."""
   com.start()
   automation = None
   root, rule, found = (ctypes.c_void_p() for _ in range(3))
   names = []
   try:
      automation = make_automation()
      com.call(automation, 6, wintypes.HWND(window), com.pointer(root))
      com.call(automation, 23, ctypes.c_int(CONTROL),
               Variant(IS_NUMBER, value=TAB_ITEM), com.pointer(rule))
      com.call(root, 6, ctypes.c_int(DESCENDANTS), rule, com.pointer(found))
      count = ctypes.c_int()
      if found:
         com.call(found, 3, com.pointer(count))
      for i in range(min(count.value, C.MOST_TABS)):
         element = ctypes.c_void_p()
         com.call(found, 4, ctypes.c_int(i), com.pointer(element))
         try:
            names.append(look_up(element, LABEL) or "")
         finally:
            com.release(element)
   except OSError:
      pass                   # the window closed, or takes no part
   finally:
      com.release(found, rule, root, automation)
   return [name for name in names if name]


class Box:
   """Purpose: describe what has the keyboard right now."""

   def __init__(self):
      com.start()
      self.kind = UNKNOWN
      self.name = ""
      self.label = ""
      self.password = False
      self.text = None       # None means it cannot be read
      automation = element = None
      try:
         automation = com.create("ff48dba4-60ef-4201-aa87-54103eef594e",
                                 "30cbe57d-d9d0-452a-ab13-7ac5ac4825ee")
         element = ctypes.c_void_p()
         com.call(automation, 8, com.pointer(element))
         if element:
            self.kind = KINDS.get(look_up(element, CONTROL), UNKNOWN)
            self.name = look_up(element, CLASS_NAME) or ""
            self.label = look_up(element, LABEL) or ""
            self.password = bool(look_up(element, PASSWORD))
            self.text = None if self.password else contents(element)
      except OSError:
         pass                # the window closed or does not take part
      finally:
         com.release(element, automation)


def look_up(element, what: int, slot=10):
   """Purpose: return one property of an element, or None."""
   found = Variant()
   com.call(element, slot, ctypes.c_int(what), com.pointer(found))
   if found.kind == IS_TEXT:
      return take_string(found.value)
   if found.kind == IS_NUMBER:
      return ctypes.c_int((found.value or 0) & 0xFFFFFFFF).value
   if found.kind == IS_BOOL:
      return bool((found.value or 0) & 0xFFFF)
   return None


def contents(element):
   """Purpose: return an element's text, or None if it has none to give."""
   pattern = ctypes.c_void_p()
   com.call(element, 16, ctypes.c_int(TEXT_PATTERN), com.pointer(pattern))
   if not pattern:
      return look_up(element, VALUE)
   reader, area = ctypes.c_void_p(), ctypes.c_void_p()
   text = ctypes.c_void_p()
   interface = com.identity("32eba289-3583-42c9-9c59-3b6d9a1e9b6a")
   try:
      com.call(pattern, 0, com.pointer(interface), com.pointer(reader))
      com.call(reader, 7, com.pointer(area))
      com.call(area, 12, ctypes.c_int(-1), com.pointer(text))
      return take_string(text.value)
   finally:
      com.release(area, reader, pattern)


def take_string(address) -> str:
   """Purpose: copy a Windows string and free the original."""
   if not address:
      return ""
   oleaut32 = ctypes.WinDLL("oleaut32")
   oleaut32.SysStringLen.argtypes = [ctypes.c_void_p]
   oleaut32.SysFreeString.argtypes = [ctypes.c_void_p]
   text = ctypes.wstring_at(address, oleaut32.SysStringLen(address))
   oleaut32.SysFreeString(address)
   return text
