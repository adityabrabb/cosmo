"""Purpose: check that he hears the user, not himself, over his own voice.

Usage: python tests/test_echo.py      (Linux and Mac)
A simulated room: what he says comes back late, with an echo and noise,
and somebody else talks over it. Makes no sound.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent/"cosmo"))
import constants as C
import own_voice
import voice
from echo import EchoGate, loudness

STORY = ("Here is a long story about a lighthouse keeper who painted every "
         "stone on the beach a different colour, and nobody knew why, until "
         "one winter a ship came home in the fog by following them.")
REQUEST = "Stop. Tell me about the weather in Paris instead."
BLOCK = round(C.SAMPLE_RATE*C.BLOCK_SECONDS)
STEP = voice.STEP
FULL = 32767
TALKS_AT = 6                 # seconds until the user starts
failures = []


class Clock:
   """Purpose: stand in for the time module; the test turns it on."""

   now = 1000.0

   def monotonic(self) -> float:
      return self.now


def check(name: str, passed: bool, detail=""):
   """Purpose: print and record one result."""
   print(f"{'PASS' if passed else 'FAIL'}  {name}  {detail}", flush=True)
   if not passed:
      failures.append(name)


def at_mic_rate(samples: np.ndarray) -> np.ndarray:
   """Purpose: bring a voice to the microphone's rate."""
   line = own_voice.Player()
   line.add(samples)
   return line.pieces[-1][1]


def room(his: np.ndarray, hers: np.ndarray, leak: float, late: float):
   """Purpose: return what the microphone hears, second by second."""
   chance = np.random.default_rng(1)
   walls = chance.normal(size=3200)*np.exp(-np.arange(3200)/500)*0.12
   walls[0] = 1
   sound = np.zeros(C.SAMPLE_RATE*(TALKS_AT + 6))
   came_back = np.convolve(his, walls)
   for what, start, strength in ((came_back, late, leak),
                                 (hers, TALKS_AT, 0.6)):
      start = round(start*C.SAMPLE_RATE)
      part = what[:len(sound) - start]
      sound[start:start + len(part)] += part*strength
   sound += chance.normal(size=len(sound))*0.0006
   return (sound*FULL).clip(-FULL, FULL).astype(np.int16)


def listen(his: np.ndarray, hers: np.ndarray, leak: float, late: float):
   """Purpose: run the cleaner and the gate as the app does."""
   own_voice.time = clock = Clock()
   own_voice.player = player = own_voice.Player()
   cleaner, gate = own_voice.Cleaner(), EchoGate()
   heard = room(at_mic_rate(his), at_mic_rate(hers), leak, late)
   chance, given, rows = np.random.default_rng(2), 0, []
   for i in range(len(heard)//BLOCK):
      # ----- The speaker takes each step a little before it is played
      while given < len(his) and given/C.VOICE_RATE < i*C.BLOCK_SECONDS + 0.1:
         clock.now = 1000 + max(0, given/C.VOICE_RATE - 0.1)
         player.add(his[given:given + STEP])
         given += STEP
      clock.now = 1000 + (i + 1)*C.BLOCK_SECONDS + chance.random()*0.02
      block = heard[i*BLOCK:(i + 1)*BLOCK]
      clean = cleaner.clean(block)
      rows.append((loudness(block), loudness(clean),
                   gate.pick(block, clean, True)[1] or 0))
   alone = round(TALKS_AT/C.BLOCK_SECONDS)
   return np.array(rows[:alone]), np.array(rows[alone:]), gate.works


def main() -> int:
   """Purpose: try rooms with different speakers."""
   def spoken(name: str, text: str) -> np.ndarray:
      return np.concatenate([audio for _, audio in voice.speech(
         voice.load_voice(name, print), text)])

   his, hers = spoken("amy", STORY), spoken("joe", REQUEST)
   for leak, late in ((0.05, 0.05), (0.1, 0.05), (0.1, 0.3), (0.2, 0.1)):
      before, during, works = listen(his, hers, leak, late)
      name = f"leak {leak}, {late} s late"
      loud = (before[:, 2] >= C.CLEAN_SPEECH_RMS).sum()*C.BLOCK_SECONDS
      check(f"{name}: his voice is gone", works
            and loud < C.MIN_VOICED_SECONDS
            and before[:, 1].mean() < C.CLEAN_SILENCE_RMS,
            f"{before[:, 0].mean():.0f} -> {before[:, 1].mean():.0f}")
      blocks = int((during[:, 2] >= C.CLEAN_SPEECH_RMS).sum())
      check(f"{name}: the user is heard", blocks*C.BLOCK_SECONDS
            > C.CLEAN_BARGE_IN_SECONDS, f"{blocks} blocks")
   return len(failures)


if __name__ == "__main__":
   sys.exit(bool(main()))
