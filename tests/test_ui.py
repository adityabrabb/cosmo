"""Purpose: check reading, clicking and typing by name in a real window.

Usage: python tests/test_ui.py
It opens its own small window for about 20 seconds, so leave the mouse
and keyboard alone. Nothing leaves the PC.
"""
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent/"handsfree"))
import approval
import constants as C
import pc_ui
from quick_tools import focus, windows

TITLE = "Handsfree test form"
FORM = """
Add-Type -AssemblyName System.Windows.Forms
$form = New-Object Windows.Forms.Form -Property @{Text='%s'; Width=520
   Height=420}
$panel = New-Object Windows.Forms.FlowLayoutPanel -Property @{Dock='Fill'}
$form.Controls.Add($panel)
$note = New-Object Windows.Forms.Label -Property @{Text='Nothing yet'
   Width=400}
$panel.Controls.Add($note)
foreach ($name in 'Save','Delete all','Copy','Copy','Ask me') {
   $b = New-Object Windows.Forms.Button -Property @{Text=$name; Width=90}
   if ($name -eq 'Ask me') {
      $b.Add_Click({ [void][Windows.Forms.MessageBox]::Show($form,
         'This will erase your notes', 'Question', 'OKCancel') })
   } else { $b.Add_Click({ $note.Text = 'Pressed ' + $this.Text }) }
   $panel.Controls.Add($b) }
$tick = New-Object Windows.Forms.CheckBox -Property @{Text='Dark mode'}
$panel.Controls.Add($tick)
foreach ($name in 'Title','Search songs','Secret') {
   $box = New-Object Windows.Forms.TextBox -Property @{Width=400
      AccessibleName=$name}
   if ($name -eq 'Title') { $box.Text = 'my old draft' }
   if ($name -eq 'Secret') { $box.UseSystemPasswordChar = $true }
   $box.Add_KeyDown({ if ($_.KeyCode -eq 'Return') {
      $note.Text = 'Entered ' + $this.Text; $_.SuppressKeyPress = $true } })
   $panel.Controls.Add($box) }
[void]$form.ShowDialog()
"""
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


def run(tool, *inputs, yes=False, **more) -> tuple:
   """Purpose: call a tool; return its text, whether it asked, seconds."""
   reply["yes"] = yes
   # ----- The dialog's title is Question
   if "Question" not in windows().values():
      focus(next(w for w, t in windows().items() if t == TITLE))
   asked, began = len(questions), time.monotonic()
   try:
      text = tool(*inputs, **more)
   except Exception as error:
      text = f"Failed: {error}"
   return text, len(questions) > asked, time.monotonic() - began


def main() -> int:
   """Purpose: use the form as an agent would."""
   folder = Path(tempfile.mkdtemp())
   for name in ("QUESTION", "ANSWER", "REQUEST", "HEARD", "MARK"):
      setattr(approval, name, folder/f"{name}.json")
   # ----- PowerShell shows the form, but it is no command line
   C.TERMINALS = set()
   threading.Thread(target=user, daemon=True).start()
   form = subprocess.Popen(
      ["powershell", "-NoProfile", "-Command", FORM % TITLE],
      creationflags=subprocess.CREATE_NO_WINDOW)
   try:
      deadline = time.monotonic() + 15
      while TITLE not in windows().values() and time.monotonic() < deadline:
         time.sleep(0.2)
      focus(next(w for w, t in windows().items() if t == TITLE))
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
