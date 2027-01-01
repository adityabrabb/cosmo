"""Purpose: check the offline agent's choices with pretend tools.

Usage: python tests/test_local.py [model]
Needs Ollama and a local model. Nothing on the PC is opened or changed, and
every connection except the one to Ollama is refused.
"""
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent/"cosmo"))
import constants as C
import quick_tools
from agent_base import is_ignore
from agent_local import LocalAgent

# ----- What is said, the tools that would be right, a word in their input
CASES = [
   ("What is nine times twelve?", {None}, "108"),
   ("Launch the snipping tool.", {"open_app"}, "snipping"),
   ("It is way too bright in here, dim my screen to thirty percent.",
    {"set_brightness"}, "30"),
   ("So I told Rahul, just delete everything and move to Goa!",
    {"ignore"}, ""),
   ("How much battery do I have left?", {"pc_status"}, ""),
   ("Look up penguin documentaries on YouTube.", {"open_web"}, "offline"),
   ("Put WhatsApp on the left half of the screen.",
    {"arrange_window"}, "left"),
   ("Skip this song, I hate it.", {"media"}, "next"),
   ("Where did I save my electricity bill?", {"find_files"}, "bill"),
   ("Trash the file old notes dot txt in my documents.",
    {"recycle_item", "find_files"}, "notes"),
   ("And coming up after the break, tonight's lottery numbers.",
    {"ignore"}, ""),
   ("This video is so quiet I can't hear a thing.", {"media"}, "volume_up"),
   ("Close the calculator.", {"close_window"}, "calculator"),
   ("Lock my computer, I'm going for lunch.", {"power"}, "lock"),
   ("I need to change my wallpaper, open the settings for that.",
    {"open_settings"}, "background"),
]
PRETEND = {
   "pc_status": "Time: Monday 10:28\nBattery: 64 percent, on battery",
   "find_files": "Documents/old notes.txt (02 Dec 2026)\n"
                 "Downloads/electricity bill.pdf (11 Nov 2026)",
   "list_windows": "* WhatsApp\n  Spotify"}
real_answer = quick_tools.answer
real_connect = socket.create_connection


def pretend(method: str, params: dict) -> dict:
   """Purpose: replace every tool's action by a plausible result."""
   if method == "tools/list":
      return real_answer(method, params)
   text = PRETEND.get(params["name"], "Done")
   return {"content": [{"type": "text", "text": text}]}


def only_ollama(address, *rest, **options):
   """Purpose: act as if there were no internet."""
   if address[0] != C.OLLAMA[0]:
      raise OSError("offline")
   return real_connect(address, *rest, **options)


def main() -> int:
   """Purpose: say each line and compare the tools it chose."""
   if len(sys.argv) > 1:
      C.LOCAL_MODEL = sys.argv[1]
   quick_tools.answer = pretend
   quick_tools.Apps = lambda: None
   socket.create_connection = only_ollama
   used = []
   agent = LocalAgent(lambda text: None)
   agent.note_call = lambda name, inputs: used.append((name, str(inputs)))
   begun = time.monotonic()
   agent.start()
   print(f"{agent.model} loaded in {time.monotonic() - begun:.1f}s")
   wrong = 0
   for text, wanted, word in CASES:
      used.clear()
      begun = time.monotonic()
      reply = agent.ask(text)
      took = time.monotonic() - begun
      names = {name for name, _ in used} or {None}
      if is_ignore(reply):
         names = {"ignore"} if names == {None} else names | {"ignore"}
      said = (reply + str(used)).lower()
      good = bool(names & wanted) and "ignore" not in names - wanted
      good = good and word in said and len(used) < 4
      wrong += not good
      print(f"{'PASS' if good else 'FAIL'} {took:4.1f}s  {text}\n"
            f"             {used} {reply[:90]!r}")
   # end for each case
   agent.stop()
   print(f"{len(CASES) - wrong} of {len(CASES)} right, "
         f"context {agent.context} tokens")
   return wrong


if __name__ == "__main__":
   sys.exit(bool(main()))
