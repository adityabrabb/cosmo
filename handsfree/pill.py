"""Purpose: the small floating window that shows what is happening."""
import queue
import tkinter as tk

import constants as C


class Pill:
   """Purpose: show the state; click to mute, drag to move, X to quit."""

   def __init__(self, on_mute, on_close):
      self.updates = queue.Queue()
      self.on_close = on_close
      self.root = tk.Tk()
      self.root.title("Handsfree PC")
      self.root.overrideredirect(True)
      self.root.attributes("-topmost", True)
      left = (self.root.winfo_screenwidth() - C.PILL_WIDTH)//2
      top = (self.root.winfo_screenheight() - C.PILL_HEIGHT
             - C.PILL_BOTTOM_GAP)
      self.root.geometry(f"{C.PILL_WIDTH}x{C.PILL_HEIGHT}+{left}+{top}")
      frame = tk.Frame(self.root, bg="#15181d")
      frame.pack(fill="both", expand=True)
      self.dot = tk.Label(frame, text="\u25cf", bg="#15181d",
                          font=("Segoe UI", 20))
      self.dot.pack(side="left", padx=(12, 6))
      close = tk.Label(frame, text="\u2715", bg="#15181d", fg="#8a8f98",
                       font=("Segoe UI", 12), cursor="hand2")
      close.pack(side="right", padx=12)
      close.bind("<Button-1>", lambda _: on_close())
      middle = tk.Frame(frame, bg="#15181d")
      middle.pack(side="left", fill="both", expand=True, pady=8)
      self.title = tk.Label(middle, bg="#15181d", fg="white", anchor="w",
                            font=("Segoe UI Semibold", 11))
      self.title.pack(fill="x")
      self.detail = tk.Label(middle, bg="#15181d", fg="#aab0ba",
                             anchor="w", font=("Segoe UI", 9))
      self.detail.pack(fill="x")
      for part in (frame, middle, self.dot, self.title, self.detail):
         part.bind("<ButtonPress-1>", self._press)
         part.bind("<B1-Motion>", self._drag)
         part.bind("<ButtonRelease-1>",
                   lambda _: None if self.moved else on_mute())
      # end for each clickable part
      self._apply("starting", "Loading speech and the agent")
      self.root.after(C.POLL_MS, self._poll)

   def _press(self, event):
      """Purpose: remember where a click or drag began."""
      self.moved = False
      self.grab = (event.x_root - self.root.winfo_x(),
                   event.y_root - self.root.winfo_y())

   def _drag(self, event):
      """Purpose: move the pill with the mouse."""
      self.moved = True
      self.root.geometry(f"+{event.x_root - self.grab[0]}"
                         f"+{event.y_root - self.grab[1]}")

   def show(self, state: str, detail: str = ""):
      """Purpose: change the display; safe to call from any thread."""
      self.updates.put((state, detail))

   def _apply(self, state: str, detail: str):
      """Purpose: draw one state."""
      label, colour = C.STATES[state]
      self.dot.config(fg=colour)
      self.title.config(text=label)
      self.detail.config(text=detail[:70])

   def _poll(self):
      """Purpose: draw updates sent by the worker thread."""
      while not self.updates.empty():
         state, detail = self.updates.get()
         if state == "close":
            self.root.destroy()
            return
         self._apply(state, detail)
      self.root.after(C.POLL_MS, self._poll)
