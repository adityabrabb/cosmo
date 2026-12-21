"""Purpose: check that noise is not heard as words, and that speech is.

Usage: python tests/test_hearing.py [seed]
Plays nothing and needs no agent. Makes its own noise and speech.
"""
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent/"handsfree"))
import constants as C
from speech import Transcriber, plain
from test_odd_requests import spoken

RATE = C.SAMPLE_RATE
SAID = ("Mute the sound.", "Yes.", "No.", "Stop.", "Go ahead.",
        "Show my desktop.", "What day is it?", "Never mind.",
        "Close yourself.", "Open the calculator and add nine and four.")
CHATTER = ("So then he moved to the other side of town last year.",
           "I think the blue one looks much better on you.",
           "They were supposed to arrive before lunch.",
           "Can you believe what she told her brother?")


def at_level(audio: np.ndarray, level: float) -> np.ndarray:
   """Purpose: scale audio to a loudness."""
   return audio/np.sqrt(np.mean(audio**2))*level


def noises(rng, clips: list):
   """Purpose: yield (name, audio) for the sounds of a normal room."""
   count = RATE*2
   when = np.arange(count)/RATE
   white = rng.normal(size=count)
   spectrum = np.fft.rfft(white)
   low = np.fft.irfft(spectrum/np.sqrt(np.arange(len(spectrum)) + 1))
   keys = np.zeros(count)
   for start in rng.integers(0, count - 900, 14):
      keys[start:start + 800] += (rng.normal(size=800)
                                  * np.exp(-np.arange(800)/120))
   tune = sum(np.sin(2*np.pi*pitch*when) for pitch in (330, 440, 554))
   hum = np.sin(2*np.pi*120*when) + 0.3*low/low.std()
   for name, sound in (("hiss", white), ("fan", hum), ("rumble", low),
                       ("typing", keys), ("tune", tune)):
      for level in (300, 900):
         yield f"{name} at {level}", at_level(sound, level)
   # ----- Several people talking at once, far away
   for number in range(8):
      crowd = np.zeros(count)
      for pick in rng.choice(len(clips), 4, replace=False):
         clip = clips[pick][rng.integers(0, 4000):][:count]
         crowd[:len(clip)] += clip
      yield f"chatter {number + 1}", at_level(crowd, 300)


def main() -> int:
   """Purpose: count noise that became words and speech that was lost."""
   rng = np.random.default_rng(int(sys.argv[1]) if len(sys.argv) > 1 else 7)
   transcriber = Transcriber()

   def heard(audio: np.ndarray) -> str:
      quiet = np.zeros(RATE//2)
      audio = np.concatenate([quiet, audio, quiet])
      audio = audio + rng.normal(0, 25, len(audio))
      return transcriber.text(np.clip(audio, -32768, 32767).astype(np.int16))

   with tempfile.TemporaryDirectory() as folder:
      lines = [(t, v) for t in SAID + CHATTER for v in ("David", "Zira")]

      def clip(number: int) -> np.ndarray:
         path = Path(folder)/f"{number}.wav"
         return spoken(*lines[number], 0, path).astype(float)
      with ThreadPoolExecutor(4) as pool:
         clips = list(pool.map(clip, range(len(lines))))
   speech = [(lines[i][0], clips[i]) for i in range(2*len(SAID))]
   crowd = clips[2*len(SAID):]

   total = wrong = 0
   for name, audio in noises(rng, crowd):
      total += 1
      words = heard(audio)
      if words:
         wrong += 1
         print(f"FAIL  {name} became {words!r}")
   print(f"noise heard as words: {wrong} of {total}")
   lost = 0
   for text, audio in speech:
      for level in (3000, 500):
         if not plain(heard(at_level(audio, level))):
            lost += 1
            print(f"FAIL  lost {text!r} at {level}")
   print(f"speech lost: {lost} of {len(speech)*2}")
   return wrong + lost


if __name__ == "__main__":
   sys.exit(bool(main()))
