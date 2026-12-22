"""Purpose: show a picture with soft, see-through edges on the desktop.

Windows draws such a "layered" window straight from memory, so this needs
no graphics package. Clicks on its clear parts go to whatever is behind.
"""
import ctypes
from ctypes import wintypes

import numpy as np

user32 = ctypes.WinDLL("user32")
gdi32 = ctypes.WinDLL("gdi32")
EXTENDED_STYLE = -20
LAYERED, NO_TASKBAR = 0x80000, 0x80
USE_ALPHA = 2
WORD_BREAK, END_DOTS, NO_PREFIX = 0x10, 0x8000, 0x800
RIGHT_LINE = 2 | 4 | 32       # one line, at the right, centred in height
SMOOTH = 4
PER_MONITOR = -4

for function, result, inputs in (
      (user32.GetDC, wintypes.HDC, [wintypes.HWND]),
      (user32.ReleaseDC, ctypes.c_int, [wintypes.HWND, wintypes.HDC]),
      (user32.GetWindowLongW, ctypes.c_long, [wintypes.HWND, ctypes.c_int]),
      (user32.SetWindowLongW, ctypes.c_long,
       [wintypes.HWND, ctypes.c_int, ctypes.c_long]),
      (user32.DrawTextW, ctypes.c_int,
       [wintypes.HDC, wintypes.LPCWSTR, ctypes.c_int, ctypes.c_void_p,
        wintypes.UINT]),
      (user32.UpdateLayeredWindow, wintypes.BOOL,
       [wintypes.HWND, wintypes.HDC, ctypes.c_void_p, ctypes.c_void_p,
        wintypes.HDC, ctypes.c_void_p, wintypes.COLORREF, ctypes.c_void_p,
        wintypes.DWORD]),
      (gdi32.CreateCompatibleDC, wintypes.HDC, [wintypes.HDC]),
      (gdi32.CreateDIBSection, wintypes.HBITMAP,
       [wintypes.HDC, ctypes.c_void_p, wintypes.UINT, ctypes.c_void_p,
        wintypes.HANDLE, wintypes.DWORD]),
      (gdi32.SelectObject, wintypes.HGDIOBJ,
       [wintypes.HDC, wintypes.HGDIOBJ]),
      (gdi32.DeleteDC, wintypes.BOOL, [wintypes.HDC]),
      (gdi32.DeleteObject, wintypes.BOOL, [wintypes.HGDIOBJ]),
      (gdi32.SetBkMode, ctypes.c_int, [wintypes.HDC, ctypes.c_int]),
      (gdi32.SetTextColor, wintypes.COLORREF,
       [wintypes.HDC, wintypes.COLORREF]),
      (gdi32.CreateFontW, wintypes.HANDLE,
       [ctypes.c_int]*5 + [wintypes.DWORD]*8 + [wintypes.LPCWSTR])):
   function.restype, function.argtypes = result, inputs


class Header(ctypes.Structure):
   """Purpose: match Windows' BITMAPINFOHEADER."""

   _fields_ = [("size", wintypes.DWORD), ("width", wintypes.LONG),
               ("height", wintypes.LONG), ("planes", wintypes.WORD),
               ("bits", wintypes.WORD), ("rest", wintypes.DWORD*6)]


class Canvas:
   """Purpose: a picture in memory that Windows can show and write on."""

   def __init__(self, width: int, height: int):
      self.size = (width, height)
      header = Header(ctypes.sizeof(Header), width, -height, 1, 32)
      address = ctypes.c_void_p()
      self.device = gdi32.CreateCompatibleDC(None)
      self.bitmap = gdi32.CreateDIBSection(
         self.device, ctypes.byref(header), 0, ctypes.byref(address), None, 0)
      if not self.bitmap:
         raise OSError("Windows could not make the picture")
      gdi32.SelectObject(self.device, self.bitmap)
      gdi32.SetBkMode(self.device, 1)      # leave the picture behind text
      memory = (ctypes.c_ubyte*(width*height*4)).from_address(address.value)
      # ----- Blue, green, red, alpha; colours already scaled by alpha
      self.pixels = np.frombuffer(memory, np.uint8).reshape(height, width, 4)

   def write(self, text: str, font, colour: tuple, box: tuple, wrap=True):
      """Purpose: put text in (left, top, right, bottom), on a solid part."""
      gdi32.SelectObject(self.device, font)
      red, green, blue = colour
      gdi32.SetTextColor(self.device, red | green << 8 | blue << 16)
      user32.DrawTextW(
         self.device, text, -1, ctypes.byref(wintypes.RECT(*box)),
         NO_PREFIX | END_DOTS | (WORD_BREAK if wrap else RIGHT_LINE))
      gdi32.GdiFlush()
      # ----- Writing text clears the alpha of the pixels it touches
      left, top, right, bottom = box
      self.pixels[top:bottom, left:right, 3] = 255

   def show(self, window: int, corner=None, strength=255):
      """Purpose: make this the look of a window, and maybe move it."""
      size = wintypes.SIZE(*self.size)
      start = wintypes.POINT(0, 0)
      place = ctypes.byref(wintypes.POINT(*corner)) if corner else None
      # ----- Operation 0, flags 0, strength up to 255, use the alpha 1
      blend = (ctypes.c_ubyte*4)(0, 0, strength, 1)
      user32.UpdateLayeredWindow(
         window, None, place, ctypes.byref(size), self.device,
         ctypes.byref(start), 0, blend, USE_ALPHA)


   def free(self):
      """Purpose: give the memory back; the picture is gone then."""
      self.pixels = None
      gdi32.DeleteDC(self.device)
      gdi32.DeleteObject(self.bitmap)


def make_layered(window: int, more=0):
   """Purpose: let a window have see-through parts."""
   style = user32.GetWindowLongW(window, EXTENDED_STYLE)
   # ----- tkinter may have set its own kind of clearness; this ends it
   user32.SetWindowLongW(window, EXTENDED_STYLE, style & ~LAYERED)
   user32.SetWindowLongW(window, EXTENDED_STYLE,
                         style | LAYERED | NO_TASKBAR | more)


def font(name: str, height: int, weight: int):
   """Purpose: open an installed font; Windows fills in other scripts."""
   return gdi32.CreateFontW(-height, 0, 0, 0, weight, 0, 0, 0, 1, 0, 0,
                            SMOOTH, 0, name)


def sharp_scale() -> float:
   """Purpose: draw in real pixels; return the screen's zoom, 1.25 = 125%."""
   user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
   user32.SetThreadDpiAwarenessContext(PER_MONITOR)
   return user32.GetDpiForSystem()/96


def resized(picture: np.ndarray, scale: float) -> np.ndarray:
   """Purpose: shrink a picture smoothly, averaging what each pixel covers.
   Returns blue, green, red, alpha with the colours scaled by alpha.
   """
   data = picture.astype(np.float32)
   data[..., :3] *= data[..., 3:]/255
   for axis in (0, 1):
      old = data.shape[axis]
      new = round(old*scale)
      edges = np.linspace(0, old, new + 1)
      cells = np.arange(old)
      cover = np.clip(np.minimum(edges[1:, None], cells + 1)
                      - np.maximum(edges[:-1, None], cells), 0, None)
      cover /= cover.sum(axis=1, keepdims=True)
      data = np.moveaxis(np.tensordot(cover, data, (1, axis)), 0, axis)
   return np.round(data[..., [2, 1, 0, 3]]).astype(np.uint8)
