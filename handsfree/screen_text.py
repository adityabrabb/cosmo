"""Purpose: read the text box that has the keyboard, through Windows' own
accessibility interface (UI Automation), the one screen readers use.
"""
import ctypes
from ctypes import wintypes

import com

CLASS_NAME, CONTROL, PASSWORD, VALUE = 30012, 30003, 30019, 30045
LABEL = 30005
TEXT_PATTERN = 10014
EDIT, TEXT, DOCUMENT = 50004, 50020, 50030
IS_NUMBER, IS_TEXT, IS_BOOL = 3, 8, 11


class Variant(ctypes.Structure):
   """Purpose: match Windows' VARIANT, a value of any kind."""

   _fields_ = [("kind", ctypes.c_ushort), ("unused", ctypes.c_ushort*3),
               ("value", ctypes.c_void_p), ("more", ctypes.c_void_p)]


class Box:
   """Purpose: describe what has the keyboard right now."""

   def __init__(self):
      com.start()
      self.kind = 0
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
            self.kind = look_up(element, CONTROL)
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


def program_in_front() -> str:
   """Purpose: return the front window's program, such as chrome.exe."""
   user32 = ctypes.WinDLL("user32")
   kernel32 = ctypes.WinDLL("kernel32")
   user32.GetForegroundWindow.restype = wintypes.HWND
   kernel32.OpenProcess.restype = wintypes.HANDLE
   number = wintypes.DWORD()
   user32.GetWindowThreadProcessId(
      wintypes.HWND(user32.GetForegroundWindow()), ctypes.byref(number))
   # ----- 0x1000 = PROCESS_QUERY_LIMITED_INFORMATION
   process = wintypes.HANDLE(kernel32.OpenProcess(0x1000, False, number))
   path = ctypes.create_unicode_buffer(1024)
   size = wintypes.DWORD(1024)
   known = kernel32.QueryFullProcessImageNameW(
      process, 0, path, ctypes.byref(size))
   kernel32.CloseHandle(process)
   return path.value.rsplit("\\", 1)[-1].lower() if known else ""
