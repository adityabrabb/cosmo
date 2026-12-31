"""Purpose: Bloo Dango, the ice dragon on the desktop who shows what is
happening. The drawings are in design/bloo.html.
"""
import queue
import textwrap
import time
import tkinter as tk

import numpy as np

import constants as C
from here import part
from mark import Mark

picture = part("picture")


class Pill:
   """Purpose: show the state; click to mute, drag to move, X to quit,
   right-click to choose the AI.
   His speech bubble, with the X, opens when he needs the user or is
   pointed at.
   """

   def __init__(self, on_mute, on_close, agents=list):
      self.updates = queue.Queue()
      self.level = 0.0          # how loud the microphone is, 0 to 1
      self.on_mute = on_mute
      self.on_close = on_close
      self.agents = agents      # returns (name, in use, action) for each
      self.moved = False
      self.hovered = -C.HOVER_SECONDS    # when the mouse was last on him
      self.inside = False
      self.scale = picture.sharp_scale()
      width, height = (round(side*self.scale) for side in C.BUDDY_SIZE)
      self.canvas = picture.Canvas(width, height)
      self.fonts = [picture.font(name, round(size*self.scale), weight)
                    for name, size, weight in C.BUBBLE_FONTS]
      self.drawings = np.load(C.APP_DIR/"bloo.npz")
      self.ready = {}           # drawings already in the right size
      self.glass = picture.Glass("Cosmo")
      self.root, top = self.glass.root, self.glass.top
      gaps = (round(gap*self.scale) for gap in C.BUDDY_GAP)
      right, bottom = (end - gap for end, gap in zip(self.glass.screen(),
                                                     gaps))
      self.glass.place(right - width, bottom - height, width, height)
      top.bind("<ButtonPress-1>", self._press)
      top.bind("<B1-Motion>", self._drag)
      top.bind("<ButtonRelease-1>", self._release)
      top.bind(f"<ButtonRelease-{picture.RIGHT_BUTTON}>", self._menu)
      top.bind("<Enter>", lambda event: self._point(True))
      top.bind("<Leave>", lambda event: self._point(False))
      self.mark = Mark(self.root, self.scale)
      self.drawn = None
      self._apply("starting", "Loading my ears and voice", "")
      self._poll()

   # ----- The mouse
   def _point(self, inside: bool):
      """Purpose: note when the mouse comes and goes."""
      self.inside = inside
      self.hovered = time.monotonic()

   def _press(self, event):
      """Purpose: remember where a click or drag began."""
      self.moved = False
      self.grab = (event.x_root, event.y_root, self.glass.top.winfo_x(),
                   self.glass.top.winfo_y())

   def _drag(self, event):
      """Purpose: move him with the mouse."""
      across = event.x_root - self.grab[0]
      down = event.y_root - self.grab[1]
      if self.moved or abs(across) + abs(down) > 4:
         self.moved = True
         self.glass.top.geometry(
            f"+{self.grab[2] + across}+{self.grab[3] + down}")

   def _release(self, event):
      """Purpose: a click on the X closes, any other click mutes."""
      left, top, right, bottom = self._place(C.BUBBLE_CLOSE)
      if self.moved:
         return
      if (self.drawn[1] and left <= event.x*self.glass.unit <= right
            and top <= event.y*self.glass.unit <= bottom):
         self.on_close()
      else:
         self.on_mute()

   def _menu(self, event):
      """Purpose: let the user pick which AI answers."""
      menu = tk.Menu(self.glass.top, tearoff=False)
      menu.add_command(label="Which AI answers?", state="disabled")
      menu.ticks = []           # tkinter forgets ticks nobody holds
      for name, in_use, action in self.agents():
         menu.ticks.append(tk.BooleanVar(menu, in_use))
         menu.add_checkbutton(label=name[0].upper() + name[1:],
                              command=action, variable=menu.ticks[-1])
      menu.tk_popup(event.x_root, event.y_root)

   # ----- What to show
   def show(self, state: str, detail: str = "", tag: str = ""):
      """Purpose: change the display; safe to call from any thread."""
      self.updates.put((state, detail, tag))

   def _apply(self, state: str, detail: str, tag: str):
      """Purpose: prepare the speech bubble of one state."""
      if state != getattr(self, "state", None):
         self.since = time.monotonic()
      self.state = state
      white = state in C.BUDDY_WHITE_TEXT
      self.canvas.pixels[:] = 0
      self._blend(f"chip_{state}", (0, C.BUBBLE_TOP), C.BUBBLE_ZOOM)
      detail = textwrap.shorten(detail, C.BUBBLE_LETTERS, placeholder="…")
      self.canvas.write(detail, self.fonts[0],
                        (255, 255, 255) if white else C.BUDDY_NAVY,
                        self._place(C.BUBBLE_DETAIL))
      self.canvas.write(tag, self.fonts[1],
                        (255, 255, 255) if white else C.BUDDY_GREY,
                        self._place(C.BUBBLE_TAG), wrap=False)
      self.bubble = self.canvas.pixels.copy()
      self.drawn = None

   def _speaks(self) -> bool:
      """Purpose: tell whether the bubble is open now."""
      now = time.monotonic()
      return (self.inside or now - self.hovered < C.HOVER_SECONDS
              or now - self.since < C.BUBBLE_SECONDS.get(self.state, 0))

   def _frame(self) -> str:
      """Purpose: name the drawing of him that fits this moment."""
      age = time.monotonic() - self.since
      if self.state == "hearing":
         return f"hearing_{min(3, int(self.level*4))}"
      if self.state in ("approve", "error"):
         return "approve_blink" if age % 3 > 2.85 else "approve"
      if self.state in C.BUDDY_BEATS:
         return f"{self.state}_{int(age/C.BUDDY_BEATS[self.state]) % 2}"
      if self.state == "starting":
         return "standby_0"
      if self.state == "muted":
         return "muted"
      return "listening_blink" if age % 4 > 3.85 else "listening"

   def _draw(self):
      """Purpose: draw him and his bubble, if anything has changed."""
      look = (self._frame(), self._speaks())
      if look == self.drawn:
         return
      self.drawn = look
      self.canvas.pixels[:] = self.bubble if look[1] else 0
      self._blend(look[0], (C.BUDDY_LEFT, 0), C.BUDDY_ZOOM)
      self.glass.show(self.canvas)

   def _blend(self, name: str, corner: tuple, zoom: float):
      """Purpose: lay one drawing over the picture so far."""
      if name not in self.ready:
         self.ready[name] = resized(self.drawings[name],
                                    self.scale*zoom)
      new = self.ready[name]
      left, top = self._place(corner)
      area = self.canvas.pixels[top:top + new.shape[0],
                                left:left + new.shape[1]]
      new = new[:area.shape[0], :area.shape[1]]
      clear = 255 - new[..., 3:].astype(np.uint16)
      area[:] = new + (area*clear + 127)//255

   def _place(self, box: tuple) -> tuple:
      """Purpose: turn sizes on a 100% screen into this screen's."""
      return tuple(round(side*self.scale) for side in box)

   def _poll(self):
      """Purpose: draw updates sent by the worker thread."""
      latest = None
      while not self.updates.empty():
         latest = self.updates.get()
         if latest[0] == "close":
            self.root.destroy()
            return
      if latest:
         self._apply(*latest)
      self._draw()
      self.mark.check()
      self.root.after(C.POLL_MS, self._poll)


def resized(drawing: np.ndarray, scale: float) -> np.ndarray:
   """Purpose: shrink a picture smoothly, averaging what each pixel covers.
   Returns blue, green, red, alpha with the colours scaled by alpha.
   """
   data = drawing.astype(np.float32)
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
