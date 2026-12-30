"""Purpose: check that the app hears and reacts while it works and talks.

Usage: python tests/test_live.py [claude | codex | opencode | local] [model]
With "local", every connection that leaves this computer is refused.
It uses your agent's quota, speaks silently, opens a few folders and closes
them again, and puts one test folder in the Recycle Bin.
"""
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np

from test_voice import C, App, check, failures, wait_log
from test_odd_requests import Session, spoken
import voice
from quick_tools import WM_CLOSE, user32, windows

LONG = ("Here is a long story about a lighthouse keeper who painted every "
        "stone on the beach a different colour, and nobody knew why, until "
        "one winter a ship came home in the fog by following them.")
SPEECH = {
   "stop": "Stop.",
   "sum": "What is seven times six?",
   "echo": "who painted every stone on the beach a different colour",
   "tour": "Open my Downloads folder, then Documents, then Music, then "
           "Pictures, one after the other.",
   "detour": "Skip Music and Pictures, and open the Videos folder instead.",
   "delete": "Delete the banana test folder that is in my downloads.",
   "no": "No.",
   "yes": "Yes.",
   "hunt": "Search my files for the word invoice, then for poster, then for "
           "holiday, then for resume, one at a time, and tell me which had "
           "the most.",
   "voice": "Change your voice to Joe.",
   "chrome": f"Hey {C.NAME}, open Chrome.",
   "leave": "I'm not talking to you.",
   "chat": "What is seven times six? Open my downloads folder.",
   "name": f"{C.NAME}.",
   "call": f"Hey {C.NAME}, what is seven times six?",
   "quit": f"{C.NAME}, close yourself now.",
}


def cut_internet():
   """Purpose: refuse every connection that leaves this computer."""
   connect, look_up = socket.create_connection, socket.getaddrinfo

   def local_only(real):
      def guarded(host, *rest, **options):
         name = host[0] if isinstance(host, tuple) else host
         if name not in ("127.0.0.1", "localhost", None):
            raise socket.gaierror("no internet in this test")
         return real(host, *rest, **options)
      return guarded

   socket.create_connection = local_only(connect)
   socket.getaddrinfo = local_only(look_up)


VIDEO = ("Today I brought you a platform where people are earning money.",
         "Finish the whole task and the reward arrives within a day.",
         "Do not forget to share this with a friend who needs it.")


# ----- Over a video it may do the job, ask back or say it missed that
ANSWERED = r"open_app .*\n|not understood|reply after .*: (?!'IGNORE')"


def log_size() -> int:
   """Purpose: remember how far the log has come."""
   return len(C.LOG_FILE.read_text(encoding="utf-8"))


def until(test, seconds: float) -> float:
   """Purpose: wait for a test; return how long it took, or -1."""
   begun = time.monotonic()
   while time.monotonic() - begun < seconds:
      if test():
         return time.monotonic() - begun
      time.sleep(0.02)
   return -1


def talking(app: App, clips: dict, play):
   """Purpose: talk over the assistant while it speaks."""
   for key, name in (("stop", "'stop' silences it"),
                     ("sum", "a question over its reply is answered")):
      app.speaker.say(LONG)
      until(lambda: app.speaker.said == LONG, 5)
      time.sleep(2.5)
      start = log_size()
      play(clips[key])
      took = until(lambda: not app.speaking or "heard" in
                   C.LOG_FILE.read_text(encoding="utf-8")[start:], 5)
      check(name, 0 <= took < 2, f"{took:.2f}s")
      until(lambda: not app.speaking, 3)
   text = wait_log(r"reply after .*\n", start)
   check("...and gets the right answer",
         bool(re.search("42|forty.two", text, re.I)))
   until(lambda: not app.speaking, 15)

   # ----- A noisy room must not silence it for as long as the noise lasts
   app.speaker.say(LONG)
   until(lambda: app.speaker.said == LONG, 5)
   time.sleep(1.5)
   noise = np.random.default_rng(3).normal(0, 1200, (80, 800))
   paused = 0
   for block in noise.astype(np.int16):      # 4 seconds, at normal speed
      app.microphone.blocks.put((block, None))
      time.sleep(C.BLOCK_SECONDS)
      paused += not app.speaker.playing.is_set()
   check("noise only pauses it for a moment", app.speaking and paused < 30,
         f"{paused*C.BLOCK_SECONDS:.2f}s of 4s")
   app.speaker.hush()
   play(np.zeros(800, np.int16))

   app.speaker.say(LONG)
   until(lambda: app.speaker.said == LONG, 5)
   start = log_size()
   play(clips["echo"])
   text = wait_log("own voice|reply after", start)
   check("its own voice is not taken for a request", "own voice" in text)
   app.speaker.hush()
   until(lambda: not app.speaking, 3)


def working(app: App, clips: dict, play):
   """Purpose: change a job while it is running."""
   start = log_size()
   play(clips["tour"])
   wait_log("open_item", start)
   play(clips["detour"])
   text = wait_log(r"reply after .*\n", start)
   opened = re.findall(r'open_item \{"path": "([^"]+)', text)
   if app.agent.NAME == "claude":
      check("a job changes course midway", "Videos" in opened
            and "Pictures" not in opened, opened)
   else:
      # ----- Other agents finish first, then take the next request
      check("opens several folders in one job", len(opened) > 2, opened)
   until(lambda: not app.speaking and not app.agent.busy.is_set(), 60)

   start = log_size()
   play(clips["hunt"])
   text = wait_log(r"reply after .*\n", start)
   if app.agent.NAME != "local":     # the offline one is too brief for it
      check("speaks progress during a long job", bool(
            re.search("progress:|filler:", text)),
            re.findall("progress: (.*)", text))
   until(lambda: not app.speaking, 20)


def approving(app: App, clips: dict, play, banana: Path):
   """Purpose: refuse a deletion, then allow it."""
   for key in ("no", "yes"):
      start = log_size()
      play(clips["delete"])
      asked = "asking:" in wait_log("asking:|reply after", start)
      time.sleep(1)
      there = banana.exists()
      play(clips[key])
      wait_log(r"reply after .*\n", start)
      log = C.LOG_FILE.read_text(encoding="utf-8")[start:]
      check(f"deleting asks first; '{key}' is heard and respected",
            asked and there and f"approval: {key}" in log
            and banana.exists() == (key == "no"))
      until(lambda: not app.speaking, 20)


def over_a_video(app: App, clips: dict, session: Session):
   """Purpose: speak, and be called, while a video talks in the room."""
   size = round(C.SAMPLE_RATE*C.BLOCK_SECONDS)
   video = clips["video"].astype(float)
   video = np.tile(video/np.sqrt(np.mean(video**2))*2000, 12)
   spot = 0

   def room(seconds: float, extra=None):
      """Purpose: stream the video, and the user over it, in real time."""
      nonlocal spot
      for i in range(round(seconds/C.BLOCK_SECONDS)):
         block = video[spot:spot + size].copy()
         spot += size
         if extra is not None and (i + 1)*size <= len(extra):
            block += extra[i*size:(i + 1)*size]
         app.microphone.blocks.put(
            (np.clip(block, -32768, 32767).astype(np.int16), None))
         time.sleep(C.BLOCK_SECONDS)

   session.is_quiet = False
   # ----- After a conversation he judges the room anew, over ROOM_SECONDS
   room(C.ROOM_SECONDS + 4)
   start = log_size()
   app.speaker.say("I closed all five windows, and your sound is on.")
   room(9)
   text = C.LOG_FILE.read_text(encoding="utf-8")[start:]
   check("a talking video does not cut its reply off", "spoke after" in text
         and "cut off" not in text, text)
   user = clips["chrome"].astype(float)
   start = log_size()
   room(6, user/np.sqrt(np.mean(user**2))*6000)
   # ----- The video goes on, as a real microphone does
   for _ in range(10):
      room(1.5)
      text = C.LOG_FILE.read_text(encoding="utf-8")[start:]
      if re.search(ANSWERED, text):
         break
   check("it answers its name over the video",
         bool(re.search(ANSWERED, text)), text)
   until(lambda: not app.speaking, 15)
   session.is_quiet = True
   time.sleep(12)


def standing_by(app: App, clips: dict, play):
   """Purpose: tell it to stay out, then call it back by name."""
   start = log_size()
   play(clips["leave"])
   check("'I'm not talking to you' puts it on standby",
         "standing by" in wait_log("standing by|reply after", start))
   until(lambda: not app.speaking, 10)
   start = log_size()
   play(clips["chat"])
   time.sleep(6)
   # ----- Doubtful sounds may still be logged, but not the user's words
   said = C.LOG_FILE.read_text(encoding="utf-8")[start:]
   check("it ignores commands and logs none of it",
         "heard" not in said and "seven" not in said
         and not app.agent.busy.is_set() and not app.speaking, said)
   play(clips["name"])
   check("its name wakes it", until(
      lambda: app.speaker.said == "Yes?" and not app.standby, 6) >= 0)
   until(lambda: not app.speaking, 5)
   play(clips["leave"])
   until(lambda: app.standby, 6)
   until(lambda: not app.speaking, 10)
   start = log_size()
   play(clips["call"])
   check("its name and a request in one go", bool(re.search(
      "42|forty.two", wait_log(r"reply after .*\n", start), re.I)))
   until(lambda: not app.speaking, 15)


def main() -> int:
   """Purpose: run every live check, ending with quitting by voice."""
   banana = Path.home()/"Downloads"/"banana test"
   banana.mkdir(exist_ok=False)
   (banana/"keep me.txt").write_text("still here")
   chosen = (C.VOICE_FILE.read_text(encoding="utf-8")
            if C.VOICE_FILE.exists() else None)
   with tempfile.TemporaryDirectory() as folder:
      clips = {key: spoken(text.replace("'", "''"), "David", 0,
                           Path(folder)/f"{key}.wav")
               for key, text in SPEECH.items()}
      clips["video"] = np.concatenate([
         spoken(line, "Zira", 1, Path(folder)/"video.wav") for line in VIDEO])
   if C.AGENT == "local":
      cut_internet()
   before = set(windows())
   # ----- Changing the voice must not download one just for a test
   real = voice.load_voice
   voice.load_voice = lambda name, log: real(C.DEFAULT_VOICE, log)
   app = App()
   app.microphone.start = lambda: None
   session = Session(app, clips)
   play = session.play

   def drive():
      try:
         check("app starts", "ready" in wait_log("ready", 0))
         talking(app, clips, play)
         working(app, clips, play)
         approving(app, clips, play, banana)
         start = log_size()
         play(clips["chrome"])
         text = wait_log(r"reply after .*\n", start)
         check("'Hey Cosmo, open Chrome' opens Chrome", bool(re.search(
            "(open_app|at once: open).*chrome", text, re.I)), text[-160:])
         until(lambda: not app.speaking, 15)
         standing_by(app, clips, play)
         over_a_video(app, clips, session)
         start = log_size()
         play(clips["voice"])
         text = wait_log(r"reply after .*\n", start)
         check("changes its voice when asked", "voice: joe" in text)
         until(lambda: not app.speaking, 20)
         play(clips["quit"])
         check("'close yourself' ends the app",
               until(app.closing.is_set, 20) >= 0)
      finally:
         app.close()

   threading.Thread(target=drive, daemon=True).start()
   app.run()
   alive = subprocess.run(["tasklist"], capture_output=True, text=True).stdout
   check("nothing is left running", "deskdive.exe" not in alive)
   # ----- Put back what the test changed, only what it made itself
   for window, title in windows().items():
      if window not in before and title.endswith("File Explorer"):
         user32.PostMessageW(window, WM_CLOSE, 0, 0)
   if chosen is None:
      C.VOICE_FILE.unlink(missing_ok=True)
   else:
      C.VOICE_FILE.write_text(chosen, encoding="utf-8")
   if banana.exists():
      (banana/"keep me.txt").unlink()
      banana.rmdir()
   print("\n" + C.LOG_FILE.read_text(encoding="utf-8"))
   print("FAILURES:", failures or "none")
   return bool(failures)


if __name__ == "__main__":
   sys.exit(main())
