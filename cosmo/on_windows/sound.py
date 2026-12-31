"""Purpose: open the microphone and the speaker that Windows uses now."""
import sounddevice

import constants as C

SPEECH_CATEGORY = 9          # AudioCategory_Speech; does not dim the music
ERRORS = (OSError, AttributeError, StopIteration, sounddevice.PortAudioError)


def microphone(callback, clean=False):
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
