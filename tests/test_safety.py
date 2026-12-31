"""Purpose: check the rules that keep risky things behind a yes.

Usage: python tests/test_safety.py
Takes a second. It opens, changes and clicks nothing.
"""
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parent.parent/"cosmo"))
import approval
import constants as C
import here
import pc_files
import pc_send
import pc_ui
import settings
from control import BUTTON, LINK
from speech import is_quit

# ----- A script, and a file that runs by itself, on this system
SCRIPT, SELF_RUNNING = {
   "windows": ("backup.bat", "Documents/WindowsPowerShell/profile.ps1"),
   "linux": ("backup.sh", "bin/ls"),
   "mac": ("backup.command", "Applications/Notes.app"),
}[here.SYSTEM]
failures = []


def check(name: str, passed: bool):
   """Purpose: print and record one result."""
   print(f"{'PASS' if passed else 'FAIL'}  {name}")
   if not passed:
      failures.append(name)


def refuses(action, *inputs) -> bool:
   """Purpose: tell whether an action is turned down."""
   try:
      action(*inputs)
   except ValueError:
      return True
   return False


def clicks():
   """Purpose: risky names and places ask, everyday ones do not."""
   for name, kind, title, others, asks in (
         ("OK", BUTTON, "Run", [], True),
         ("Start", BUTTON, "Format Local Disk (C:)", [], True),
         ("Yes", BUTTON, "Notes", ["This cannot be undone."], True),
         ("Permanently delete my account and all of my data", LINK,
          "Settings", [], True),
         (SCRIPT, LINK, "Search", [], True),
         ("Approve", BUTTON, "GitHub", [], True),
         ("Sam: did you delete the old photos from the trip?", LINK,
          "Inbox", [], False),
         ("OK", BUTTON, "Notes", ["Saved"], False),
         ("Format", BUTTON, "Document - Word", [], False),
         ("Next", BUTTON, "Slides", [], False)):
      control = SimpleNamespace(name=name, kind=kind)
      screen = SimpleNamespace(
         title=title, program="test.exe",
         controls=[SimpleNamespace(name=other) for other in others])
      check(f"{name!r} in {title!r} {'asks' if asks else 'does not ask'}",
            pc_ui.risk(control, screen) == asks)
   # end for each control


def messages():
   """Purpose: only the user's own harmless words go without a yes."""
   approval.HEARD = Path(tempfile.mkdtemp())/"heard.json"
   for said, text, title, program, asks in (
         ("Don't send it yet", "send", "WhatsApp", "whatsapp.exe", True),
         ("Reply okay", "Okay", "WhatsApp", "whatsapp.exe", False),
         ("Type tldr and send it", "tldr", "WhatsApp", "whatsapp.exe",
          False),
         ("Tell Sam no", "No", "WhatsApp", "whatsapp.exe", False),
         ("Ask it to delete my old drafts", "Delete my old drafts",
          "Claude", "claude.exe", True),
         ("Tell Sam I will delete the old drafts",
          "I will delete the old drafts", "WhatsApp", "whatsapp.exe",
          False)):
      approval.remove(approval.HEARD)
      approval.note_heard(said)
      check(f"after {said!r}, {text!r} to {title} "
            f"{'asks' if asks else 'is sent'}",
            pc_send.needs_yes(text, title, program) == asks)
   # end for each message


def files():
   """Purpose: places whose files run by themselves are off limits."""
   home = Path.home()
   for place in (C.PROJECT_DIR/"claude.exe", C.APP_DIR/"json.py",
                 home/SELF_RUNNING):
      check(f"nothing may be put at {place.name}",
            refuses(pc_files.changeable, place))
   check("a normal place is fine",
         not refuses(pc_files.changeable, home/"Documents"/"notes.txt"))
   check("hidden folders are off limits",
         refuses(pc_files.in_home, ".config/autostart/a.pdf"))
   if here.SYSTEM != "windows":
      return
   begun = time.monotonic()
   check("a network folder is refused without a look at it",
         refuses(pc_files.in_home, r"\\192.0.2.1\share\a.pdf")
         and time.monotonic() - begun < 0.5)
   check("no hidden streams",
         refuses(pc_files.in_home, "Downloads/a.pdf:Zone.Identifier"))


def configs():
   """Purpose: a broken config.toml is explained, never guessed at."""
   path = Path(tempfile.mkdtemp())/"config.toml"
   check("no file is fine", settings.load(path) == ({}, ""))
   for content, good in (
         ('agent = "local"'.encode("utf-8-sig"), True),
         ('agent = "local"'.encode("utf-16"), True),
         (b"agent = local", False), (b'pause_seconds = "1"', False),
         (b'voce = "amy"', False), (b'name = "Iron Man"', False),
         (b"voice_speed = true", False)):
      path.write_bytes(content)
      values, problem = settings.load(path)
      check(f"{content!r}: {problem or 'fine'}",
            (values == {"agent": "local"}) if good else bool(problem))
   example = C.PROJECT_DIR/"config.example.toml"
   check("the example is valid", not settings.load(example)[1])
   path.write_text("\n".join(
      line[2:] if line.startswith("# ") and " = " in line else line
      for line in example.read_text(encoding="utf-8").splitlines()),
      encoding="utf-8")
   check("so is the example with every line in use",
         not settings.load(path)[1])


def goodbyes():
   """Purpose: only a clear request closes the app."""
   for text, quits in (
         ("Close yourself.", True), (f"Goodbye, {C.NAME}.", True),
         (f"Close {C.NAME}.", True), (f"Turn {C.NAME}", False),
         (f"Stop, {C.NAME}.", False), ("Close Chrome.", False)):
      check(f"{text!r} {'closes' if quits else 'does not close'} him",
            is_quit(text) == quits)


goodbyes()
clicks()
messages()
files()
configs()
print("\nFailed: " + ", ".join(failures) if failures else "\nNo failures")
sys.exit(bool(failures))
