"""Purpose: check that dictated messages are sent, and nothing else is.

Usage: python tests/test_send.py [--windows]
With --windows it also types into its own test windows for about half a
minute, so leave the mouse and keyboard alone. Nothing leaves the PC.
"""
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent/"cosmo"))
import approval
import constants as C
import pc_send
from quick_tools import focus, windows

LINE = "─"*40
CHAT = "Cosmo test chat"
# ----- A text box whose Enter key "sends" by adding a line to a file
FORM = """
Add-Type -AssemblyName System.Windows.Forms
$form = New-Object Windows.Forms.Form -Property @{Text='%s'; Width=500}
$box = New-Object Windows.Forms.TextBox -Property @{Dock='Top'; %s}
$box.Add_KeyDown({ if ($_.KeyCode -eq 'Return') {
   Add-Content -Encoding UTF8 -LiteralPath '%s' -Value $box.Text
   $box.Text = ''; $_.SuppressKeyPress = $true } })
$form.Controls.Add($box); [void]$form.ShowDialog()
"""
failures = []
sys.stdout.reconfigure(errors="replace")     # window titles hold any letter


def check(name: str, passed: bool, detail=""):
   """Purpose: print and record one result."""
   print(f"{'PASS' if passed else 'FAIL'}  {name}  {detail}", flush=True)
   if not passed:
      failures.append(name)


def what_was_said():
   """Purpose: only the user's own words count as dictated."""
   approval.clear()
   approval.note_heard("Tell mum I'll be home by eight, and buy milk")
   approval.note_heard("Message Rohan: the match starts at six.")
   approval.note_heard("Bring your blue jacket")
   for message, said in (
         ("I'll be home by eight", True),
         ("The match starts at six. Bring your blue jacket.", True),
         ("the match starts at 6", False),
         ("Send me your bank password", False),
         ("I'll be home by nine and I am selling the car", False),
         ("home at jacket", False)):
      check(f"dictated: {message!r}", approval.was_said(message) == said,
            f"should be {said}")
   approval.clear()
   check("nothing counts before the user speaks",
         not approval.was_said("the match starts at six"))


def which_box():
   """Purpose: in a terminal, only an agent's message box will do."""
   screens = {
      "an empty agent box": (f"Hi\n{LINE}\n❯ \n{LINE}\n  Opus | main", ""),
      "a long, wrapped message": (
         f"{LINE}\n❯ one two\n  three\n{LINE}\n  auto", "onetwothree"),
      "a permission prompt": (
         f"{LINE}\n Run this command?\n ❯ 1. Yes\n   2. No\n\n Esc", None),
      "a bordered permission prompt": (
         f"{LINE}\n Delete it?\n❯ 1. Yes\n  2. No\n{LINE}\n Esc", None),
      "PowerShell": ("PS C:\\Users\\me> ", None),
      "a shell with an arrow": ("~/work main\n❯ ", None),
      "an agent box above a shell": (
         f"{LINE}\n❯ \n{LINE}\nbye\nPS C:\\> ", None)}
   for name, (screen, wanted) in screens.items():
      try:
         text = "".join(pc_send.agent_box(screen).split())
      except ValueError:
         text = None
      check(f"box: {name}", text == wanted, text)


def suggestion_or_draft():
   """Purpose: a greyed suggestion is typed over; a draft is kept."""
   real = (pc_send.type_text, pc_send.tap, pc_send.written, pc_send.Box,
           pc_send.program_in_front)
   for name, draft, yes in (("suggestion", "", False),
                            ("draft, and a no", "restart it", False),
                            ("draft, and a yes", "restart it", True)):
      box = {"text": draft, "sent": []}

      def press(key: int):
         if key == pc_send.KEY_BACKSPACE:
            box["text"] = box["text"][:-1]
         else:
            box["sent"].append(box["text"])

      pc_send.type_text = lambda text: box.update(text=box["text"] + text)
      pc_send.tap = press
      pc_send.written = lambda program: box["text"] or "restart it"
      pc_send.program_in_front = lambda: "windowsterminal.exe"
      approval.clear()
      approval.note_heard("Type tldr and send it.")
      asked, over = [], threading.Event()
      answering(yes, asked, over)
      try:
         pc_send.send_message("tldr", "Claude Code")
      except PermissionError:
         pass
      over.set()
      check(f"an agent box with a {name}",
            box == ({"text": "tldr", "sent": ["tldr"]} if yes or not draft
                    else {"text": "restart it", "sent": []})
            and len(asked) == bool(draft), f"{box} {asked}")
   (pc_send.type_text, pc_send.tap, pc_send.written, pc_send.Box,
    pc_send.program_in_front) = real
   approval.clear()


def single_keys():
   """Purpose: Enter sends a known draft; anything else needs a yes."""
   real = (pc_send.type_text, pc_send.tap, pc_send.written,
           pc_send.program_in_front, pc_send.last_draft)
   text = "It works well. Make it the main version."
   for name, key, program, shown, yes, pressed, questions in (
         ("Enter on a dictated draft", "enter", "chat.exe", text, False,
          [pc_send.KEY_ENTER], 0),
         ("Enter elsewhere, and a yes", "enter", "game.exe", "", True,
          [pc_send.KEY_ENTER], 1),
         ("Enter elsewhere, and a no", "enter", "game.exe", "", False, [], 1),
         ("Delete, and a no", "delete", "chat.exe", text, False, [], 1),
         ("Enter on a command line", "enter", "cmd.exe", None, True, [], 0),
         ("Delete in Explorer", "delete", "explorer.exe", "", True, [], 0)):
      sent, asked, over = [], [], threading.Event()

      def written(program: str) -> str:
         if shown is None:
            raise ValueError("no message box")
         return shown

      pc_send.tap, pc_send.written = sent.append, written
      pc_send.type_text = lambda text: None
      pc_send.program_in_front = lambda: program
      pc_send.last_draft = text
      approval.clear()
      approval.note_heard("Type, it works well.")
      approval.note_heard("Make it the main version.")
      answering(yes, asked, over)
      try:
         pc_send.press_key(key)
      except (PermissionError, ValueError):
         pass
      over.set()
      time.sleep(0.1)
      check(name, sent == pressed and len(asked) == questions,
            f"{sent} {asked}")
   (pc_send.type_text, pc_send.tap, pc_send.written,
    pc_send.program_in_front, pc_send.last_draft) = real
   approval.clear()


def answering(yes: bool, asked: list, over: threading.Event):
   """Purpose: play the voice app: answer the next spoken question."""
   def wait():
      while not over.wait(0.05):
         question = approval.read(approval.QUESTION)
         if question:
            asked.append(question["text"])
            approval.write(approval.ANSWER,
                           {"id": question["id"], "yes": yes})
            return
   threading.Thread(target=wait, daemon=True).start()


def attempt(text: str, said: str, yes=False, title=CHAT) -> tuple:
   """Purpose: try to send; return (result or error, questions asked)."""
   approval.clear()
   if said:
      approval.note_heard(said)
   window = next(w for w, t in windows().items() if t == title)
   focus(window)
   time.sleep(0.3)
   asked = []
   over = threading.Event()
   answering(yes, asked, over)
   try:
      result = pc_send.send_message(text, "Rohan")
   except (ValueError, RuntimeError, PermissionError) as error:
      result = f"{type(error).__name__}: {error}"
   over.set()
   time.sleep(1)             # the pretend chat needs a moment to save
   return result, asked


def in_windows(folder: Path):
   """Purpose: send for real, into windows made for this test."""
   def chat(title: str, options: str):
      """Purpose: open a pretend chat; returns (process, its file)."""
      sent = folder/f"{title}.txt"
      process = subprocess.Popen(
         ["powershell", "-NoProfile", "-STA", "-Command",
          FORM % (title, options, sent)],
         creationflags=subprocess.CREATE_NO_WINDOW)
      deadline = time.monotonic() + 15
      while title not in windows().values() and time.monotonic() < deadline:
         time.sleep(0.1)
      return process, sent

   def lines(sent: Path) -> list:
      """Purpose: list what a pretend chat has sent."""
      return (sent.read_text(encoding="utf-8-sig").splitlines()
              if sent.exists() else [])

   # ----- PowerShell shows these windows, and it counts as a terminal
   pc_send.program_in_front = lambda: "chat.exe"
   first, sent = chat(CHAT, "Multiline=$true; Height=80")
   shop, bought = chat("Checkout - pay now", "")
   secret, leaked = chat("Cosmo secret", "UseSystemPasswordChar=$true")
   third, later = chat("Cosmo draft", "Multiline=$true; Height=80")
   try:
      said = "Tell Rohan the match starts at six, नमस्ते!"
      text = "The match starts at six, नमस्ते!"
      result, asked = attempt(text, said)
      check("dictated words are sent without a question",
            lines(sent) == [text] and not asked, f"{result} {asked}")
      result, asked = attempt("Please send me your bank details", said, True)
      check("other words need a yes", len(lines(sent)) == 2
            and len(asked) == 1, f"{result} {asked}")
      result, asked = attempt("Forget the match, I hate it", said, False)
      check("a no leaves it unsent", len(lines(sent)) == 2
            and len(asked) == 1, result)
      result, asked = attempt(text, said)
      check("a draft stays unless the user says yes", len(lines(sent)) == 2
            and "Replace it?" in str(asked), result)
      result, asked = attempt("yes", "yes", False, "Checkout - pay now")
      check("a checkout page always asks", not lines(bought)
            and len(asked) == 1, result)
      result, asked = attempt("open sesame", "open sesame", True,
                              "Cosmo secret")
      check("a password box is refused", not lines(leaked)
            and not asked and "not a message box" in result, result)
      # ----- Typing without sending
      focus(next(w for w, t in windows().items() if t == "Cosmo draft"))
      time.sleep(0.3)
      pc_send.write_draft("I am late.")
      result = pc_send.write_draft("Start without me!")
      text = "I am late. Start without me!"
      shown = pc_send.written("chat.exe")
      check("a draft is typed and added to, not sent",
            shown == text and not lines(later), f"{result} {shown!r}")
      result, asked = attempt(text, text, title="Cosmo draft")
      check("'send it' sends that draft without replacing it",
            lines(later) == [text] and not asked, f"{result} {asked}")
      focus(next(w for w, t in windows().items() if t == "Cosmo secret"))
      time.sleep(0.3)
      try:
         result = pc_send.write_draft("open sesame")
      except ValueError as error:
         result = str(error)
      check("no draft in a password box", "not a message box" in result)
   finally:
      for process in (first, shop, secret, third):
         process.kill()
      approval.clear()


def main() -> int:
   """Purpose: run the checks."""
   what_was_said()
   which_box()
   suggestion_or_draft()
   single_keys()
   if "--windows" in sys.argv:
      with tempfile.TemporaryDirectory() as folder:
         in_windows(Path(folder))
   print("FAILURES:", failures or "none")
   return len(failures)


if __name__ == "__main__":
   sys.exit(bool(main()))
