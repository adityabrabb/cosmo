"""Purpose: check reading, clicking and typing by name in a real window.

Usage: python tests/test_ui.py
It opens its own small window for about 20 seconds, so leave the mouse
and keyboard alone. Nothing leaves the PC.
"""
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent/"cosmo"))
import approval
import constants as C
import forms
import pc_ui
from quick_tools import focus, windows

TITLE = "Cosmo test form"
failures = []
questions = []
reply = {"yes": False}


def check(name: str, passed: bool, detail=""):
   """Purpose: print and record one result."""
   print(f"{'PASS' if passed else 'FAIL'}  {name}  {str(detail)[:300]!r}",
         flush=True)
   if not passed:
      failures.append(name)


def user():
   """Purpose: answer every question the way the test wants."""
   while True:
      question = approval.read(approval.QUESTION)
      if question and question not in questions:
         questions.append(question)
         approval.write(approval.ANSWER, {"id": question["id"], **reply})
      time.sleep(0.05)


def opened(title: str) -> bool:
   """Purpose: look for a window; a Mac adds its program to the title."""
   return any(name.startswith(title) for name in windows().values())


def run(tool, *inputs, yes=False, **more) -> tuple:
   """Purpose: call a tool; return its text, whether it asked, seconds."""
   reply["yes"] = yes
   # ----- The dialog's title is Question
   if not opened("Question"):
      focus(next(w for w, t in windows().items() if t.startswith(TITLE)))
   asked, began = len(questions), time.monotonic()
   try:
      text = tool(*inputs, **more)
   except Exception as error:
      text = f"Failed: {error}"
   return text, len(questions) > asked, time.monotonic() - began


def check_spots():
   """Purpose: look at the screen and click places instead of names."""
   import pc_look

   def spot(name: str) -> tuple:
      """Purpose: find a control's middle as parts of the screen."""
      with pc_ui.look() as screen:
         left, top, right, bottom = screen.find(name, 1,
                                               any_kind=True).box()
      _, _, width, height = pc_look.eyes.desktop.manager.pointer()
      return (left + right)/2/width, (top + bottom)/2/height

   picture, _, took = run(pc_look.see_screen)
   check("sees the screen", picture[:2] == b"\xff\xd8" and len(picture) > 5000,
         f"{took:.2f} s {len(picture)}")
   text, asked, took = run(pc_look.click_spot, *spot("Save"))
   time.sleep(0.3)
   shown, _, _ = run(pc_ui.read_window)
   check("clicks a spot with a harmless name", "Pressed Save" in shown
         and not asked, f"{took:.2f} s {text} {shown}")
   place = spot("Delete all")
   text, asked, _ = run(pc_look.click_spot, *place)
   shown, _, _ = run(pc_ui.read_window)
   check("a risky spot needs a yes", asked and "Failed" in text
         and "Pressed Delete" not in shown, text)
   text, asked, _ = run(pc_look.click_spot, *place, yes=True)
   time.sleep(0.3)
   shown, _, _ = run(pc_ui.read_window)
   check("...and gets it", asked and "Pressed Delete" in shown, text)
   text, asked, _ = run(pc_look.click_spot, *spot("Pressed Delete all"))
   check("a spot that is no button needs a yes", asked, text)
   text, asked, _ = run(pc_look.click_spot, 0.999, 0.5)
   check("never clicks beside the window", "not in" in text, text)


def main() -> int:
   """Purpose: use the form as an agent would."""
   folder = Path(tempfile.mkdtemp())
   for name in ("QUESTION", "ANSWER", "REQUEST", "HEARD", "MARK"):
      setattr(approval, name, folder/f"{name}.json")
   # ----- PowerShell shows the form, but it is no command line
   C.TERMINALS = set()
   threading.Thread(target=user, daemon=True).start()
   form = forms.form(TITLE)
   try:
      deadline = time.monotonic() + 15
      while not opened(TITLE) and time.monotonic() < deadline:
         time.sleep(0.2)
      focus(next(w for w, t in windows().items() if t.startswith(TITLE)))
      text, _, took = run(pc_ui.read_window)
      check("reads the window", "button: Save" in text
            and "(password)" in text, text)
      print(f"      read in {took:.2f} s")
      text, asked, took = run(pc_ui.click, "save")
      check("clicks at once", "Pressed Save" in text and not asked, text)
      print(f"      clicked in {took:.2f} s")
      text, asked, _ = run(pc_ui.click, "Delete all")
      check("a risky button needs a yes", asked and "Failed" in text, text)
      text, _, _ = run(pc_ui.read_window)
      check("...and a no is a no", "Pressed Delete" not in text)
      text, asked, _ = run(pc_ui.click, "Delete all", yes=True)
      check("...and a yes is a yes", asked and "Pressed Delete" in text, text)
      text, _, _ = run(pc_ui.click, "Copy")
      check("asks which of two", "several" in text, text)
      text, _, _ = run(pc_ui.click, "Copy", 2)
      check("clicks the second", "Pressed Copy" in text, text)
      text, asked, _ = run(pc_ui.click, "Save", then=["Delete all", "Save"])
      check("a row of clicks stops at a no", asked and "clicked Save, but "
            "not Delete all" in text, text)
      approval.remove(approval.MARK)
      text, _, _ = run(pc_ui.point_at, "Save")
      check("points without clicking", "ring is around" in text and
            approval.read(approval.MARK), text)
      text, _, _ = run(pc_ui.click, "dark mode")
      check("ticks a box", "Dark mode (on)" in text, text)
      text, _, _ = run(pc_ui.click, "Bananas")
      check("says if it is not there", "Failed: nothing" in text, text)
      text, asked, _ = run(pc_ui.type_into, "Title", "new")
      check("keeps the user's draft", asked and "Failed" in text, text)
      text, asked, _ = run(pc_ui.type_into, "Title", "new title", yes=True)
      check("replaces it after a yes", asked and "Typed" in text, text)
      text, asked, _ = run(pc_ui.type_into, "Title", "newer")
      check("may replace its own text", not asked and "Typed" in text, text)
      text, _, _ = run(pc_ui.type_into, "Title", "x", search=True)
      check("no Enter outside a search box", "Failed" in text, text)
      text, _, _ = run(pc_ui.type_into, "Search songs", "blue", search=True)
      check("searches", "Entered blue" in text, text)
      text, _, _ = run(pc_ui.type_into, "Secret", "abc")
      check("never types passwords", "Failed" in text, text)
      if C.OWN_EYES:
         check_spots()
      text, _, took = run(pc_ui.click, "Ask me")
      check("a dialog does not block it", "erase your notes" in text
            and took < 5, f"{took:.1f} s {text}")
      text, asked, _ = run(pc_ui.click, "OK")
      check("OK to something risky needs a yes", asked, text)
   finally:
      form.kill()
   return len(failures)


if __name__ == "__main__":
   sys.exit(bool(main()))
