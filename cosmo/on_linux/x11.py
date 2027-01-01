"""Purpose: talk to X11, the part of Linux that shows windows, without an
extra package. Each call names a function of Xlib, X's own library.
"""
import contextlib
import ctypes
import threading
from ctypes import (POINTER, byref, c_char_p, c_int, c_long, c_ubyte,
                    c_uint, c_ulong, c_void_p)

xlib = ctypes.CDLL("libX11.so.6")
ANY_TYPE = 0
CLIENT_MESSAGE = 33
# ----- To the window manager, which listens on the root window
TO_MANAGER = 1 << 20 | 1 << 19
FROM_PAGER = 2               # a window list, which may do what it likes
MOST_LONGS = 1 << 16
ALL_PLANES = ctypes.c_ulong(-1).value
ON_ERROR = ctypes.CFUNCTYPE(c_int, c_void_p, c_void_p)

for name, result, inputs in (
      ("XOpenDisplay", c_void_p, [c_char_p]),
      ("XDefaultRootWindow", c_ulong, [c_void_p]),
      ("XDefaultScreen", c_int, [c_void_p]),
      ("XInternAtom", c_ulong, [c_void_p, c_char_p, c_int]),
      ("XGetWindowProperty", c_int,
       [c_void_p, c_ulong, c_ulong, c_long, c_long, c_int, c_ulong,
        POINTER(c_ulong), POINTER(c_int), POINTER(c_ulong),
        POINTER(c_ulong), POINTER(c_void_p)]),
      ("XFree", c_int, [c_void_p]),
      ("XSync", c_int, [c_void_p, c_int]),
      ("XSendEvent", c_int, [c_void_p, c_ulong, c_int, c_long, c_void_p]),
      ("XIconifyWindow", c_int, [c_void_p, c_ulong, c_int]),
      ("XMapWindow", c_int, [c_void_p, c_ulong]),
      ("XKillClient", c_int, [c_void_p, c_ulong]),
      ("XGetSelectionOwner", c_ulong, [c_void_p, c_ulong]),
      ("XGetGeometry", c_int,
       [c_void_p, c_ulong, POINTER(c_ulong)] + 2*[POINTER(c_int)]
       + 4*[POINTER(c_uint)]),
      ("XTranslateCoordinates", c_int,
       [c_void_p, c_ulong, c_ulong, c_int, c_int, POINTER(c_int),
        POINTER(c_int), POINTER(c_ulong)]),
      ("XDisplayWidth", c_int, [c_void_p, c_int]),
      ("XDisplayHeight", c_int, [c_void_p, c_int]),
      ("XResourceManagerString", c_char_p, [c_void_p])):
   function = getattr(xlib, name)
   function.restype, function.argtypes = result, inputs


class Image(ctypes.Structure):
   """Purpose: match the beginning of Xlib's XImage."""

   _fields_ = [("width", c_int), ("height", c_int), ("offset", c_int),
               ("format", c_int), ("data", c_void_p), ("byte_order", c_int),
               ("unit", c_int), ("bit_order", c_int), ("pad", c_int),
               ("depth", c_int), ("bytes_per_line", c_int),
               ("bits_per_pixel", c_int)]


xlib.XGetImage.restype = POINTER(Image)
xlib.XGetImage.argtypes = [c_void_p, c_ulong, c_int, c_int, c_uint, c_uint,
                           c_ulong, c_int]
xlib.XDestroyImage.argtypes = [POINTER(Image)]


class Message(ctypes.Structure):
   """Purpose: match Xlib's XClientMessageEvent, padded to an XEvent."""

   _fields_ = [("type", c_int), ("serial", c_ulong), ("sent", c_int),
               ("display", c_void_p), ("window", c_ulong),
               ("kind", c_ulong), ("format", c_int), ("data", c_long*5),
               ("padding", c_long*12)]


@ON_ERROR
def ignore(display, event):
   """Purpose: carry on after an error; Xlib would end the program.
   Errors are normal: a window may close while it is being asked.
   """
   return 0


lock = threading.RLock()
_display = None


def connection():
   """Purpose: return the open connection; raises if there is no X11."""
   global _display
   if not _display:
      xlib.XInitThreads()
      xlib.XSetErrorHandler(ignore)
      _display = xlib.XOpenDisplay(None)
      if not _display:
         raise OSError("this desktop has no X11")
   return _display


@contextlib.contextmanager
def display():
   """Purpose: use the connection, one thread at a time; send all at the end.
   """
   with lock:
      opened = connection()
      try:
         yield opened
      finally:
         xlib.XSync(opened, 0)


def root() -> int:
   """Purpose: return the window behind all others."""
   return xlib.XDefaultRootWindow(connection())


def atom(name: str) -> int:
   """Purpose: return X's number for a name."""
   return xlib.XInternAtom(connection(), name.encode(), 0)


def look_up(window: int, name: str):
   """Purpose: return a property of a window as bytes or a list of numbers.
   Returns None if it has none.
   """
   kind, bits = c_ulong(), c_int()
   count, more = c_ulong(), c_ulong()
   data = c_void_p()
   with lock:
      failed = xlib.XGetWindowProperty(
         connection(), window, atom(name), 0, MOST_LONGS, 0, ANY_TYPE,
         byref(kind), byref(bits), byref(count), byref(more), byref(data))
      if failed or not data:
         return None
      try:
         if bits.value == 32:           # Xlib stores these as longs
            return list((c_ulong*count.value).from_address(data.value))
         return bytes((c_ubyte*count.value).from_address(data.value))
      finally:
         xlib.XFree(data)


def place_of(window: int) -> list:
   """Purpose: return left, top, width and height of a window."""
   left, top, width, height = c_int(), c_int(), c_uint(), c_uint()
   unused, other = byref(c_uint()), byref(c_ulong())
   with display() as opened:
      if not (xlib.XGetGeometry(opened, window, other, byref(left),
                                byref(top), byref(width), byref(height),
                                unused, unused)
              and xlib.XTranslateCoordinates(opened, window, root(), 0, 0,
                                             byref(left), byref(top),
                                             other)):
         raise OSError("that window is closed")
   return [left.value, top.value, width.value, height.value]


def tell_manager(window: int, name: str, *numbers: int):
   """Purpose: ask the window manager to do something with a window."""
   with display() as opened:
      message = Message(type=CLIENT_MESSAGE, window=window, kind=atom(name),
                        format=32)
      for i, number in enumerate(numbers):
         message.data[i] = number
      xlib.XSendEvent(opened, root(), 0, TO_MANAGER, byref(message))


def resource(name: str) -> str:
   """Purpose: return one of the user's X settings, such as Xft.dpi."""
   for line in (xlib.XResourceManagerString(connection()) or b"").split(b"\n"):
      key, _, value = line.decode(errors="replace").partition(":")
      if key.strip() == name:
         return value.strip()
   return ""


