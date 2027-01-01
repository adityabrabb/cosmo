"""Purpose: open the microphone and the speaker that Windows uses now."""
import collections

import sounddevice

import constants as C

SPEECH_CATEGORY = 9          # AudioCategory_Speech; does not dim the music
ERRORS = (OSError, AttributeError, StopIteration, sounddevice.PortAudioError)


class Microphone:
   """Purpose: hand over each block twice, the second time without what the
   speakers play.
   """

   def __init__(self, add):
      self.add = add
      self.clean = collections.deque(maxlen=3)
      self.plain = stream(self._add)
      self.second = None

   def start(self):
      """Purpose: begin to record."""
      self.plain.start()
      try:
         self.second = stream(
            lambda data, *_: self.clean.append(data[:, 0].copy()), True)
         self.second.start()
      except ERRORS:
         self.second = None        # interrupting then takes a louder voice

   def _add(self, data, *_):
      """Purpose: join a block with the clean one of the same moment."""
      try:
         clean = self.clean.popleft()
      except IndexError:
         clean = None
      self.add(data[:, 0].copy(), clean)

   def close(self):
      """Purpose: release the microphone."""
      second, self.second = self.second, None
      if second:
         second.close()
      self.plain.close()


def microphone(add) -> Microphone:
   """Purpose: prepare the default microphone.
   It calls add with each block, and the same without what is playing.
   """
   return Microphone(add)


def stream(callback, clean=False):
   """Purpose: prepare a stream from the default microphone.
   A clean one is without what the speakers play: in the speech category
   Windows removes that.
   """
   settings = sounddevice.WasapiSettings(auto_convert=True)
   settings._streaminfo.streamCategory = SPEECH_CATEGORY if clean else 0
   api = next(a for a in sounddevice.query_hostapis()
              if "WASAPI" in a["name"])
   if api["default_input_device"] < 0:
      raise OSError("Windows has no microphone")
   return sounddevice.InputStream(
      samplerate=C.SAMPLE_RATE, channels=1, dtype="int16",
      blocksize=round(C.SAMPLE_RATE*C.BLOCK_SECONDS),
      device=api["default_input_device"], extra_settings=settings,
      callback=callback)


def speaker():
   """Purpose: prepare a stream to the default speaker."""
   return sounddevice.OutputStream(
      samplerate=C.VOICE_RATE, channels=1, dtype="float32")


def look_again():
   """Purpose: make the list of devices anew; nothing may be playing."""
   sounddevice._terminate()
   sounddevice._initialize()
