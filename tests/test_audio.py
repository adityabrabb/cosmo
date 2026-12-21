"""Purpose: check, in silence, that every voice makes clean audio.

Usage: python tests/test_audio.py
Plays nothing.
"""
import sys
import threading
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent/"handsfree"))
import constants as C
import voice

TEXT = "I found your downloads folder. Want me to open the newest file?"
LONG = ("I can open apps, websites and files, manage windows, control music, "
        "volume and brightness, change settings, take screenshots, search "
        "the web, click and type for you, and lock or shut down the PC.")
failures = 0


def check(name: str, passed: bool, detail=""):
   """Purpose: print and count one result."""
   global failures
   failures += not passed
   print(f"{'PASS' if passed else 'FAIL'}  {name}  {detail}")


def sound(audio: np.ndarray) -> tuple:
   """Purpose: return peak, loudness and the share of energy above 5 kHz.
   Speech has little energy up there; noise and clipping have a lot.
   """
   power = np.abs(np.fft.rfft(audio))**2
   pitch = np.fft.rfftfreq(len(audio), 1/C.VOICE_RATE)
   return (float(np.abs(audio).max()), float(np.sqrt(np.mean(audio**2))),
           float(power[pitch > 5000].sum()/power.sum()))


def clean(audio: np.ndarray) -> bool:
   """Purpose: tell whether audio looks like speech at a sane level."""
   peak, loudness, hiss = sound(audio)
   return 0.1 < peak <= 1.0 and 0.01 < loudness < 0.3 and hiss < 0.1


def main() -> int:
   """Purpose: check every voice, then how soon and how smoothly it talks."""
   kokoro = voice.load_kokoro(print)
   for key, name in C.VOICES.items():
      audio = np.concatenate(list(voice.speech(kokoro, TEXT, name)))
      check(f"{key} is clean", clean(audio), sound(audio))
   check("a broken signal would be caught",
         not clean(np.clip(audio*32768, -1, 1)))

   begun = time.monotonic()
   ends = None                  # when the audio made so far runs out
   gaps = 0.0
   for audio in voice.ahead(
         voice.speech(kokoro, LONG, C.VOICES[C.DEFAULT_VOICE]),
         threading.Event()):
      now = time.monotonic()
      if ends is None:
         first = now - begun
         ends = now
      gaps += max(0.0, now - ends)
      ends = max(ends, now) + len(audio)/C.VOICE_RATE
   check("starts within 1.5 seconds", first < 1.5, f"{first:.2f}s")
   check("no gaps in a long reply", gaps < 0.2, f"{gaps:.2f}s")
   return failures


if __name__ == "__main__":
   sys.exit(bool(main()))
