"""Purpose: photograph the dragon and a ring, and click on him.

Usage: python tests/test_look.py PICTURE.png      (Linux and Mac)
Leave the mouse alone for the three seconds it takes. Look at the picture
afterwards: it should show him, his question and a blue ring.
"""
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent/"cosmo"))
import approval
import here
from pill import Pill

system, keys = here.part("system"), here.part("keys")
RING = [300, 300, 460, 340]
BELLY = (240, 45)            # in him, and just beside him
BESIDE = (230, 1)
CLICK_SECONDS = 10           # GitHub's Mac can be very slow
clicks = []


def main(picture: str) -> int:
   """Purpose: show everything, save the picture and use the mouse."""
   for name in ("QUESTION", "ANSWER", "REQUEST", "HEARD", "MARK"):
      setattr(approval, name, Path(tempfile.mkdtemp())/"note.json")
   pill = Pill(lambda: clicks.append("mute"), lambda: clicks.append("close"))
   pill.show("approve", "Delete the file notes.txt? नमस्ते", "Claude")
   approval.write(approval.MARK, {"box": RING, "seconds": 3,
                                  "at": time.time()})
   after = pill.root.after
   scale = pill.scale/pill.glass.unit

   def click(spot: tuple):
      """Purpose: click a place in his window."""
      left, top = pill.glass.corner()
      # ----- From outside, as the user does; he must be able to notice
      threading.Thread(target=keys.click_at, args=(
         left + spot[0]*scale, top + spot[1]*scale)).start()

   def photograph():
      """Purpose: save the screen where the caller wants it."""
      before = set(shots())
      system.take_screenshot()
      shutil.move((set(shots()) - before).pop(), picture)

   def leave(deadline: float):
      """Purpose: close him once the click is there, or is not coming."""
      if "mute" in clicks or time.monotonic() > deadline:
         pill.root.destroy()
      else:
         after(50, lambda: leave(deadline))

   after(1200, photograph)
   after(2000, lambda: click(BESIDE))
   after(2400, lambda: clicks.append("then"))
   after(2500, lambda: click(BELLY))
   after(2600, lambda: leave(time.monotonic() + CLICK_SECONDS))
   pill.root.mainloop()
   passed = clicks == ["then", "mute"]
   print("PASS" if passed else "FAIL", " a click on him mutes, one beside "
         "him does not ", clicks)
   return not passed


def shots() -> list:
   """Purpose: list the saved screenshots."""
   return list((Path.home()/"Pictures"/"Screenshots").glob("*.png"))


if __name__ == "__main__":
   sys.exit(main(sys.argv[1]))
