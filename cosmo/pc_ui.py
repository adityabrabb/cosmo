"""Purpose: read, click and fill in a window's controls by their names.

The system tells screen readers what every button is called. Asking takes
a fraction of a second, where a screenshot has to be sent and looked at.
Nothing here moves the mouse, and a risky button waits for a spoken yes.
"""
import re
import threading
import time

import approval
import constants as C
from control import COMMANDS, TEXT, UNKNOWN, Control
from here import part
from pc_send import (Box, front, program_in_front, same, tap, title_of,
                     type_text)

controls = part("controls")
desktop = part("desktop")

last_typed = ""              # this tool may replace its own text


class Screen:
   """Purpose: hold the controls of the front window and its menus."""

   def __init__(self, everything=False):
      desktop.need_windows()
      self.window = front()
      self.title = title_of(self.window)
      self.program = program_in_front()
      self.sleepy = desktop.class_of(self.window).startswith(
         C.SLEEPY_WINDOWS)
      if not self.window or self.program in C.NEVER_CLICK:
         raise ValueError("this window is for the user only")
      self.reader = controls.Reader()
      try:
         self.reader.read(self.window, everything)
      except BaseException:
         self.close()
         raise

   def __enter__(self):
      return self

   def __exit__(self, *_):
      self.close()

   @property
   def controls(self) -> list:
      """Purpose: return what was found, menus first."""
      return self.reader.controls

   def close(self):
      """Purpose: hand every control back to the system."""
      self.reader.close()

   def lines(self) -> list:
      """Purpose: describe the named controls, each only once in a row."""
      shown, before = [], ""
      for control in self.controls:
         # ----- A link or button is followed by its own text
         repeat = control.kind == TEXT and control.name in before
         if control.name and control.kind != UNKNOWN and not repeat:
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
         any_kind or (c.field and c.enabled if fields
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


def ring(control: Control, seconds: float) -> bool:
   """Purpose: ask the app to draw a ring around a control."""
   box = control.box()
   if not box:
      return False
   left, top, right, bottom = box
   wide, high = right - left, bottom - top
   if not C.HIGHLIGHTS or min(wide, high) < 2 or wide*high > C.MARK_AREA:
      return False
   approval.write(approval.MARK, {
      "box": box, "seconds": seconds, "at": time.time()})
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
         control.scroll()
         time.sleep(C.SCROLL_SECONDS)
      except (OSError, RuntimeError):
         pass                          # it does not scroll
      if not ring(control, C.MARK_POINT_SECONDS):
         return f"{control} is there, but too big or hidden to mark"
      return f"A ring is around {control} now"


def click(name: str, which: int = 0, then=()) -> str:
   """Purpose: click one control, or several in a row in one program."""
   desktop.need_windows()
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
         if (front() != screen.window
               or control.name_now() != control.name):
            raise RuntimeError("the window changed, so nothing was clicked")
      ring(control, C.MARK_CLICK_SECONDS)
      pressed.set()
      control.press()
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
      kind = control.class_name.lower()
      if control.password or "passw" in control.name.lower():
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
      control.focus()
      box = wait_for_box(label)
      old = "" if same(box.text, box.label) else box.text
      if old.strip() and not finds and not same(old, last_typed):
         approval.require_yes(f"{label[:60]} already says: "
                              f"{old.strip()[:80]}. Replace it?")
      # ----- Someone may have clicked elsewhere meanwhile
      box = wait_for_box(label)
      if front() != window:
         raise RuntimeError("the window changed, so nothing was typed")
      if old.strip():
         control.select_all()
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
      if front() != window:
         raise RuntimeError("the window changed, so Enter was not pressed")
      tap("enter")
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
                            f"with {C.CLICKER}")
      time.sleep(0.05)
