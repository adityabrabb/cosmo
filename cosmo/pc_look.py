"""Purpose: look at the screen and click what has no name, such as a
drawing or a game, where DeskDive cannot do it (C.OWN_EYES).
"""
import time

import approval
import constants as C
import pc_ui
from here import part
from pc_send import front

eyes = part("eyes")
CLICKS = ("click", "double_click", "right_click", "scroll_up", "scroll_down")


def see_screen(small_text: bool = False) -> bytes:
   """Purpose: return a picture of the whole screen."""
   return eyes.picture(C.SHARP_WIDTH if small_text else C.LOOK_WIDTH)


def click_spot(x: float, y: float, how: str = "click") -> str:
   """Purpose: use the mouse at a place in the front window.
   x, y: parts of the whole screen, 0 to 1.
   """
   if how not in CLICKS or not (0 <= x <= 1 and 0 <= y <= 1):
      raise ValueError("x and y go from 0 to 1; how is one of "
                       + ", ".join(CLICKS))
   left, top = eyes.place(x, y)
   with pc_ui.look() as screen:
      edges = eyes.frame(screen.window)
      if not inside(left, top, edges):
         raise ValueError(f"that is not in {screen.title[:60]!r}, the front "
                          "window")
      if not how.startswith("scroll") and needs_yes(left, top, screen):
         around = C.SPOT_SIZE//2
         approval.write(approval.MARK, {
            "box": (left - around, top - around, left + around,
                    top + around),
            "seconds": C.APPROVAL_SECONDS, "at": time.time()})
         approval.require_yes(f"{how.replace('_', ' ').capitalize()} where "
                              f"the ring is, in {screen.title[:60]}?")
         if (front() != screen.window
               or eyes.frame(screen.window) != edges):
            raise RuntimeError("the window changed, so nothing was clicked")
      eyes.use_mouse(left, top, how)
   return "Done. Look again to see what changed"


def needs_yes(left: int, top: int, screen) -> bool:
   """Purpose: tell whether the user must allow a click at this place.
   Only something with a name can be known to be harmless.
   """
   there = []
   for control in screen.controls:
      box = control.box() if control.usable and control.name else None
      if box and inside(left, top, box):
         there.append(((box[2] - box[0])*(box[3] - box[1]), control))
   if not there:
      return True
   return pc_ui.risk(min(there, key=lambda one: one[0])[1], screen)


def inside(left: int, top: int, box: tuple) -> bool:
   """Purpose: tell whether a place is in a box."""
   return box[0] <= left < box[2] and box[1] <= top < box[3]
