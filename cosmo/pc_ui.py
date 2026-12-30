"""Purpose: read, click and fill in a window's controls by their names.

Windows tells screen readers what every button is called. Asking it takes
a fraction of a second, where a screenshot has to be sent and looked at.
Nothing here moves the mouse, and a risky button waits for a spoken yes.
"""
import ctypes
import re
import threading
import time
from ctypes import wintypes

import approval
import com
import constants as C
from pc_send import same, type_text, window_title
from pc_system import tap, user32
from screen_text import (CLASS_NAME, CONTROL, DOCUMENT, EDIT, IS_BOOL,
                         IS_NUMBER, LABEL, PASSWORD, TEXT, VALUE, Box,
                         Variant, look_up, program_in_front)

# ----- Properties of a control, by Windows' numbers
ENABLED, HANDLE, OFFSCREEN = 30010, 30020, 30022
CAN_OPEN, CAN_PRESS, CAN_PICK, CAN_TICK = 30028, 30031, 30036, 30041
OPENED, PICKED, TICKED, DEFAULT_ACTION = 30070, 30079, 30086, 30100
NEEDED = (LABEL, CONTROL, CLASS_NAME, PASSWORD, ENABLED, HANDLE, CAN_OPEN,
          CAN_PRESS, CAN_PICK, CAN_TICK, OPENED, PICKED, TICKED,
          DEFAULT_ACTION, VALUE)
# ----- Patterns: what can be done to a control
PRESS, OPEN, PICK, TICK, DEFAULT = 10000, 10005, 10010, 10015, 10018
SCROLL = 10017
BUTTON, CHECKBOX, COMBO, TAB = 50000, 50002, 50003, 50019
KINDS = {BUTTON: "button", CHECKBOX: "checkbox", COMBO: "dropdown",
         EDIT: "text box", DOCUMENT: "document", 50005: "link",
         50007: "item", 50011: "menu item", 50013: "option",
         TAB: "tab", TEXT: "text", 50024: "item", 50029: "item",
         50031: "button", 50015: "slider", 50016: "number box",
         50006: "image", 50035: "column"}
COMMANDS = {BUTTON, CHECKBOX, 50011, 50031}
CACHED = 12                  # reads a property fetched with the control
DESCENDANTS = 4
KEY_CONTROL, KEY_A, KEY_ENTER = 0x11, 0x41, 0x0D
OWNER = 4
CLICK_MESSAGE = 0x00F5       # BM_CLICK, for classic Windows buttons
SELECT_MESSAGE = 0x00B1      # EM_SETSEL, for boxes that ignore Ctrl+A
MENU_CLASS = "#32768"
REAL_PIXELS = -4             # not the ones Windows scales for old programs
ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.GetWindow.restype = wintypes.HWND

last_typed = ""              # this tool may replace its own text


class Control:
   """Purpose: hold one control and what Windows says about it."""

   def __init__(self, element):
      self.element = element
      facts = {what: look_up(element, what, CACHED) for what in NEEDED}
      self.name = " ".join((facts[LABEL] or "").split())
      self.kind = facts[CONTROL]
      self.facts = facts
      self.field = self.kind in (EDIT, DOCUMENT) or (
         self.kind == COMBO and not facts[CAN_OPEN])
      self.usable = bool(facts[ENABLED]) and (
         self.kind == EDIT or any(facts[can] for can in (
            CAN_OPEN, CAN_PRESS, CAN_PICK, CAN_TICK, DEFAULT_ACTION)))

   def __str__(self):
      """Purpose: describe the control in one line for the agent."""
      line = f"{KINDS.get(self.kind, 'control')}: {self.name[:C.NAME_SHOWN]}"
      value = self.facts[VALUE]
      if self.facts[PASSWORD]:
         return line + " (password)"
      if self.kind in (EDIT, COMBO) and value and value != self.name:
         line += f" = {value[:C.NAME_SHOWN]!r}"
      if self.facts[CAN_TICK]:
         line += " (on)" if self.facts[TICKED] == 1 else " (off)"
      elif self.facts[CAN_PICK] and self.facts[PICKED]:
         line += " (selected)"
      return line if self.facts[ENABLED] else line + " (greyed out)"


class Screen:
   """Purpose: hold the controls of the front window and its menus."""

   def __init__(self, everything=False):
      com.start()
      self.window = user32.GetForegroundWindow()
      self.title = window_title(self.window)
      self.program = program_in_front()
      kind = ctypes.create_unicode_buffer(64)
      user32.GetClassNameW(wintypes.HWND(self.window), kind, 64)
      self.sleepy = kind.value.startswith(C.SLEEPY_WINDOWS)
      self.controls = []
      if not self.window or self.program in C.NEVER_CLICK:
         raise ValueError("this window is for the user only")
      self.automation = com.create("e22ad333-b25f-460c-83d0-0581107395c9",
                                   "34723aff-0c9d-49d0-9896-7ab52df8cd8a")
      try:
         for limit in (61, 63):        # to connect, and to answer
            com.call(self.automation, limit, wintypes.DWORD(C.ANSWER_MS))
         for window in [*menus(self.window), self.window]:
            self._read(window, everything)
      except BaseException:
         self.close()
         raise

   def __enter__(self):
      return self

   def __exit__(self, *_):
      self.close()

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

   def lines(self) -> list:
      """Purpose: describe the named controls, each only once in a row."""
      shown, before = [], ""
      for control in self.controls:
         # ----- A link or button is followed by its own text
         repeat = control.kind == TEXT and control.name in before
         if control.name and control.kind in KINDS and not repeat:
            shown.append(str(control))
            before = control.name
      return shown

   def find(self, name: str, which: int, fields=False,
            any_kind=False) -> Control:
      """Purpose: return the one control meant, or explain the choice."""
      wanted = plain(name)
      if not wanted:
         raise ValueError("say the name of the control")
      usable = [c for c in self.controls if c.name and (
         any_kind or (c.field and c.facts[ENABLED] if fields
                      else c.usable))]
      found = [c for c in usable if plain(c.name) == wanted]
      if not found:
         found = [c for c in usable
                  if re.search(rf"\b{re.escape(wanted)}\b", plain(c.name))]
      if not found:
         raise LookupError(name)
      if len(found) > 1 and not 1 <= which <= len(found):
         raise ValueError("several match, so give which: " + "; ".join(
            f"{i}. {c}" for i, c in enumerate(found[:12], 1)))
      return found[which - 1 if len(found) > 1 else 0]


def plain(name: str) -> str:
   """Purpose: compare names without case, dots or doubled spaces."""
   return " ".join(name.replace("…", " ").strip(" .:&").lower().split())


def menus(front) -> list:
   """Purpose: find open menus and lists that float above a window."""
   found = []
   mine, other = wintypes.DWORD(), wintypes.DWORD()
   user32.GetWindowThreadProcessId(wintypes.HWND(front), ctypes.byref(mine))

   def visit(window, _):
      handle = wintypes.HWND(window)
      if window == front or not user32.IsWindowVisible(handle):
         return True
      user32.GetWindowThreadProcessId(handle, ctypes.byref(other))
      kind = ctypes.create_unicode_buffer(64)
      user32.GetClassNameW(handle, kind, 64)
      if other.value == mine.value and (
            kind.value == MENU_CLASS
            or user32.GetWindow(handle, OWNER) == front):
         found.append(window)
      return True

   user32.EnumWindows(ENUM(visit), 0)
   return found


def look(everything=False) -> Screen:
   """Purpose: read the screen; browsers need a moment the first time."""
   deadline = time.monotonic() + C.WAKE_SECONDS
   while True:
      screen = Screen(everything)
      if (len(screen.controls) >= C.FEW_CONTROLS or not screen.sleepy
            or time.monotonic() > deadline):
         return screen
      screen.close()
      time.sleep(0.15)


def tab_names(window) -> list:
   """Purpose: name the tabs of any window, also one that is not in front."""
   com.start()
   automation = None
   root, rule, found = (ctypes.c_void_p() for _ in range(3))
   names = []
   try:
      automation = com.create("e22ad333-b25f-460c-83d0-0581107395c9",
                              "34723aff-0c9d-49d0-9896-7ab52df8cd8a")
      for limit in (61, 63):           # to connect, and to answer
         com.call(automation, limit, wintypes.DWORD(C.ANSWER_MS))
      com.call(automation, 6, wintypes.HWND(window), com.pointer(root))
      com.call(automation, 23, ctypes.c_int(CONTROL),
               Variant(IS_NUMBER, value=TAB), com.pointer(rule))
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


def limited(lines: list, most: int) -> str:
   """Purpose: join lines, and say so if some are left out."""
   text = "\n".join(lines[:most])
   if len(lines) > most:
      text += f"\n({len(lines) - most} more; use only to narrow it down)"
   return text


def read_window(only: str = "") -> str:
   """Purpose: list what the front window shows."""
   with look() as screen:
      lines = screen.lines()
      title = screen.title
   if only.strip():
      parts = only.lower().split()
      lines = [line for line in lines
               if any(part in line.lower() for part in parts)]
   return (f"In front: {title}\n" + limited(lines, C.LINES_SHOWN)
           if lines else f"{title} shows no such names; take a screenshot")


def risk(control: Control, screen: Screen) -> bool:
   """Purpose: tell whether pressing this needs the user's yes."""
   name = control.name
   command = control.kind in COMMANDS
   if screen.program in C.ASK_EVERY_CLICK:
      return True
   # ----- A long item is content, such as a mail about an order, but
   # ----- "Permanently delete my account and all of its data" is not
   words = name.split()
   if not command and len(words) > C.COMMAND_WORDS:
      words = words[:C.FIRST_WORDS]
   if C.RISKY_CLICK.search(" ".join(words)) or C.RISKY_FILE.search(name):
      return True
   if not command:
      return False
   if C.RISKY_PLACE.search(screen.title):
      return True
   # ----- "OK" means whatever the window around it asks
   return bool(C.AGREE.fullmatch(plain(name)) and any(
      C.RISKY_CLICK.search(c.name) for c in screen.controls))


def act(control: Control):
   """Purpose: do what a click on this control would do."""
   facts = control.facts
   classic = "button" in (facts[CLASS_NAME] or "").lower()
   if control.kind == BUTTON and classic and facts[HANDLE]:
      # ----- Pressing these the other way waits until the dialog closes
      user32.PostMessageW(wintypes.HWND(facts[HANDLE]), CLICK_MESSAGE, 0, 0)
   elif control.field:
      com.call(control.element, 3)      # the keyboard goes there
   elif facts[CAN_TICK]:
      use(control, TICK)
   elif facts[CAN_PICK]:
      use(control, PICK)
   elif facts[CAN_PRESS]:
      use(control, PRESS)
   elif facts[CAN_OPEN]:
      use(control, OPEN, 4 if facts[OPENED] == 1 else 3)
   else:
      use(control, DEFAULT, 4)


def ring(control: Control, seconds: float) -> bool:
   """Purpose: ask the app to draw a ring around a control."""
   user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(REAL_PIXELS))
   box = wintypes.RECT()
   try:
      com.call(control.element, 43, com.pointer(box))
   except OSError:
      return False
   wide, high = box.right - box.left, box.bottom - box.top
   if not C.HIGHLIGHTS or min(wide, high) < 2 or wide*high > C.MARK_AREA:
      return False
   approval.write(approval.MARK, {
      "box": [box.left, box.top, box.right, box.bottom],
      "seconds": seconds, "at": time.time()})
   return True


def point_at(name: str, which: int = 0) -> str:
   """Purpose: show the user where a control is, without clicking it."""
   with look(everything=True) as screen:
      try:
         try:
            control = screen.find(name, which)
         except LookupError:           # greyed out, or only words
            control = screen.find(name, which, any_kind=True)
      except LookupError:
         raise ValueError(f"nothing in {screen.title[:60]!r} is called "
                          f"{name!r}; use read_window") from None
      try:
         use(control, SCROLL)          # bring it into view
         time.sleep(C.SCROLL_SECONDS)
      except (OSError, RuntimeError):
         pass                          # it does not scroll
      if not ring(control, C.MARK_POINT_SECONDS):
         return f"{control} is there, but too big or hidden to mark"
      return f"A ring is around {control} now"


def use(control: Control, pattern: int, slot=3):
   """Purpose: call one function of one of the control's patterns."""
   tool = ctypes.c_void_p()
   com.call(control.element, 16, ctypes.c_int(pattern), com.pointer(tool))
   if not tool:
      raise RuntimeError("it cannot be clicked by name")
   try:
      com.call(tool, slot)
   finally:
      com.release(tool)


def click(name: str, which: int = 0, then=()) -> str:
   """Purpose: click one control, or several in a row in one program."""
   program = program_in_front()
   text = click_one(name, which)
   done = [name]
   for following in list(then)[:C.MOST_CLICKS]:
      try:
         if program_in_front() != program:
            raise RuntimeError("another program came to the front")
         text = click_one(following)
      except Exception as error:
         raise RuntimeError(f"clicked {', '.join(done)}, but not "
                            f"{following}: {error}") from None
      done.append(following)
   # end for each further click
   return (f"Clicked {', '.join(done)}. Last: " if then else "") + text


def click_one(name: str, which: int = 0) -> str:
   """Purpose: click one control and tell what changed."""
   result = {}
   pressed = threading.Event()

   def job():
      try:
         result["done"] = press(name, which, result, pressed)
      except Exception as error:
         result["error"] = error
      finally:
         pressed.set()

   # ----- Some programs answer only after the dialog they open is closed
   worker = threading.Thread(target=job, daemon=True)
   worker.start()
   pressed.wait()
   worker.join(C.PRESS_SECONDS)
   if "error" in result:
      raise result["error"]
   return f"Clicked {result['what']}. {changes(result['before'])}"


def press(name: str, which: int, result: dict, pressed):
   """Purpose: find the control, ask if needed, and click it."""
   screen = look()
   try:
      try:
         control = screen.find(name, which)
      except LookupError:
         screen.close()
         screen = look(everything=True)     # perhaps further down
         try:
            control = screen.find(name, which)
         except LookupError:
            raise ValueError(f"nothing in {screen.title[:60]!r} is "
                             f"called {name!r}; use "
                             "read_window or a screenshot") from None
      result.update(what=str(control),
                    before=(screen.title, set(screen.lines())))
      if risk(control, screen):
         approval.require_yes(f"Click {control.name[:80]}, in "
                              f"{screen.title[:60]}?")
         still = look_up(control.element, LABEL) or ""
         if (user32.GetForegroundWindow() != screen.window
               or " ".join(still.split()) != control.name):
            raise RuntimeError("the window changed, so nothing was clicked")
      ring(control, C.MARK_CLICK_SECONDS)
      pressed.set()
      act(control)
   finally:
      screen.close()


def changes(before: tuple) -> str:
   """Purpose: wait briefly and tell what is new, to save a look."""
   title, lines = before
   deadline = time.monotonic() + C.CHANGE_SECONDS
   while True:
      time.sleep(0.15)
      try:
         with Screen() as screen:
            now, fresh = screen.title, [line for line in screen.lines()
                                        if line not in lines]
      except ValueError:
         return "Another window came to the front"
      if fresh or now != title or time.monotonic() > deadline:
         break
   # end while nothing has changed
   if not fresh and now == title:
      return "Nothing new is visible"
   return f"In front: {now}. New:\n" + limited(fresh, C.NEW_LINES_SHOWN)


def type_into(name: str, text: str, search: bool = False,
              which: int = 0) -> str:
   """Purpose: put text into a box; Enter only runs a search."""
   global last_typed
   text = " ".join(text.split())
   if not text or len(text) > C.MESSAGE_LETTERS:
      raise ValueError(f"write 1 to {C.MESSAGE_LETTERS} letters")
   with look() as screen:
      if screen.program in C.TERMINALS:
         raise ValueError("never types into a command line")
      try:
         control = screen.find(name, which, fields=True)
      except LookupError:
         raise ValueError(f"no text box in {screen.title[:60]!r} is "
                          f"called {name!r}") from None
      kind = (control.facts[CLASS_NAME] or "").lower()
      if control.facts[PASSWORD] or "passw" in control.name.lower():
         raise ValueError("the user types passwords")
      if "omnibox" in kind or "urlbar" in kind or "address" in plain(
            control.name):
         raise ValueError("this is the address bar; use open_web")
      finds = "search" in control.name.lower()
      if screen.program in C.NO_MESSAGES and not finds:
         raise ValueError("text there could start a program, so the user "
                          "types it")
      if search and (not finds or screen.program in C.NO_MESSAGES):
         raise ValueError("Enter is only for search boxes; type without it")
      window, before = screen.window, (screen.title, set(screen.lines()))
      label = control.name
      com.call(control.element, 3)
      box = wait_for_box(label)
      old = "" if same(box.text, box.label) else box.text
      if old.strip() and not finds and not same(old, last_typed):
         approval.require_yes(f"{label[:60]} already says: "
                              f"{old.strip()[:80]}. Replace it?")
      # ----- Someone may have clicked elsewhere meanwhile
      box = wait_for_box(label)
      if user32.GetForegroundWindow() != window:
         raise RuntimeError("the window changed, so nothing was typed")
      if old.strip():
         tap(KEY_CONTROL, KEY_A)
         if control.facts[HANDLE] and "edit" in kind:
            user32.PostMessageW(wintypes.HWND(control.facts[HANDLE]),
                                SELECT_MESSAGE, 0, -1)
      type_text(text)
   deadline = time.monotonic() + C.TYPED_SECONDS
   while not same(Box().text or "", text):
      if time.monotonic() > deadline:
         raise RuntimeError("the box does not show the text as written; "
                            "look at the screen")
      time.sleep(0.05)
   # end while the program shows it
   last_typed = text
   if search:
      if user32.GetForegroundWindow() != window:
         raise RuntimeError("the window changed, so Enter was not pressed")
      tap(KEY_ENTER)
   return f"Typed into {label}. {changes(before)}"


def wait_for_box(label: str) -> Box:
   """Purpose: make sure the keyboard is in the box that was named."""
   deadline = time.monotonic() + C.TYPED_SECONDS
   while True:
      box = Box()
      if (" ".join(box.label.split()) == label and not box.password
            and box.text is not None):
         return box
      if time.monotonic() > deadline:
         raise RuntimeError("that box did not take the keyboard; click it "
                            "with deskdive")
      time.sleep(0.05)
