"""Purpose: send a message the user dictated, without a second question.

Enter can do more than send: run a command, start a program, accept a
prompt. So this presses it only when the message is really in a message
box, and it asks for a spoken yes unless the user said those words.
"""
import ctypes
import re
import time
from ctypes import wintypes

import approval
import constants as C
from pc_system import tap, user32
from screen_text import DOCUMENT, EDIT, Box, program_in_front

KEY_ENTER = 0x0D
KEY_BACKSPACE = 0x08
KEY_CONTROL, KEY_A = 0x11, 0x41
KEYS = {"enter": KEY_ENTER, "backspace": KEY_BACKSPACE,
        "delete": 0x2E}
KEY_UP, UNICODE = 2, 4
KEYBOARD = 1
# ----- Claude Code's message box: a "❯" line right between two borders.
# ----- Its yes/no prompts and plain command lines look different.
AGENT_BOX = re.compile(
   r"─{10,}[^\n]*\n[>❯]([^\n]*(?:\n(?!─{10,})[^\n]*)*)\n─{10,}([^─]*)$")
# ----- ...unless the agent has ended and a command line waits below it
COMMAND_LINE = re.compile(r"[>$#%❯]\s*$")


last_draft = ""              # what write_draft left in a box


class Key(ctypes.Structure):
   """Purpose: match Windows' KEYBDINPUT."""

   _fields_ = [("code", wintypes.WORD), ("letter", wintypes.WORD),
               ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
               ("extra", ctypes.c_void_p)]


class Input(ctypes.Structure):
   """Purpose: match Windows' INPUT, padded to the size of its union."""

   _fields_ = [("kind", wintypes.DWORD), ("key", Key),
               ("padding", ctypes.c_ubyte*8)]


def write_draft(text: str) -> str:
   """Purpose: type at the cursor of the clicked box, without Enter.
   Nothing is sent, so this needs no yes. In a terminal it only works in an
   agent's message box, never on a command line.
   """
   global last_draft
   text = " ".join(text.split())
   if not text or len(text) > C.MESSAGE_LETTERS:
      raise ValueError(f"write 1 to {C.MESSAGE_LETTERS} letters")
   window = user32.GetForegroundWindow()
   program = program_in_front()
   before = wake_box(program)
   if program in C.TERMINALS and not text[0].isalnum():
      raise ValueError("that would be a command; not typed")
   typed = text
   if before.strip():
      if program in C.TERMINALS and is_suggestion(before, text[0]):
         typed = text[1:]
      elif not before[-1].isspace():
         typed = f" {text}"
   if user32.GetForegroundWindow() != window:
      raise RuntimeError("the window changed, so nothing was typed")
   type_text(typed)
   deadline = time.monotonic() + C.TYPED_SECONDS
   while "".join(text.split()) not in "".join(written(program).split()):
      if time.monotonic() > deadline:
         raise RuntimeError("the box does not show the text as written; "
                            "look at the screen")
      time.sleep(0.05)
   # end while the program shows it
   last_draft = written(program)
   return f"Typed it in {window_title(window)}; not sent"


def wake_box(program: str) -> str:
   """Purpose: return the text in the clicked box, once it can be read.
   Browsers show their text boxes only after somebody has asked.
   """
   deadline = time.monotonic() + C.WAKE_SECONDS
   while (program not in C.TERMINALS and Box().text is None
          and time.monotonic() < deadline):
      time.sleep(0.1)
   return written(program)


def send_message(text: str, to: str) -> str:
   """Purpose: type a message into the clicked box and press Enter."""
   text = " ".join(text.split())
   if not text or len(text) > C.MESSAGE_LETTERS:
      raise ValueError(f"write 1 to {C.MESSAGE_LETTERS} letters")
   window = user32.GetForegroundWindow()
   title = window_title(window)
   program = program_in_front()
   before = wake_box(program)
   if program in C.TERMINALS and not text[0].isalnum():
      raise ValueError("such a message would be a command; not typed")
   typed = 0
   if before.strip():
      if same(before, text) and same(before, last_draft):
         typed = len(text)      # write_draft put it there
      elif program in C.TERMINALS and is_suggestion(before, text[0]):
         typed = 1
      else:
         approval.require_yes("The box already has text in it: "
                              f"{before.strip()[:80]}. Replace it?")
         if (user32.GetForegroundWindow() != window
               or not same(written(program), before)):
            raise RuntimeError("the window changed, so nothing was typed")
         empty_box(before, program)
   type_text(text[typed:])
   deadline = time.monotonic() + C.TYPED_SECONDS
   while not same(written(program), text):
      if time.monotonic() > deadline:
         raise RuntimeError("the message is not in the box as written, so "
                            "it was not sent; look at the screen")
      time.sleep(0.05)
   # end while the program shows it
   if needs_yes(text, title, program):
      approval.require_yes(f"Send this to {to}, in {title[:40]}? {text}")
   # ----- The user or another program may have moved on meanwhile
   if (user32.GetForegroundWindow() != window
         or not same(written(program), text)):
      raise RuntimeError("the window changed, so the message was not sent")
   tap(KEY_ENTER)
   return f"Pressed Enter on the message to {to}, in {title}"


def press_key(key: str, times: int = 1) -> str:
   """Purpose: press a key that may send or delete something, after a yes.
   Enter on a draft that write_draft typed is the same as sending it. In a
   terminal it only works in an agent's message box, as everywhere here.
   """
   if key not in KEYS:
      raise ValueError(f"choose one of: {', '.join(KEYS)}")
   window = user32.GetForegroundWindow()
   title = window_title(window)
   program = program_in_front()
   if program in C.NO_MESSAGES:
      raise ValueError("not in this window; use the tools for files, apps "
                       "and settings")
   try:
      text = written(program)
   except ValueError:
      if program in C.TERMINALS:
         raise
      text = ""              # no box is selected, such as in a game
   if key == "enter" and last_draft.strip() and same(text, last_draft):
      return send_message(text, "this chat")
   approval.require_yes(f"Press {key} in {title[:40]}?")
   if user32.GetForegroundWindow() != window:
      raise RuntimeError("the window changed, so nothing was pressed")
   times = 1 if key == "enter" else max(1, min(int(times), 50))
   for _ in range(times):
      tap(KEYS[key])
   return f"Pressed {key} x{times} in {title}"


def is_suggestion(before: str, letter: str) -> bool:
   """Purpose: tell an agent's greyed suggestion from the user's draft.
   They read the same, but only a suggestion goes away when one types.
   Side effect: the letter stays if it was one, and is removed if not.
   """
   type_text(letter)
   deadline = time.monotonic() + C.TYPED_SECONDS
   shown = before
   while same(shown, before) and time.monotonic() < deadline:
      time.sleep(0.05)
      shown = written(program_in_front())
   if same(shown, letter):
      return True
   tap(KEY_BACKSPACE)
   return False


def empty_box(before: str, program: str):
   """Purpose: remove the user's old text, after they agreed to it."""
   if program in C.TERMINALS:
      # ----- No "select all" there; extra presses do nothing
      for _ in range(len(before) + 5):
         tap(KEY_BACKSPACE)
      return
   user32.keybd_event(KEY_CONTROL, 0, 0, 0)
   tap(KEY_A)
   user32.keybd_event(KEY_CONTROL, 0, KEY_UP, 0)
   tap(KEY_BACKSPACE)


def needs_yes(text: str, title: str, program: str) -> bool:
   """Purpose: tell whether this message is more than a harmless one."""
   # ----- Another agent acts on what it is told
   agent = (program in C.TERMINALS
            or C.AGENT_PLACE.search(f"{title} {program}"))
   risky = C.RISKY.search(title) or agent and C.RISKY.search(text)
   return bool(risky) or not approval.was_said(text)


def written(program: str) -> str:
   """Purpose: return what is in the message box; raise if there is none."""
   box = Box()
   if program in C.NO_MESSAGES or box.password:
      raise ValueError("this is not a message box; nothing was sent")
   if program in C.TERMINALS or "terminal" in box.name.lower():
      return agent_box(box.text or "")
   if box.kind not in (EDIT, DOCUMENT) or box.text is None:
      raise ValueError("no readable text box is selected; click the message "
                       "box first, or type it with desktop_act")
   if "omnibox" in box.name.lower() or "urlbar" in box.name.lower():
      raise ValueError("this is the address bar; use open_web")
   # ----- Some boxes give their hint, "Type a message", as their text
   return "" if same(box.text, box.label) else box.text


def agent_box(screen: str) -> str:
   """Purpose: return what is in an agent's message box in a terminal."""
   found = AGENT_BOX.search(screen.replace("\r", "").rstrip())
   if not found or COMMAND_LINE.search(found[2]):
      raise ValueError("this terminal shows no message box, and running "
                       "commands is not allowed")
   return found[1]


def same(shown: str, text: str) -> bool:
   """Purpose: compare without spaces, which wrapping and boxes change."""
   return "".join(shown.split()) == "".join(text.split())


def type_text(text: str):
   """Purpose: type any letters, whatever the keyboard layout."""
   codes = text.encode("utf-16-le")
   for i in range(0, len(codes), 2):
      letter = int.from_bytes(codes[i:i + 2], "little")
      pair = (Input*2)(
         Input(KEYBOARD, Key(0, letter, UNICODE)),
         Input(KEYBOARD, Key(0, letter, UNICODE | KEY_UP)))
      if user32.SendInput(2, pair, ctypes.sizeof(Input)) != 2:
         raise RuntimeError("Windows did not accept the typing")


def window_title(window) -> str:
   """Purpose: return a window's title."""
   text = ctypes.create_unicode_buffer(512)
   user32.GetWindowTextW(wintypes.HWND(window), text, 512)
   return text.value
