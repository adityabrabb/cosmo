"""Purpose: see the whole screen and use the mouse on Wayland, where
DeskDive cannot. The desktop asks the user for both, once.
"""
import ctypes
import tempfile
import time
from ctypes import POINTER, byref, c_char_p, c_int, c_size_t, c_void_p
from pathlib import Path

from on_linux import desktop, portal

pixbuf = ctypes.CDLL("libgdk_pixbuf-2.0.so.0")
LEFT, RIGHT = 272, 273       # the numbers of Linux for the mouse buttons
DOWNWARDS = 0                # the portal's name for the usual wheel
WHEEL_STEPS = 5
FARTHEST = 300               # in one go; longer moves can get lost
MOVES, MOVE_SECONDS = 60, 0.01
CLICK_SECONDS = 0.05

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
      portal.screenshot(path)
      image = pixbuf.gdk_pixbuf_new_from_file_at_scale(
         str(path).encode(), width, -1, True, None)
   if not image:
      raise OSError("the picture of the screen could not be read")
   data, size = c_void_p(), c_size_t()
   done = pixbuf.gdk_pixbuf_save_to_buffer(image, byref(data), byref(size),
                                           b"jpeg", None, None)
   desktop.keys.bus.gobject.g_object_unref(image)
   if not done:
      raise OSError("the picture of the screen could not be written")
   content = ctypes.string_at(data, size.value)
   desktop.keys.bus.glib.g_free(data)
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
   go_to(left, top)
   if how in ("scroll_up", "scroll_down"):
      steps = WHEEL_STEPS if how == "scroll_down" else -WHEEL_STEPS
      portal.notify("PointerAxisDiscrete", f"uint32 {DOWNWARDS}",
                    f"int32 {steps}")
      return
   for _ in range(2 if how == "double_click" else 1):
      for down in (1, 0):
         portal.notify("PointerButton", "int32 "
                       f"{RIGHT if how == 'right_click' else LEFT}",
                       f"uint32 {down}")
         time.sleep(CLICK_SECONDS)


def go_to(left: int, top: int):
   """Purpose: move the mouse, and look where it is until it is there.
   A screen at 200% can double a move, so each goes only half of the way.
   """
   for _ in range(MOVES):
      x, y, _, _ = desktop.manager.pointer()
      if abs(left - x) <= 1 and abs(top - y) <= 1:
         return
      across, down = (max(-FARTHEST, min(FARTHEST, way/2))
                      for way in (left - x, top - y))
      portal.notify("PointerMotion", f"double {across}", f"double {down}")
      time.sleep(MOVE_SECONDS)
   raise RuntimeError("the mouse did not get there, so nothing was clicked")
