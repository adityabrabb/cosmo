"""Purpose: take this app's own voice out of what the microphone hears.

Windows does that by itself. Linux and the Mac use Chrome's echo remover,
which needs to know what was played and when, so that it can find it again
in the microphone.
"""
import collections
import threading
import time

import numpy as np
from pywebrtc_audio import AudioProcessor

import constants as C

# ----- 22050 voice samples become 16000: 441 in for every 320 out
IN, OUT = 441, 320
REACH = 16                   # samples on each side that shape a new one
# ----- A block can wait before it gets here, but cannot come too early. So
# ----- some sound was lost if it is a little early, or very late
EARLY_SECONDS, LATE_SECONDS = 0.02, 0.25
KEPT_SECONDS = 3
LEAD_SECONDS = 0.05          # of silence, before he begins to speak


def _weights() -> np.ndarray:
   """Purpose: prepare the low-pass filter for each of the OUT positions."""
   reach = np.arange(1 - REACH, REACH + 1)
   away = reach - (np.arange(OUT)*IN/OUT % 1)[:, None]
   low = np.sinc(away*OUT/IN)*np.cos(np.pi*away/(2*REACH + 2))**2
   return (low/low.sum(axis=1, keepdims=True)).astype(np.float32)


WEIGHTS = _weights()


class Player:
   """Purpose: keep what was played, on a time line of 16 kHz samples."""

   def __init__(self):
      self.lock = threading.Lock()
      self.pieces = collections.deque()     # (number of first, samples)
      self.silence()

   def silence(self):
      """Purpose: note that what was still to be played is dropped."""
      with self.lock:
         self.rest = np.zeros(2*REACH, np.float32)
         self.made = 0             # samples made since the line began
         self.ends = 0.0           # when the last one is over
         now = round(time.monotonic()*C.SAMPLE_RATE)
         self.pieces = collections.deque(
            (first, samples[:max(0, now - first)])
            for first, samples in self.pieces)

   def add(self, samples: np.ndarray) -> np.ndarray:
      """Purpose: note samples for the speaker; return what it must play.
      The remover finds out how much later the microphone hears them, up to
      a third of a second. It must never hear them before they are noted,
      so a moment of silence comes first.
      """
      lead = 0
      with self.lock:
         now = time.monotonic()
         if self.ends < now:
            self.rest = np.zeros(2*REACH, np.float32)
            self.made, self.ends = 0, now
            self.first = round(now*C.SAMPLE_RATE)
            lead = round(LEAD_SECONDS*C.VOICE_RATE)
         self.ends += (lead + len(samples))/C.VOICE_RATE
         new = self._convert(samples)
         self.pieces.append((self.first + self.made, new))
         self.made += len(new)
         old = round((now - KEPT_SECONDS)*C.SAMPLE_RATE)
         while self.pieces and self.pieces[0][0] < old:
            self.pieces.popleft()
      silence = np.zeros((lead, *samples.shape[1:]), samples.dtype)
      return np.concatenate([silence, samples])

   def _convert(self, samples: np.ndarray) -> np.ndarray:
      """Purpose: bring voice samples to the microphone's rate.
      rest holds the last ones, from where the next new sample begins.
      """
      data = np.concatenate([self.rest, samples.ravel()])
      numbers = self.made % OUT + np.arange(len(data)*OUT//IN + 2)
      start = self.made % OUT*IN//OUT
      begins = numbers*IN//OUT - start
      fits = begins + 2*REACH <= len(data)
      numbers, begins = numbers[fits], begins[fits]
      made = (data[begins[:, None] + np.arange(2*REACH)]
              * WEIGHTS[numbers % OUT]).sum(axis=1)
      following = (self.made % OUT + len(numbers))*IN//OUT - start
      self.rest = data[following:]
      return made

   def between(self, first: int, count: int) -> np.ndarray:
      """Purpose: return what was played then; silence where nothing was."""
      found = np.zeros(count, np.float32)
      with self.lock:
         for start, samples in self.pieces:
            low, high = max(first, start), min(first + count,
                                               start + len(samples))
            if low < high:
               found[low - first:high - first] = samples[low - start:
                                                         high - start]
      return found


player = Player()


class Cleaner:
   """Purpose: clean one microphone stream, block after block."""

   def __init__(self):
      self.remover = AudioProcessor(
         sample_rate=C.SAMPLE_RATE, echo_cancellation=True,
         noise_suppression=False, auto_gain_control=False)
      self.next = 0              # the number of the next block's first sample

   def clean(self, block: np.ndarray, age=None) -> np.ndarray:
      """Purpose: return a block, just recorded, without our voice.
      age is how long ago it began, if the system can tell.
      """
      most = EARLY_SECONDS if age else LATE_SECONDS
      age = age or len(block)/C.SAMPLE_RATE
      now = round((time.monotonic() - age)*C.SAMPLE_RATE)
      # ----- Blocks arrive unevenly, but were recorded evenly. To set the
      # ----- clock anew makes the remover start all over
      late = (now - self.next)/C.SAMPLE_RATE
      if not -EARLY_SECONDS <= late <= most:
         self.next = now
      played = player.between(self.next, len(block))
      self.next += len(block)
      played = (np.clip(played, -1, 1)*32767).astype(np.int16)
      return self.remover.process(block.ravel(), played)
