"""Purpose: see and move Windows' windows, and press keys."""
import ctypes
from ctypes import wintypes

import constants as C

user32 = ctypes.WinDLL("user32")
KEY_UP, UNICODE = 2, 4
KEYBOARD = 1
KEYS = {"enter": 0x0D, "backspace": 0x08, "delete": 0x2E, "control": 0x11,
        "a": 0x41, "d": 0x44, "windows": 0x5B, "print": 0x2C,
        "play_pause": 0xB3, "next": 0xB0, "previous": 0xB1,
        "volume_down": 0xAE, "volume_up": 0xAF,
        "unused": 0xE8}      # assigned to nothing, so it is harmless
SHOW = {"maximize": 3, "minimize": 6, "restore": 9}
WORK_AREA = 0x0030
WM_CLOSE = 0x0010
CLOAKED = 14                 # suspended Store apps look visible
QUERY_LIMITED = 0x1000
ENUM_WINDOWS = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND,
                                  wintypes.LPARAM)
user32.GetForegroundWindow.restype = wintypes.HWND
user32.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT,
                                wintypes.WPARAM, wintypes.LPARAM)


class Key(ctypes.Structure):
   """Purpose: match Windows' KEYBDINPUT."""

   _fields_ = [("code", wintypes.WORD), ("letter", wintypes.WORD),
               ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
               ("extra", ctypes.c_void_p)]


class Input(ctypes.Structure):
   """Purpose: match Windows' INPUT, padded to the size of its union."""

   _fields_ = [("kind", wintypes.DWORD), ("key", Key),
               ("padding", ctypes.c_ubyte*8)]


# ----- Windows on screen
def need_windows():
   """Purpose: raise with the reason if windows cannot be used here."""


def front():
   """Purpose: return the window the user is working in, or None."""
   return user32.GetForegroundWindow()


def title_of(window) -> str:
   """Purpose: return a window's title."""
   text = ctypes.create_unicode_buffer(512)
   user32.GetWindowTextW(wintypes.HWND(window), text, 512)
   return text.value


def class_of(window) -> str:
   """Purpose: return the kind of a window, by Windows' name for it."""
   kind = ctypes.create_unicode_buffer(64)
   user32.GetClassNameW(wintypes.HWND(window), kind, 64)
   return kind.value


def windows() -> dict:
   """Purpose: map handle to title for every real open window."""
   found = {}

   def visit(window, _):
      cloaked = wintypes.DWORD()
      ctypes.windll.dwmapi.DwmGetWindowAttribute(
         wintypes.HWND(window), CLOAKED, ctypes.byref(cloaked), 4)
      title = title_of(window)
      hidden = cloaked.value or not user32.IsWindowVisible(
         wintypes.HWND(window))
      if title and not hidden and title not in C.HIDDEN_WINDOWS:
         found[window] = title
      return True

   user32.EnumWindows(ENUM_WINDOWS(visit), 0)
   return found


def is_of_app(window, title: str, name: str, app: str) -> bool:
   """Purpose: tell whether a window belongs to an installed app."""
   return title == name or title.endswith(f" - {name}")


def to_front(window):
   """Purpose: ask Windows to bring a window to the front."""
   handle = wintypes.HWND(window)
   if user32.IsIconic(handle):
      user32.ShowWindow(handle, SHOW["restore"])
   # ----- Windows only lets the process with the latest input do this
   tap("unused")
   user32.SetForegroundWindow(handle)


def ask_to_close(window):
   """Purpose: do what the X button of a window does."""
   user32.PostMessageW(window, WM_CLOSE, 0, 0)


def place(window, how: str):
   """Purpose: resize or snap one window."""
   handle = wintypes.HWND(window)
   if how in SHOW:
      user32.ShowWindow(handle, SHOW[how])
      return
   area = wintypes.RECT()
   user32.SystemParametersInfoW(WORK_AREA, 0, ctypes.byref(area), 0)
   half = (area.right - area.left)//2
   left = area.left + (half if how == "right" else 0)
   user32.ShowWindow(handle, SHOW["restore"])
   user32.MoveWindow(handle, left, area.top, half,
                     area.bottom - area.top, True)


def show_desktop():
   """Purpose: hide or bring back every window."""
   tap("windows", "d")


def process_of(window) -> int:
   """Purpose: return the number of the process that owns a window."""
   number = wintypes.DWORD()
   user32.GetWindowThreadProcessId(wintypes.HWND(window),
                                   ctypes.byref(number))
   return number.value


def program_in_front() -> str:
   """Purpose: return the front window's program, such as chrome.exe."""
   kernel32 = ctypes.WinDLL("kernel32")
   kernel32.OpenProcess.restype = wintypes.HANDLE
   process = wintypes.HANDLE(kernel32.OpenProcess(
      QUERY_LIMITED, False, process_of(front())))
   path = ctypes.create_unicode_buffer(1024)
   size = wintypes.DWORD(1024)
   known = kernel32.QueryFullProcessImageNameW(
      process, 0, path, ctypes.byref(size))
   kernel32.CloseHandle(process)
   return path.value.rsplit("\\", 1)[-1].lower() if known else ""


# ----- Keys
def tap(*names: str):
   """Purpose: press keys together and release them."""
   for name in names:
      user32.keybd_event(KEYS[name], 0, 0, 0)
   for name in reversed(names):
      user32.keybd_event(KEYS[name], 0, KEY_UP, 0)


def select_all():
   """Purpose: select everything in the box that has the keyboard."""
   tap("control", "a")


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
