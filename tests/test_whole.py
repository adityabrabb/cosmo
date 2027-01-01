"""Purpose: talk to the whole app through a pretend sound card.

Usage: python tests/test_whole.py      (Linux and Mac)
The computer's sound must lead back into its microphone: on Linux through
PulseAudio's null sink, on a Mac through BlackHole. So he hears himself, as
in a room, and a second voice as the user. A stand-in answers for the AI.
"""
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
FOLDER = Path(tempfile.mkdtemp())
STAND_IN = FOLDER/"agent.py"
STAND_IN.write_text('''import sys
print("Here is a long story about a lighthouse keeper who painted every "
      "stone on the beach a different colour, and nobody knew why, until one "
      "winter a ship came home in the fog by following them, and the whole "
      "town came out to cheer.")
''')
sys.path.insert(0, str(HERE.parent/"cosmo"))
import settings

settings.load = lambda path: ({
   "agent": "custom", "voice_volume": 0.15,
   "custom_command": [sys.executable, str(STAND_IN), "{prompt}"]}, "")
import constants as C

C.AGENT_FILE = FOLDER/"agent.txt"
C.VOICE_FILE = FOLDER/"voice.txt"
import voice
from app import App

PLAY = ["afplay"] if sys.platform == "darwin" else ["paplay"]
LOUDNESS = 2500              # of the user in the microphone, as up close
failures = []


def check(name: str, passed: bool, detail=""):
   """Purpose: print and record one result."""
   print(f"{'PASS' if passed else 'FAIL'}  {name}  {detail}", flush=True)
   if not passed:
      failures.append(name)


def record(engine, text: str) -> Path:
   """Purpose: save a sentence of the pretend user as a sound file."""
   audio = np.concatenate([part for _, part in voice.speech(engine, text)])
   audio *= LOUDNESS/np.sqrt(np.mean(audio**2))
   path = FOLDER/f"{len(list(FOLDER.glob('*.wav')))}.wav"
   with wave.open(str(path), "wb") as file:
      file.setnchannels(1)
      file.setsampwidth(2)
      file.setframerate(C.VOICE_RATE)
      file.writeframes(audio.clip(-32767, 32767).astype(np.int16).tobytes())
   return path


def said(pattern: str, seconds: float, start=0) -> bool:
   """Purpose: wait for something in the app's log."""
   deadline = time.monotonic() + seconds
   while time.monotonic() < deadline:
      if C.LOG_FILE.exists() and re.search(
            pattern, C.LOG_FILE.read_text(encoding="utf-8")[start:]):
         return True
      time.sleep(0.1)
   return False


def talk(app, clips: list):
   """Purpose: ask for a story, stop it, and close the app."""
   def say(number: int) -> int:
      """Purpose: play a sentence; return where the log was."""
      start = C.LOG_FILE.stat().st_size
      subprocess.run([*PLAY, str(clips[number])])
      return start

   try:
      check("starts", said(r" ready\n", 300))
      time.sleep(1.5)
      start = say(0)
      check("hears a request", said(r"heard: .*lighthouse", 20, start))
      check("answers", said("reply after", 20, start))
      time.sleep(4)
      text = C.LOG_FILE.read_text(encoding="utf-8")[start:]
      check("does not hear himself", text.count("heard:") == 1
            and app.speaking, f"echo removed: {app.speaker.clean}")
      start = say(1)
      check("can be interrupted", said("was cut off", 8, start))
      time.sleep(1.5)
      start = say(2)
      check("closes when told", said("asked to quit", 15, start))
      time.sleep(8)
   finally:
      app.close()


def main() -> int:
   """Purpose: run the app on this thread and the user on another."""
   C.LOG_FILE.unlink(missing_ok=True)
   engine = voice.load_voice("joe", print)
   clips = [record(engine, text) for text in (
      "Tell me a story about a lighthouse, please.",
      "Stop. Stop talking now.", "Cosmo, close yourself.")]
   app = App()
   user = threading.Thread(target=talk, args=(app, clips), daemon=True)
   user.start()
   app.run()
   user.join(15)
   if failures:
      print(C.LOG_FILE.read_text(encoding="utf-8"))
   return len(failures)


if __name__ == "__main__":
   code = bool(main())
   sys.stdout.flush()
   os._exit(code)            # Whisper's threads may end noisily
