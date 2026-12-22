"""Purpose: draw a soft ring around a button, to show where it is.

The tool server knows where the button is and leaves a note; the app,
which already draws the dragon, shows the ring. The mouse and keyboard
go straight through it.
"""
import time
import tkinter as tk
from ctypes import wintypes

import numpy as np

import approval
import constants as C
import layered

CLICK_THROUGH, NO_FOCUS = 0x20, 0x08000000
HIDE, SHOW_QUIETLY = 0, 8
FRAME_MS = 25


def ring(width: int, height: int, scale: float) -> np.ndarray:
   """Purpose: draw a rounded outline with a faint glow.
   Returns blue, green, red, alpha with the colours scaled by alpha.
   """
   edge = C.MARK_EDGE*scale
   corner = min(C.MARK_CORNER*scale, width/2 - edge, height/2 - edge)
   across = np.abs(np.arange(width) + 0.5 - width/2)
   down = np.abs(np.arange(height) + 0.5 - height/2)
   x = (across - (width/2 - edge - corner))[None, :].astype(np.float32)
   y = (down - (height/2 - edge - corner))[:, None].astype(np.float32)
   # ----- Distance of every pixel from the outline
   far = np.abs(np.hypot(np.maximum(x, 0), np.maximum(y, 0))
                + np.minimum(np.maximum(x, y), 0) - corner)
   line = np.clip(C.MARK_LINE*scale/2 + 0.5 - far, 0, 1)
   glow = C.MARK_GLOW*np.clip(1 - far/edge, 0, 1)**2
   alpha = np.maximum(line, glow)[..., None]
   red, green, blue = C.MARK_COLOUR
   return np.round(alpha*np.array([blue, green, red, 255])).astype(np.uint8)


class Mark:
   """Purpose: own the one window that shows rings."""

   def __init__(self, root, scale: float):
      self.scale = scale
      self.canvas = None
      self.seen = 0
      self.began = self.ends = 0.0
      approval.remove(approval.MARK)
      self.top = tk.Toplevel(root)
      self.top.title("")
      self.top.overrideredirect(True)
      self.top.attributes("-topmost", True)
      self.top.geometry("1x1+0+0")
      self.top.update_idletasks()
      self.window = int(self.top.wm_frame(), 16)
      layered.make_layered(self.window, CLICK_THROUGH | NO_FOCUS)
      layered.user32.ShowWindow(wintypes.HWND(self.window), HIDE)

   def check(self):
      """Purpose: show a new note's ring; costs one look at a folder."""
      try:
         changed = approval.MARK.stat().st_mtime_ns
      except OSError:
         return
      if changed == self.seen:
         return
      self.seen = changed
      note = approval.read(approval.MARK)
      if note and time.time() - note["at"] < 2:
         self._start(note["box"], note["seconds"])

   def _start(self, box: list, seconds: float):
      """Purpose: draw the ring just outside the button."""
      gap = round((C.MARK_EDGE + C.MARK_GAP)*self.scale)
      left, top, right, bottom = box
      width, height = right - left + 2*gap, bottom - top + 2*gap
      running = self.canvas is not None
      self._free()
      self.canvas = layered.Canvas(width, height)
      self.canvas.pixels[:] = ring(width, height, self.scale)
      self.began = time.monotonic()
      self.ends = self.began + seconds
      self.corner = (left - gap, top - gap)
      # ----- tkinter must know the size too, or it changes it back
      self.top.geometry(f"{width}x{height}+{left - gap}+{top - gap}")
      self.top.update_idletasks()
      # ----- tkinter resets the see-through mode when it shows a window
      layered.make_layered(self.window, CLICK_THROUGH | NO_FOCUS)
      self.canvas.show(self.window, self.corner, 0)
      layered.user32.ShowWindow(wintypes.HWND(self.window), SHOW_QUIETLY)
      if not running:
         self._fade()

   def _fade(self):
      """Purpose: let the ring come and go gently."""
      now = time.monotonic()
      if now >= self.ends:
         layered.user32.ShowWindow(wintypes.HWND(self.window), HIDE)
         self._free()
         return
      strength = min(1, (now - self.began)/C.MARK_FADE_IN,
                     (self.ends - now)/C.MARK_FADE_OUT)
      self.canvas.show(self.window, self.corner,
                       round(255*C.MARK_STRENGTH*strength))
      self.top.after(FRAME_MS, self._fade)

   def _free(self):
      """Purpose: give the picture's memory back."""
      if self.canvas:
         self.canvas.free()
         self.canvas = None
