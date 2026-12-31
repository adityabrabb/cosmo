"""Purpose: open the microphone and the speaker through PulseAudio's simple
interface, which PipeWire answers as well.
"""
import ctypes
import threading
from ctypes import (POINTER, Structure, byref, c_char_p, c_int, c_uint32,
                    c_uint8, c_void_p)

import numpy as np

import constants as C
from unix import quiet

ERRORS = (OSError,)
pulse = ctypes.CDLL("libpulse-simple.so.0")
PLAY, RECORD = 1, 2
WHOLE, REAL = 3, 5           # numbers of 16 bits, or fractions of 32
DEFAULT = 0xffffffff
SPEAKER_SECONDS = 0.15       # sound that waits in the speaker, at most
# ----- The sound server can take what he says out of the microphone: he
# ----- speaks into one end of this and listens at the other. Gain control
# ----- must be off: it turns down the microphone of the whole PC
CLEAN_MIC, CLEAN_SPEAKER = "cosmo_clean", "cosmo_voice"
CLEANER = ("module-echo-cancel", f"source_name={CLEAN_MIC}",
           f"sink_name={CLEAN_SPEAKER}", "aec_method=webrtc",
           'aec_args="analog_gain_control=0 digital_gain_control=0"')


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
cleaning = ""                # the number of the module above, if it runs


def connect(way: int, device: str, form: Format, sizes: Sizes) -> int:
   """Purpose: open one stream; raises if the sound server refuses."""
   error = c_int()
   stream = pulse.pa_simple_new(
      None, b"Cosmo", way, device.encode() or None, b"voice", byref(form),
      None, byref(sizes), byref(error))
   if not stream:
      raise OSError(f"the sound server refused (error {error.value})")
   return stream


class Microphone:
   """Purpose: hand over what a microphone hears, block by block."""

   def __init__(self, callback, clean: bool):
      self.callback = callback
      self.clean = clean
      self.closing = threading.Event()
      self.thread = None

   def start(self):
      """Purpose: begin to record. Raises if there is no microphone."""
      count = round(C.SAMPLE_RATE*C.BLOCK_SECONDS)
      if self.clean:
         start_cleaning()
      elif quiet("pactl", "get-default-source").stdout.strip().endswith(
            ".monitor"):
         raise OSError("there is no microphone, only the speakers' own sound")
      stream = connect(RECORD, CLEAN_MIC if self.clean else "",
                       Format(WHOLE, C.SAMPLE_RATE, 1),
                       Sizes(DEFAULT, DEFAULT, DEFAULT, DEFAULT, 2*count))
      self.thread = threading.Thread(target=self._run, daemon=True,
                                     args=(stream, count))
      self.thread.start()

   def _run(self, stream: int, count: int):
      """Purpose: read until closed, or until the microphone is gone."""
      error = c_int()
      while not self.closing.is_set():
         block = np.zeros((count, 1), np.int16)
         if pulse.pa_simple_read(stream, block.ctypes.data, block.nbytes,
                                 byref(error)) < 0:
            break
         self.callback(block)
      pulse.pa_simple_free(stream)

   def close(self):
      """Purpose: release the microphone."""
      self.closing.set()
      if self.thread:
         self.thread.join(1)
      if self.clean:
         stop_cleaning()


class Speaker:
   """Purpose: play sound as it is written."""

   def start(self):
      """Purpose: open the speaker, or the cleaner that leads to it."""
      size = round(SPEAKER_SECONDS*C.VOICE_RATE)*4
      self.stream = connect(PLAY, CLEAN_SPEAKER if cleaning else "",
                            Format(REAL, C.VOICE_RATE, 1),
                            Sizes(DEFAULT, size, 0, DEFAULT, DEFAULT))

   def write(self, samples: np.ndarray):
      """Purpose: play samples; waits while enough are in line."""
      samples = np.ascontiguousarray(samples, np.float32)
      error = c_int()
      if pulse.pa_simple_write(self.stream, samples.ctypes.data,
                               samples.nbytes, byref(error)) < 0:
         raise OSError(f"the speaker is gone (error {error.value})")

   def abort(self):
      """Purpose: fall silent at once; start opens it again."""
      pulse.pa_simple_flush(self.stream, byref(c_int()))
      self.close()

   def close(self):
      """Purpose: release the speaker."""
      stream, self.stream = self.stream, None
      if stream:
         pulse.pa_simple_free(stream)


def start_cleaning():
   """Purpose: let the sound server remove his voice from a second mic."""
   global cleaning
   # ----- One left over from a crash would take the names
   for line in quiet("pactl", "list", "short", "modules").stdout.splitlines():
      if CLEAN_SPEAKER in line:
         quiet("pactl", "unload-module", line.split()[0])
   done = quiet("pactl", "load-module", *CLEANER)
   if done.returncode:
      raise OSError(f"no echo removal: {done.stderr.strip()}")
   cleaning = done.stdout.strip()


def stop_cleaning():
   """Purpose: take it down again; it belongs to the whole desktop."""
   global cleaning
   number, cleaning = cleaning, ""
   if number:
      quiet("pactl", "unload-module", number)


def microphone(callback, clean=False) -> Microphone:
   """Purpose: prepare a stream from the default microphone.
   A clean one is without what this app plays.
   """
   return Microphone(callback, clean)


def speaker() -> Speaker:
   """Purpose: prepare a stream to the default speaker."""
   return Speaker()


def look_again():
   """Purpose: nothing; the sound server knows its devices by itself."""
