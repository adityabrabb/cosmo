"""Purpose: show a picture with soft, see-through edges on a Linux desktop.

X11 shows a window of 32 bits per pixel as clear as its fourth byte says.
Cairo and Pango, which most desktops already have, write the text. Clicks
on clear parts go to whatever is behind.
"""
import ctypes
import re
import tkinter as tk
from ctypes import (POINTER, byref, c_char_p, c_double, c_int, c_uint,
                    c_ulong, c_void_p)

import numpy as np

from on_linux import x11
from on_linux.x11 import xlib
from unix import quiet

xext = ctypes.CDLL("libXext.so.6")
cairo = ctypes.CDLL("libcairo.so.2")
pango = ctypes.CDLL("libpango-1.0.so.0")
pangocairo = ctypes.CDLL("libpangocairo-1.0.so.0")
gobject = ctypes.CDLL("libgobject-2.0.so.0")
WITH_ALPHA = 0               # cairo's name for blue, green, red, alpha
PANGO_UNIT = 1024
ELLIPSIS_AT_END, ALIGN_RIGHT = 3, 2
WORD_OR_LETTER = 2
ALL_PIXELS, DEPTH = 2, 32
LOOK, CLICKS = 0, 2          # what a shape limits: the sight or the mouse
SET = 0
USUAL_DPI = 96
RIGHT_BUTTON = 3             # as tkinter counts them

for library, functions in (
      (cairo, {
         "cairo_image_surface_create_for_data":
            (c_void_p, [c_void_p, c_int, c_int, c_int, c_int]),
         "cairo_surface_mark_dirty": (None, [c_void_p]),
         "cairo_surface_flush": (None, [c_void_p]),
         "cairo_surface_destroy": (None, [c_void_p]),
         "cairo_create": (c_void_p, [c_void_p]),
         "cairo_destroy": (None, [c_void_p]),
         "cairo_move_to": (None, [c_void_p, c_double, c_double]),
         "cairo_set_source_rgb": (None, [c_void_p] + [c_double]*3)}),
      (pango, {
         "pango_font_description_from_string": (c_void_p, [c_char_p]),
         "pango_font_description_set_weight": (None, [c_void_p, c_int]),
         "pango_font_description_set_absolute_size":
            (None, [c_void_p, c_double]),
         "pango_layout_set_text": (None, [c_void_p, c_char_p, c_int]),
         "pango_layout_set_font_description": (None, [c_void_p, c_void_p]),
         "pango_layout_get_pixel_size":
            (None, [c_void_p, POINTER(c_int), POINTER(c_int)]),
         **{f"pango_layout_set_{what}": (None, [c_void_p, c_int])
            for what in ("width", "height", "ellipsize", "wrap",
                         "alignment")}}),
      (pangocairo, {
         "pango_cairo_create_layout": (c_void_p, [c_void_p]),
         "pango_cairo_show_layout": (None, [c_void_p, c_void_p])}),
      (gobject, {"g_object_unref": (None, [c_void_p])}),
      (xlib, {
         "XCreateImage": (c_void_p, [c_void_p, c_void_p, c_uint, c_int, c_int,
                                     c_void_p, c_uint, c_uint, c_int, c_int]),
         "XPutImage": (c_int, [c_void_p, c_ulong, c_void_p, c_void_p]
                       + [c_int]*4 + [c_uint]*2),
         "XCreateGC": (c_void_p, [c_void_p, c_ulong, c_ulong, c_void_p]),
         "XFreeGC": (c_int, [c_void_p, c_void_p]),
         "XCreateBitmapFromData": (c_ulong, [c_void_p, c_ulong, c_void_p,
                                             c_uint, c_uint]),
         "XFreePixmap": (c_int, [c_void_p, c_ulong])}),
      (xext, {
         "XShapeCombineMask": (None, [c_void_p, c_ulong] + [c_int]*3
                               + [c_ulong, c_int])})):
   for name, (result, inputs) in functions.items():
      function = getattr(library, name)
      function.restype, function.argtypes = result, inputs


class Canvas:
   """Purpose: a picture in memory that can be shown and written on."""

   def __init__(self, width: int, height: int):
      self.size = (width, height)
      # ----- Blue, green, red, alpha; colours already scaled by alpha
      self.pixels = np.zeros((height, width, 4), np.uint8)
      self.surface = cairo.cairo_image_surface_create_for_data(
         self.pixels.ctypes.data, WITH_ALPHA, width, height, width*4)

   def write(self, text: str, font, colour: tuple, box: tuple, wrap=True):
      """Purpose: put text in (left, top, right, bottom), on a solid part."""
      left, top, right, bottom = box
      cairo.cairo_surface_mark_dirty(self.surface)
      pen = cairo.cairo_create(self.surface)
      layout = pangocairo.pango_cairo_create_layout(pen)
      data = text.encode()
      pango.pango_layout_set_text(layout, data, len(data))
      pango.pango_layout_set_font_description(layout, font)
      pango.pango_layout_set_width(layout, (right - left)*PANGO_UNIT)
      pango.pango_layout_set_ellipsize(layout, ELLIPSIS_AT_END)
      high = c_int()
      if wrap:
         pango.pango_layout_set_wrap(layout, WORD_OR_LETTER)
         pango.pango_layout_set_height(layout, (bottom - top)*PANGO_UNIT)
      else:                             # one line, at the right, centred
         pango.pango_layout_set_alignment(layout, ALIGN_RIGHT)
         pango.pango_layout_get_pixel_size(layout, None, byref(high))
         top += (bottom - top - high.value)/2
      cairo.cairo_set_source_rgb(pen, *(part/255 for part in colour))
      cairo.cairo_move_to(pen, left, top)
      pangocairo.pango_cairo_show_layout(pen, layout)
      gobject.g_object_unref(layout)
      cairo.cairo_destroy(pen)
      cairo.cairo_surface_flush(self.surface)

   def free(self):
      """Purpose: give the memory back; the picture is gone then."""
      cairo.cairo_surface_destroy(self.surface)
      self.pixels = None


class Glass:
   """Purpose: a window on top of all others, as clear as its picture."""

   unit = 1                  # pixels in one step of the mouse or a window

   def __init__(self, title: str, parent=None, through=False):
      """Purpose: make the window; clicks can go straight through it."""
      self.root = parent or tk.Tk()
      if not parent:
         self.root.withdraw()     # tkinter's first window is never clear
      # ----- Without a background, or tkinter would paint over the picture
      self.top = tk.Toplevel(self.root, visual="truecolor 32",
                             colormap="new", background="")
      self.top.title(title)
      self.top.overrideredirect(True)
      self.top.attributes("-topmost", True)
      self.top.bind("<Expose>", lambda event: self._draw())
      self.through = through
      self.shown = None           # (its pixels, their shape)

   def screen(self) -> tuple:
      """Purpose: return the right and bottom end of the main screen."""
      found = re.search(r" connected primary (\d+)x(\d+)\+(\d+)\+(\d+)",
                        quiet("xrandr", "--query").stdout)
      if not found:
         return self.top.winfo_screenwidth(), self.top.winfo_screenheight()
      width, height, left, top = map(int, found.groups())
      return left + width, top + height

   def place(self, left: int, top: int, width: int, height: int):
      """Purpose: set its place and size on the screen."""
      self.top.geometry(f"{width}x{height}+{left}+{top}")
      self.top.update_idletasks()

   def corner(self) -> tuple:
      """Purpose: return its left and top, in steps of the mouse."""
      return self.top.winfo_x(), self.top.winfo_y()

   def move(self, left: int, top: int):
      """Purpose: move it, in steps of the mouse."""
      self.top.geometry(f"+{left}+{top}")

   def show(self, canvas: Canvas, corner=None, strength=255):
      """Purpose: make a canvas the look of this window."""
      pixels = canvas.pixels
      if strength < 255:
         pixels = (pixels.astype(np.uint16)*strength//255).astype(np.uint8)
      self.shown = pixels.copy()
      self._draw()

   def reveal(self):
      """Purpose: show it without taking the keyboard."""
      self.top.deiconify()

   def hide(self):
      """Purpose: take it off the screen."""
      self.top.withdraw()

   def _draw(self):
      """Purpose: send the picture to the screen."""
      if self.shown is None:
         return
      pixels = self.shown
      height, width = pixels.shape[:2]
      window = self.top.winfo_id()
      with x11.display() as opened:
         self._shape(opened, pixels[..., 3])
         image = xlib.XCreateImage(opened, None, DEPTH, ALL_PIXELS, 0,
                                   pixels.ctypes.data, width, height, 32, 0)
         pen = xlib.XCreateGC(opened, window, 0, None)
         xlib.XPutImage(opened, window, pen, image, 0, 0, 0, 0, width, height)
         xlib.XFreeGC(opened, pen)
         xlib.XFree(image)        # but not the pixels, which are NumPy's

   def _shape(self, opened, alpha: np.ndarray):
      """Purpose: let the mouse through where nothing is drawn.
      Without a compositor nothing can be half clear, so then the window
      itself is cut out.
      """
      frame = int(self.top.wm_frame(), 16)
      height, width = alpha.shape
      flat = not xlib.XGetSelectionOwner(opened, x11.atom("_NET_WM_CM_S0"))
      for limits, solid in ((CLICKS, (alpha > 0) & (not self.through)),
                            *([(LOOK, alpha > 127)] if flat else [])):
         bits = np.packbits(solid, axis=1, bitorder="little")
         mask = xlib.XCreateBitmapFromData(opened, frame, bits.ctypes.data,
                                           width, height)
         xext.XShapeCombineMask(opened, frame, limits, 0, 0, mask, SET)
         xlib.XFreePixmap(opened, mask)


def font(name: str, height: int, weight: int):
   """Purpose: open an installed font; Pango fills in other scripts."""
   found = pango.pango_font_description_from_string(name.encode())
   pango.pango_font_description_set_weight(found, weight)
   pango.pango_font_description_set_absolute_size(found, height*PANGO_UNIT)
   return found


def sharp_scale() -> float:
   """Purpose: return the zoom the user chose, 1.25 = 125%."""
   try:
      return max(1.0, float(x11.resource("Xft.dpi"))/USUAL_DPI)
   except ValueError:
      return 1.0
