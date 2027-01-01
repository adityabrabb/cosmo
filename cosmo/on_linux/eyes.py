"""Purpose: see the whole screen and use the mouse on Wayland, where
DeskDive cannot. The desktop asks the user for both, once.
"""
import ctypes
import tempfile
from ctypes import POINTER, byref, c_char_p, c_int, c_size_t, c_void_p
from pathlib import Path

from on_linux import bus, desktop

pixbuf = ctypes.CDLL("libgdk_pixbuf-2.0.so.0")

for name, result, inputs in (
      ("gdk_pixbuf_new_from_file_at_scale", c_void_p,
       [c_char_p, c_int, c_int, c_int, c_void_p]),
      ("gdk_pixbuf_save_to_buffer", c_int,
       [c_void_p, POINTER(c_void_p), POINTER(c_size_t), c_char_p, c_void_p,
        c_void_p])):
   function = getattr(pixbuf, name)
   function.restype, function.argtypes = result, inputs


def picture(width: int) -> bytes:
   """Purpose: return the whole screen as a JPEG of this width."""
   with tempfile.TemporaryDirectory() as folder:
      path = Path(folder)/"screen.png"
      desktop.keys.screenshot(path)
      image = pixbuf.gdk_pixbuf_new_from_file_at_scale(
         str(path).encode(), width, -1, True, None)
   if not image:
      raise OSError("the picture of the screen could not be read")
   data, size = c_void_p(), c_size_t()
   done = pixbuf.gdk_pixbuf_save_to_buffer(image, byref(data), byref(size),
                                           b"jpeg", None, None)
   bus.gobject.g_object_unref(image)
   if not done:
      raise OSError("the picture of the screen could not be written")
   content = ctypes.string_at(data, size.value)
   bus.glib.g_free(data)
   return content


def place(x: float, y: float) -> tuple:
   """Purpose: turn parts of the screen, 0 to 1, into a place on it."""
   _, _, width, height = desktop.manager.pointer()
   return (min(round(x*width), width - 1), min(round(y*height), height - 1))


def frame(window) -> tuple:
   """Purpose: return left, top, right and bottom of a window."""
   left, top, width, height = desktop.manager.areas(window)[0]
   return left, top, left + width, top + height


def use_mouse(left: int, top: int, how: str):
   """Purpose: go to a place and click there or turn the wheel."""
   desktop.wait_for_permit()
   desktop.keys.use_mouse(left, top, how, desktop.manager.pointer)
