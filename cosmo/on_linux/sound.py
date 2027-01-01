"""Purpose: open the microphone and the speaker through PulseAudio's simple
interface, which PipeWire answers as well.
"""
import ctypes
import threading
from ctypes import (POINTER, Structure, byref, c_char_p, c_int, c_uint32,
                    c_uint8, c_void_p)

import numpy as np

import constants as C
from own_voice import Cleaner, player
from unix import quiet

ERRORS = (OSError,)
pulse = ctypes.CDLL("libpulse-simple.so.0")
PLAY, RECORD = 1, 2
WHOLE, REAL = 3, 5           # numbers of 16 bits, or fractions of 32
DEFAULT = 0xffffffff
SAMPLE = 4                   # bytes of one real number
SPEAKER_SECONDS = 0.15       # sound that waits in the speaker, at most


class Format(Structure):
   """Purpose: match pa_sample_spec."""

   _fields_ = [("format", c_int), ("rate", c_uint32), ("channels", c_uint8)]


class Sizes(Structure):
   """Purpose: match pa_buffer_attr, in bytes."""

   _fields_ = [("most", c_uint32), ("target", c_uint32),
               ("before", c_uint32), ("least", c_uint32),
               ("piece", c_uint32)]


pulse.pa_simple_new.restype = c_void_p
pulse.pa_simple_new.argtypes = [c_char_p, c_char_p, c_int, c_char_p,
                                c_char_p, POINTER(Format), c_void_p,
                                POINTER(Sizes), POINTER(c_int)]
pulse.pa_simple_read.argtypes = [c_void_p, c_void_p, ctypes.c_size_t,
                                 POINTER(c_int)]
pulse.pa_simple_write.argtypes = pulse.pa_simple_read.argtypes
pulse.pa_simple_flush.argtypes = [c_void_p, POINTER(c_int)]
pulse.pa_simple_free.argtypes = [c_void_p]


def connect(way: int, form: Format, sizes: Sizes) -> int:
   """Purpose: open one stream; raises if the sound server refuses."""
   error = c_int()
   stream = pulse.pa_simple_new(
      None, b"Cosmo", way, None, b"voice", byref(form), None, byref(sizes),
      byref(error))
   if not stream:
      raise OSError(f"the sound server refused (error {error.value})")
   return stream


class Microphone:
   """Purpose: hand over what a microphone hears, block by block."""

   def __init__(self, add):
      self.add = add
      self.cleaner = Cleaner()
      self.closing = threading.Event()
      self.thread = None

   def start(self):
      """Purpose: begin to record. Raises if there is no microphone."""
      count = round(C.SAMPLE_RATE*C.BLOCK_SECONDS)
      if quiet("pactl", "get-default-source").stdout.strip().endswith(
            ".monitor"):
         raise OSError("there is no microphone, only the speakers' own sound")
      stream = connect(RECORD, Format(WHOLE, C.SAMPLE_RATE, 1),
                       Sizes(DEFAULT, DEFAULT, DEFAULT, DEFAULT, 2*count))
      self.thread = threading.Thread(target=self._run, daemon=True,
                                     args=(stream, count))
      self.thread.start()

   def _run(self, stream: int, count: int):
      """Purpose: read until closed, or until the microphone is gone."""
      error = c_int()
      while not self.closing.is_set():
         block = np.zeros(count, np.int16)
         if pulse.pa_simple_read(stream, block.ctypes.data, block.nbytes,
                                 byref(error)) < 0:
            break
         self.add(block, self.cleaner.clean(block))
      pulse.pa_simple_free(stream)

   def close(self):
      """Purpose: release the microphone."""
      self.closing.set()
      if self.thread:
         self.thread.join(1)


class Speaker:
   """Purpose: play sound as it is written."""

   def start(self):
      """Purpose: open the speaker."""
      size = round(SPEAKER_SECONDS*C.VOICE_RATE)*SAMPLE
      # ----- It waits for the next sample when it has none. With 0 there,
      # ----- it would run on, and drop what comes as too late
      self.stream = connect(PLAY, Format(REAL, C.VOICE_RATE, 1),
                            Sizes(DEFAULT, size, SAMPLE, DEFAULT, DEFAULT))

   def write(self, samples: np.ndarray):
      """Purpose: play samples; waits while enough are in line."""
      samples = np.ascontiguousarray(player.add(samples), np.float32)
      error = c_int()
      if pulse.pa_simple_write(self.stream, samples.ctypes.data,
                               samples.nbytes, byref(error)) < 0:
         raise OSError(f"the speaker is gone (error {error.value})")

   def abort(self):
      """Purpose: fall silent at once; start opens it again."""
      pulse.pa_simple_flush(self.stream, byref(c_int()))
      player.silence()
      self.close()

   def close(self):
      """Purpose: release the speaker."""
      stream, self.stream = self.stream, None
      if stream:
         pulse.pa_simple_free(stream)


def microphone(add) -> Microphone:
   """Purpose: prepare a stream from the default microphone.
   It calls add with each block, and the same without what this app plays.
   """
   return Microphone(add)


def speaker() -> Speaker:
   """Purpose: prepare a stream to the default speaker."""
   return Speaker()


def look_again():
   """Purpose: nothing; the sound server knows its devices by itself."""
