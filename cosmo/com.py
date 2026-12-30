"""Purpose: call Windows' COM interfaces without an extra package.

A COM object starts with a pointer to its table of functions, so each call
names the function's position ("slot") in that table.
"""
import ctypes

ole32 = ctypes.OleDLL("ole32")
ANY_PROCESS = 1 | 4          # in this process or in Windows' own


def start():
   """Purpose: let this thread use COM; repeating it does no harm."""
   try:
      ole32.CoInitialize(None)
   except OSError:
      pass                   # already started in another mode


def identity(text: str):
   """Purpose: turn an interface's id into the bytes Windows wants."""
   number = (ctypes.c_byte*16)()
   ole32.CLSIDFromString("{" + text + "}", number)
   return number


def pointer(value) -> ctypes.c_void_p:
   """Purpose: pass a variable so that Windows can fill it in."""
   return ctypes.cast(ctypes.byref(value), ctypes.c_void_p)


def create(thing: str, interface: str) -> ctypes.c_void_p:
   """Purpose: make one COM object."""
   made = ctypes.c_void_p()
   ole32.CoCreateInstance(identity(thing), None, ANY_PROCESS,
                          identity(interface), ctypes.byref(made))
   return made


def call(thing, slot: int, *inputs):
   """Purpose: call one function of an object; raises if it fails."""
   table = ctypes.cast(thing, ctypes.POINTER(ctypes.POINTER(
      ctypes.c_void_p))).contents
   kind = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p,
                             *[type(i) for i in inputs])
   kind(table[slot])(thing, *inputs)


def release(*things):
   """Purpose: hand objects back; an empty one is skipped."""
   for thing in things:
      if thing:
         call_release(thing)


def call_release(thing):
   """Purpose: lower an object's use count, which returns no error code."""
   table = ctypes.cast(thing, ctypes.POINTER(ctypes.POINTER(
      ctypes.c_void_p))).contents
   ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(table[2])(thing)
